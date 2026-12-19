import asyncio
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any
from urllib.parse import urlencode

import orjson

from akaribot.core.api import MessageChain, I18NContext, Url, Logger, get_url, post_url
from akaribot.modules.maimai.config import MaimaiConfig, MaimaiSecretConfig
from ..database.models import DivingProberBindInfo

if TYPE_CHECKING:
    from akaribot.core.api import Bot

# 授权服务器基础地址。各端点路径直接在代码中静态定义。
DF_AUTH_SERVER = "https://auth.diving-fish.com"
DF_TOKEN_URL = f"{DF_AUTH_SERVER}/oauth/token"
DF_DEVICE_AUTHORIZATION_URL = f"{DF_AUTH_SERVER}/oauth/device_authorization"
DF_REVOKE_URL = f"{DF_AUTH_SERVER}/oauth/revoke"
DF_DEVICE_VERIFY_URL = f"{DF_AUTH_SERVER}/device"
DF_API_BASE = "https://www.diving-fish.com/api"
DF_MAIMAI_RECORDS_URL = f"{DF_API_BASE}/maimaidxprober/player/records"

DF_CLIENT_ID = MaimaiConfig.diving_fish_client_id
DF_OAUTH_ENABLED = bool(DF_CLIENT_ID)
DF_CLIENT_SECRET = MaimaiSecretConfig.diving_fish_client_secret
# 控制台将应用设置为机密客户端时会生成 client_secret，配置中填写该项即表明该应用属于机密客户端。
DF_CONFIDENTIAL_CLIENT = bool(DF_CLIENT_SECRET)

DF_SCOPE_MAIMAI = "prober.records.read"
DF_SCOPE_CHUNITHM = "chunithm.records.read"
DF_SCOPES = f"{DF_SCOPE_MAIMAI} {DF_SCOPE_CHUNITHM}"

_DEVICE_CODE_GRANT_TYPE = "urn:ietf:params:oauth:grant-type:device_code"
_ON_BEHALF_OF_GRANT_TYPE = "urn:diving-fish:params:oauth:grant-type:on-behalf-of"
_TOKEN_EXPIRE_MARGIN = 30
_SLOW_DOWN_STEP = 5
# 换取所得令牌的有效期短于授权码方式的 15 分钟，响应未返回 expires_in 时按 300 秒处理。
_ON_BEHALF_OF_TOKEN_TTL = 300.0

_access_token_cache: dict[str, tuple[str, float]] = {}
_refresh_locks: dict[str, asyncio.Lock] = {}


class DivingFishOAuthError(Exception):
    """水鱼（Diving-Fish）OAuth 异常基类。"""


class DivingFishAuthorizationDenied(DivingFishOAuthError):
    """用户在授权页拒绝了设备码授权，需要重新发起绑定。"""


class DivingFishDeviceCodeExpired(DivingFishOAuthError):
    """设备码已过期，或在有效期内未完成授权。"""


class DivingFishSlowDown(DivingFishOAuthError):
    """授权服务器要求放慢轮询，调用方应延长轮询间隔。"""


class DivingFishTokenRevoked(DivingFishOAuthError):
    """refresh token 已失效，可能是用户撤销了授权，或令牌链因并发刷新被吊销。"""


class DivingFishConsentRequired(DivingFishTokenRevoked):
    """该用户未授权该应用，换取令牌请求被拒绝。"""


class DivingFishRateLimited(DivingFishOAuthError):
    """请求过于频繁，授权服务器要求稍后再试。"""


@dataclass(frozen=True)
class DivingFishDeviceCode:
    device_code: str
    user_code: str
    verification_uri: str
    verification_uri_complete: str
    expires_in: int
    interval: int


def _masked(value: str) -> str:
    if len(value) < 5:
        return "*" * len(value)
    return f"{value[:2]}{'*' * (len(value) - 4)}{value[-2:]}"


def binding_label(session_info) -> str:
    sender = str(session_info.get_common_sender_id())
    client = session_info.client_name or "Bot"
    return f"{client} {_masked(sender)}"


def diving_fish_bind_usable(bind_info: DivingProberBindInfo | None, confidential: bool | None = None) -> bool:
    """判断一条水鱼绑定记录当前是否可用于获取分数。

    :param bind_info: 该用户的绑定记录。
    :param confidential: 是否按机密客户端判断，默认从配置读取。
    :return: 是否可用。
    """
    if not bind_info:
        return False
    if confidential is None:
        confidential = DF_CONFIDENTIAL_CLIENT
    if confidential:
        return bool(bind_info.subject)
    return bool(bind_info.refresh_token)


def _authenticated(payload: dict) -> dict:
    # 机密客户端漏传或公开客户端多传 client_secret 均返回相同的 `401 invalid_client`。
    # 无法从响应区分 2 种客户端类型，根据配置中是否填写 client_secret 确定是否携带。
    if DF_CONFIDENTIAL_CLIENT:
        payload["client_secret"] = DF_CLIENT_SECRET
    return payload


async def _post_form(url: str, payload: dict, *, attempt: int = 3, expect_json: bool = True) -> dict:
    # OAuth 端点在 4xx 响应体中通过 `error` 字段返回错误详情，因此传入 `status_code=None` 保留响应体。
    try:
        resp = await post_url(
            url,
            data=urlencode(payload),
            status_code=None,
            headers={"Content-Type": "application/x-www-form-urlencoded", "accept": "application/json"},
            fmt="json" if expect_json else None,
            attempt=attempt,
        )
    except Exception as e:
        raise DivingFishOAuthError(str(e)) from e
    if not expect_json:
        return {}
    if not isinstance(resp, dict):
        raise DivingFishOAuthError(f"Unexpected response: {resp!r}")
    return resp


def _expires_in(resp: dict, default: float = 900.0) -> float:
    try:
        return float(resp.get("expires_in", default))
    except (TypeError, ValueError):
        return default


async def request_device_code(label: str) -> DivingFishDeviceCode:
    resp = await _post_form(
        DF_DEVICE_AUTHORIZATION_URL,
        _authenticated(
            {
                "client_id": DF_CLIENT_ID,
                "scope": DF_SCOPES,
                "binding_label": label,
            }
        ),
    )
    error = resp.get("error")
    if error:
        description = resp.get("error_description", "")
        raise DivingFishOAuthError(f"Device authorization failed: {error} {description}".strip())
    device_code = resp.get("device_code")
    user_code = resp.get("user_code")
    if not device_code or not user_code:
        raise DivingFishOAuthError(f"Device authorization returned no device code: {resp!r}")
    try:
        expires_in = int(resp.get("expires_in", 600))
    except (TypeError, ValueError):
        expires_in = 600
    try:
        interval = int(resp.get("interval", 5))
    except (TypeError, ValueError):
        interval = 5
    return DivingFishDeviceCode(
        device_code=str(device_code),
        user_code=str(user_code),
        verification_uri=str(resp.get("verification_uri") or DF_DEVICE_VERIFY_URL),
        verification_uri_complete=str(resp.get("verification_uri_complete") or DF_DEVICE_VERIFY_URL),
        expires_in=max(1, expires_in),
        interval=max(1, interval),
    )


async def poll_device_token(device_code: str) -> dict | None:
    """轮询一次设备码，尝试获取该用户的令牌。

    :param device_code: 设备码端点返回的设备码。
    :return: 令牌响应。用户尚未完成授权时返回 `None`。
    :raises DivingFishSlowDown: 轮询过快，调用方应延长间隔后继续。
    :raises DivingFishAuthorizationDenied: 用户拒绝授权。
    :raises DivingFishDeviceCodeExpired: 设备码已过期。
    :raises DivingFishOAuthError: 其他错误。
    """
    resp = await _post_form(
        DF_TOKEN_URL,
        _authenticated(
            {
                "grant_type": _DEVICE_CODE_GRANT_TYPE,
                "device_code": device_code,
                "client_id": DF_CLIENT_ID,
            }
        ),
        attempt=1,
    )
    error = resp.get("error")
    if not error:
        if not resp.get("access_token"):
            raise DivingFishOAuthError(f"Device code exchange returned no token: {resp!r}")
        if DF_CONFIDENTIAL_CLIENT:
            # 机密客户端通过用户标识 `sub` 换取新令牌续期，响应必须包含 `sub`。
            if resp.get("sub") is None:
                raise DivingFishOAuthError(f"Device code exchange returned no subject: {resp!r}")
        elif not resp.get("refresh_token"):
            raise DivingFishOAuthError(f"Device code exchange returned no refresh token: {resp!r}")
        return resp
    if error == "authorization_pending":
        return None
    if error == "slow_down":
        raise DivingFishSlowDown(error)
    if error == "access_denied":
        raise DivingFishAuthorizationDenied(error)
    if error == "expired_token":
        raise DivingFishDeviceCodeExpired(error)
    raise DivingFishOAuthError(f"Device code exchange failed: {error}")


async def refresh_access_token(refresh_token: str) -> dict:
    """以 refresh token 换取新的 access token 与 refresh token。

    :param refresh_token: 当前持有的 refresh token。
    :return: 令牌响应，包含轮换后的 `refresh_token`。
    :raises DivingFishTokenRevoked: 该 refresh token 已失效，用户需要重新绑定。
    :raises DivingFishOAuthError: 其他刷新错误。
    """
    resp = await _post_form(
        DF_TOKEN_URL,
        _authenticated(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": DF_CLIENT_ID,
            }
        ),
        attempt=1,
    )
    error = resp.get("error")
    if error:
        if error == "invalid_grant":
            raise DivingFishTokenRevoked(f"Refresh token is no longer valid: {resp.get('error_description', '')}")
        raise DivingFishOAuthError(f"Token refresh failed: {error}")
    if not resp.get("access_token"):
        raise DivingFishOAuthError(f"Token refresh returned no access token: {resp!r}")
    return resp


async def exchange_on_behalf_of(subject: str) -> dict:
    """使用应用的客户端密钥换取代表指定用户的短期令牌。

    :param subject: 用户标识，写法为 `sub:<水鱼用户 ID>`。
    :return: 仅包含 `access_token` 与 `expires_in` 的短期令牌响应。
    :raises DivingFishConsentRequired: 该用户未授权该应用，需要引导其重新绑定。
    :raises DivingFishRateLimited: 换取令牌过于频繁。
    :raises DivingFishOAuthError: 其他换取令牌错误，例如客户端密钥有误。
    """
    resp = await _post_form(
        DF_TOKEN_URL,
        _authenticated(
            {
                "grant_type": _ON_BEHALF_OF_GRANT_TYPE,
                "client_id": DF_CLIENT_ID,
                "subject": subject,
            }
        ),
        attempt=1,
    )
    error = resp.get("error")
    if error:
        description = resp.get("error_description", "")
        if error == "consent_required":
            raise DivingFishConsentRequired(f"Consent required: {description}".strip())
        if error == "slow_down":
            raise DivingFishRateLimited(f"429 Slow down: {description}".strip())
        raise DivingFishOAuthError(f"Token exchange failed: {error} {description}".strip())
    if not resp.get("access_token"):
        raise DivingFishOAuthError(f"Token exchange returned no access token: {resp!r}")
    return resp


def _cache_token(union_id: str, token: str, expires_in: float) -> None:
    _access_token_cache[union_id] = (token, time.monotonic() + max(0.0, expires_in - _TOKEN_EXPIRE_MARGIN))


def _cached_access_token(union_id: str) -> str | None:
    cached = _access_token_cache.get(union_id)
    if cached and cached[1] > time.monotonic():
        return cached[0]
    return None


def drop_access_token(union_id: str) -> None:
    """丢弃缓存的 access token，供资源服务器判定令牌失效后重新获取。

    :param union_id: 用户 Union ID。
    """
    _access_token_cache.pop(union_id, None)


async def get_access_token(bind_info: DivingProberBindInfo) -> str:
    """获取代表该绑定用户的 access token，未过期时复用进程内缓存。

    :param bind_info: 该用户的绑定记录。
    :return: access token。
    :raises DivingFishTokenRevoked: 授权信息已失效或用户已撤销授权，需要重新绑定。
    :raises DivingFishOAuthError: 其他刷新或换取令牌错误。
    """
    union_id = bind_info.union_id
    cached = _cached_access_token(union_id)
    if cached:
        return cached

    # 并发刷新会使旧的 refresh token 失效，同一用户的刷新串行执行。
    lock = _refresh_locks.setdefault(union_id, asyncio.Lock())
    async with lock:
        # 等待锁期间可能已有其他任务完成令牌获取，复查缓存可避免重复请求。
        cached = _cached_access_token(union_id)
        if cached:
            return cached
        if DF_CONFIDENTIAL_CLIENT:
            subject = bind_info.subject
            if not subject:
                # 换取令牌需要用户标识，记录中未包含该项时说明绑定信息不完整，重新绑定即可补全。
                raise DivingFishTokenRevoked("No Diving-Fish user id stored for this user.")
            resp = await exchange_on_behalf_of(f"sub:{subject}")
            token = str(resp["access_token"])
            _cache_token(union_id, token, _expires_in(resp, _ON_BEHALF_OF_TOKEN_TTL))
            return token
        refresh_token = bind_info.refresh_token
        if not refresh_token:
            raise DivingFishTokenRevoked("No refresh token stored for this user.")
        resp = await refresh_access_token(refresh_token)
        rotated = str(resp.get("refresh_token") or refresh_token)
        subject = resp.get("sub")
        await DivingProberBindInfo.update_refresh_token(
            union_id, rotated, subject=str(subject) if subject is not None else None
        )
        bind_info.refresh_token = rotated
        token = str(resp["access_token"])
        _cache_token(union_id, token, _expires_in(resp))
        return token


async def request_player_data(
    bind_info: DivingProberBindInfo,
    url: str,
    *,
    method: str = "GET",
    data: Any = None,
    params: dict[str, Any] | None = None,
) -> Any:
    """携带代表该用户的 Bearer 令牌请求查分器端点。

    :param bind_info: 该用户的绑定记录。
    :param url: 端点地址。
    :param method: 请求方法，`GET` 或 `POST`。
    :param data: `POST` 请求体，序列化为 JSON 后发送。
    :param params: `GET` 查询参数。
    :return: 响应体解析所得的 JSON。
    """

    async def _send(token: str):
        headers = {
            "Content-Type": "application/json",
            "accept": "*/*",
            "Authorization": f"Bearer {token}",
        }
        if method == "POST":
            return await post_url(url, data=orjson.dumps(data), status_code=200, headers=headers, fmt="json")
        return await get_url(url, status_code=200, params=params, headers=headers, fmt="json")

    token = await get_access_token(bind_info)
    try:
        return await _send(token)
    except Exception as e:
        # 收到 401 说明令牌无效或已过期，丢弃缓存并刷新一次后重试。
        if not str(e).startswith("401"):
            raise
    drop_access_token(bind_info.union_id)
    token = await get_access_token(bind_info)
    return await _send(token)


async def revoke_token(token: str, token_type_hint: str = "refresh_token") -> None:
    """撤销指定的 OAuth 令牌。

    :param token: 待撤销的令牌。
    :param token_type_hint: 令牌类型提示，默认为 `refresh_token`。
    """
    await _post_form(
        DF_REVOKE_URL,
        _authenticated(
            {
                "token": token,
                "token_type_hint": token_type_hint,
                "client_id": DF_CLIENT_ID,
            }
        ),
        expect_json=False,
    )


async def fill_bind_username(bind_info: DivingProberBindInfo) -> str:
    """补全绑定记录中的水鱼用户名，并返回昵称。

    :param bind_info: 该用户的绑定记录。
    :return: 昵称。获取失败时返回空字符串。
    :raises DivingFishTokenRevoked: 令牌已失效，用户需要重新绑定。
    """
    try:
        data = await request_player_data(bind_info, DF_MAIMAI_RECORDS_URL)
    except DivingFishTokenRevoked:
        raise
    except Exception:
        Logger.exception()
        return ""
    username = str(data.get("username", ""))
    nickname = str(data.get("nickname", ""))
    if username and username != bind_info.username:
        if not await DivingProberBindInfo.set_bind_info(bind_info.union_id, username=username):
            Logger.warning(f"Failed to store the Diving-Fish username of {bind_info.union_id}.")
        else:
            bind_info.username = username
    return nickname


async def store_binding(union_id: str, token: dict) -> bool:
    """将成功的设备码绑定记录写入数据库。

    :param union_id: 用户 Union ID。
    :param token: 设备码兑换所得的令牌响应。
    :return: 是否写入成功。
    """
    if DF_CONFIDENTIAL_CLIENT:
        subject = token.get("sub")
        if subject is None:
            Logger.error("The Diving-Fish device code exchange returned no subject.")
            return False
        return await DivingProberBindInfo.set_bind_info(
            union_id=union_id, username="", refresh_token="", subject=str(subject)
        )
    refresh_token = token.get("refresh_token")
    if not refresh_token:
        Logger.error("The Diving-Fish device code exchange returned no refresh token.")
        return False
    subject = token.get("sub")
    return await DivingProberBindInfo.set_bind_info(
        union_id=union_id,
        username="",
        refresh_token=str(refresh_token),
        subject=str(subject) if subject is not None else None,
    )


async def bind_account(msg: "Bot.MessageSession") -> None:
    """以设备码流程引导用户完成一次水鱼账号绑定。

    :param msg: 消息会话。
    """
    if not DF_OAUTH_ENABLED:
        await msg.finish(I18NContext("maimai.message.oauth.not_configured"))
    try:
        device = await request_device_code(binding_label(msg.session_info))
    except DivingFishOAuthError:
        Logger.exception()
        await msg.finish(I18NContext("maimai.message.oauth.failed"))

    msg_chain = MessageChain.assign(
        [
            I18NContext("maimai.message.oauth.prompt", minutes=max(1, device.expires_in // 60)),
            Url(device.verification_uri_complete, trusted=True),
        ]
    )
    if not DF_CONFIDENTIAL_CLIENT:
        msg_chain.append(I18NContext("maimai.message.oauth.prompt.warn"))
    await msg.send_message(msg_chain, quote=False)

    deadline = time.monotonic() + device.expires_in
    interval = device.interval
    token = None
    try:
        while time.monotonic() < deadline:
            await msg.sleep(min(interval, max(0.0, deadline - time.monotonic())))
            try:
                token = await poll_device_token(device.device_code)
            except DivingFishSlowDown:
                interval += _SLOW_DOWN_STEP
                continue
            if token:
                break
        if not token:
            raise DivingFishDeviceCodeExpired("The user did not finish binding in time.")
    except DivingFishAuthorizationDenied:
        await msg.finish(I18NContext("maimai.message.oauth.denied"))
    except DivingFishDeviceCodeExpired:
        await msg.finish(I18NContext("maimai.message.oauth.expired"))
    except DivingFishOAuthError:
        Logger.exception()
        await msg.finish(I18NContext("maimai.message.oauth.failed"))

    union_id = msg.session_info.require_sender_union_info().union_id
    # 同一设备码无法再次兑换令牌，必须先写入数据库再继续后续操作。
    if not await store_binding(union_id, token):
        await msg.finish(I18NContext("maimai.message.oauth.failed"))
    _cache_token(union_id, str(token["access_token"]), _expires_in(token))
    bind_info = await DivingProberBindInfo.get_by_sender_id(msg, create=False)
    nickname = await fill_bind_username(bind_info) if bind_info else ""
    subject = token.get("sub")
    await msg.finish(I18NContext("maimai.message.bind.success", username=nickname or str(subject or "")))


async def unbind_account(msg) -> None:
    """撤销授权并删除数据库中的绑定记录。

    :param msg: 消息会话。
    """
    bind_info = await DivingProberBindInfo.get_by_sender_id(msg, create=False)
    if bind_info:
        # 机密客户端未持有 refresh token，此时撤销缓存中的 access token。
        token = bind_info.refresh_token
        token_type_hint = "refresh_token"
        if not token:
            token = _cached_access_token(bind_info.union_id)
            token_type_hint = "access_token"
        if token:
            try:
                await revoke_token(token, token_type_hint)
            except Exception:
                Logger.exception()
        drop_access_token(bind_info.union_id)
    await DivingProberBindInfo.remove_bind_info(union_id=msg.session_info.sender_union_id)
    await msg.finish(I18NContext("maimai.message.unbind.success"))
