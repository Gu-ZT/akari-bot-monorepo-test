from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar, Token
import re
from typing import Any, Iterable

_UNSET = object()

_CLIENT_NAME_VAR: ContextVar[Any] = ContextVar("akari_info_client_name", default=_UNSET)
_PLATFORM_NAME_VAR: ContextVar[Any] = ContextVar("akari_info_platform_name", default=_UNSET)
_INSTANCE_ID_VAR: ContextVar[Any] = ContextVar("akari_info_instance_id", default=_UNSET)

_SCOPED_IDENTITY_VARS: dict[str, ContextVar[Any]] = {
    "client_name": _CLIENT_NAME_VAR,
    "platform_name": _PLATFORM_NAME_VAR,
    "instance_id": _INSTANCE_ID_VAR,
}


class _InfoMeta(type):
    # 为 Info 类属性提供协程级 ContextVar 覆盖，未进入作用域时回退至类属性原始值。
    def __getattribute__(cls, name: str) -> Any:
        scoped_var = _SCOPED_IDENTITY_VARS.get(name)
        if scoped_var is not None:
            scoped_value = scoped_var.get()
            if scoped_value is not _UNSET:
                return scoped_value
        return super().__getattribute__(name)

    def __setattr__(cls, name: str, value: Any) -> None:
        scoped_var = _SCOPED_IDENTITY_VARS.get(name)
        if scoped_var is not None and scoped_var.get() is not _UNSET:
            scoped_var.set(value)
            return
        super().__setattr__(name, value)


class Secret:
    """敏感配置值。"""

    data: set[str] = set()
    ip_address: str | None = None
    ip_country: str | None = None

    @classmethod
    def add(cls, secret: str):
        """加入敏感值。"""
        if secret:
            cls.data.add(secret.upper())

    @classmethod
    def check(cls, text: str) -> str | bool:
        """检查敏感值是否存在。"""
        if not cls.data:
            return False
        upper_text = text.upper()
        for secret in cls.data:
            if secret in upper_text:
                return secret
        return False

    @classmethod
    def remove(cls, secret: str):
        """删除敏感值。"""
        if secret and cls.check(secret):
            cls.data.discard(secret.upper())

    @classmethod
    def update(cls, secret: Iterable):
        """替换敏感值。"""
        if secret:
            # set.union() 返回新集合并保持原集合不变，此处必须使用 update 才能记录批量密钥。
            cls.data.update({s.upper() for s in secret})


class Info(metaclass=_InfoMeta):
    """
    机器人信息。

    :param version: 机器人版本。
    :param subprocess: 是否为子进程。
    :param binary_mode: 是否为二进制模式。
    :param command_parsed: 已处理命令数量。
    :param message_parsed: 已处理消息数量。
    :param platform_name: 平台展示名称，例如 ``Telegram``，同一平台的全部实例共用。
    :param instance_id: 实例 ID，空字符串表示默认实例。
    :param client_name: 客户端名称，由平台展示名称与实例 ID 生成。
    :param peer_id: 当前 JobQueue 进程实例 ID。
    :param peer_role: 当前 JobQueue 进程角色。
    :param daemon_pid: 守护进程 PID，由守护进程明确传入，独立运行时为 None。
    :param hub_pid: 内置 JobQueue Hub 子进程 PID，未启用内置 Hub 时为 None。
    :param dirty_word_check: 是否启用文本过滤。
    :param web_render_status: WebRender 状态。
    :param use_url_manager: 是否启用 URLManager。
    :param use_url_md_format: 是否启用 URL Markdown 格式。
    """

    version = None
    subprocess = False
    binary_mode = False
    command_parsed = 0
    message_parsed = 0
    platform_name = ""
    # 空字符串表示默认实例。非空时必须匹配 INSTANCE_ID_PATTERN。
    instance_id = ""
    client_name = ""
    # JobQueue 运行实例 ID 在每次进程启动时均不相同。client_name 仍表示可竞争处理任务的服务组。
    peer_id = ""
    peer_role = ""
    # 守护进程与内置 Hub 不是 JobQueue 节点，其 PID 必须由守护进程在启动时明确传入。
    daemon_pid: int | None = None
    hub_pid: int | None = None
    dirty_word_check = False
    web_render_status = False
    use_url_manager = False
    use_url_md_format = False
    http_mock_enabled = False
    # 启用后，未命中模拟规则的请求直接失败，禁止访问真实网络。
    # 访问真实网络会引入重试与超时（默认 3 次 × 20 秒），可能使单个未录制 URL 拖慢测试超过 1 分钟。
    http_mock_strict = False

    # 实例 ID 的有效格式，限制字符集以确保其能安全拼接至 target_id 前缀与配置文件名。
    INSTANCE_ID_PATTERN = re.compile(r"^[a-z0-9_]{1,24}$")

    @classmethod
    def resolve_client_name(cls, platform_name: str, instance_id: str | None = None) -> str:
        """由平台展示名称与实例 ID 生成客户端名称。

        ``|`` 是 target_id 的段分隔符，``#`` 在 TOML 中为注释起始符，因此分隔符固定为 ``-``。
        既有数据库已按旧规则写入 target_id 前缀，默认实例（实例 ID 为空）必须保持原值，
        避免现有部署的场景与记录失去关联。

        :param platform_name: 平台展示名称，例如 ``Telegram``。
        :param instance_id: 实例 ID，省略时使用 ``cls.instance_id``。守护进程枚举各实例身份时
            必须明确传入，该对象本身不是任何实例，其 ``cls.instance_id`` 恒为空。
        :return: 默认实例返回平台展示名称本身，否则返回 ``<平台>-<实例 ID>``。
        """
        resolved = cls.instance_id if instance_id is None else instance_id
        if not resolved:
            return platform_name
        return f"{platform_name}-{resolved}"

    def __getattribute__(self, name: str) -> Any:
        scoped_var = _SCOPED_IDENTITY_VARS.get(name)
        if scoped_var is not None:
            scoped_value = scoped_var.get()
            if scoped_value is not _UNSET:
                return scoped_value
        return super().__getattribute__(name)


@contextmanager
def scoped_client_identity(
    client_name: str | None = None,
    platform_name: str | None = None,
    instance_id: str | None = None,
) -> Iterator[None]:
    """在当前协程上下文内临时覆盖 ``Info`` 的客户端身份属性。

    退出上下文时自动恢复进入前的绑定值，并发协程之间相互隔离。

    :param client_name: 客户端名称，省略且指定 ``platform_name`` 时自动按规则生成。
    :param platform_name: 平台展示名称，省略时保持外层绑定或类属性原始值。
    :param instance_id: 实例 ID，省略时保持外层绑定或类属性原始值。
    """
    tokens: list[tuple[ContextVar[Any], Token[Any]]] = []
    if instance_id is not None:
        tokens.append((_INSTANCE_ID_VAR, _INSTANCE_ID_VAR.set(instance_id)))
    if platform_name is not None:
        tokens.append((_PLATFORM_NAME_VAR, _PLATFORM_NAME_VAR.set(platform_name)))
    resolved_client_name = client_name
    if resolved_client_name is None and platform_name is not None:
        resolved_instance_id = Info.instance_id if instance_id is None else instance_id
        resolved_client_name = Info.resolve_client_name(platform_name, resolved_instance_id)
    if resolved_client_name is not None:
        tokens.append((_CLIENT_NAME_VAR, _CLIENT_NAME_VAR.set(resolved_client_name)))
    try:
        yield
    finally:
        for var, token in reversed(tokens):
            var.reset(token)


__all__ = ["Info", "Secret", "scoped_client_identity"]
