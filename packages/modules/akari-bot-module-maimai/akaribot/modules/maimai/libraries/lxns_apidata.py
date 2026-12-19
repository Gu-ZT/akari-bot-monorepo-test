"""落雪咖啡屋（LXNS）舞萌 DX 成绩适配层。"""

from typing import Any

import orjson

from akaribot.core.api import Bot, ActionText, ActionTextElement, I18NContext, ConfigValueError, Logger
from akaribot.core.constants.path import cache_path
from .lxns_oauth import (
    LXNS_API_BASE,
    LXNS_DEVELOPER_ENABLED,
    LXNS_MAIMAI_PLAYER_URL,
    LXNS_OAUTH_ENABLED,
    LxnsTokenRevoked,
    fetch_player_field,
    request_developer_data,
    request_player_data,
    unwrap,
)
from .maimaidx_mapping import plate_mapping, sd_plate_mapping
from .maimaidx_music import TotalList
from ..database.models import LxnsProberBindInfo

LXNS_MAIMAI_BESTS_URL = f"{LXNS_API_BASE}/user/maimai/player/bests"
LXNS_MAIMAI_SCORES_URL = f"{LXNS_API_BASE}/user/maimai/player/scores"

# 开发者端点按好友码定位，支持查询任意玩家。好友码相同即同一账号，查询自身与查询他人共用同一逻辑。
LXNS_MAIMAI_PLAYER_BY_FRIEND_CODE_URL = f"{LXNS_API_BASE}/maimai/player/{{friend_code}}"
LXNS_MAIMAI_BESTS_BY_FRIEND_CODE_URL = f"{LXNS_API_BASE}/maimai/player/{{friend_code}}/bests"

# 落雪将标准与 DX 谱面记录在同一曲目 ID 下，水鱼则为 DX 谱面的 ID 增加 10000，相互转换时按此
# 偏移量加减计算。宴会场曲目（ID 大于或等于 100000）原样保留 ID，跳过偏移量换算。
MAIMAI_DX_ID_OFFSET = 10000
MAIMAI_UTAGE_ID_MIN = 100000

# 落雪谱面类型至水鱼展示类型的映射表。宴会场曲目不区分谱面类型，按照标准谱面处理。
_CHART_TYPE_DF = {"standard": "SD", "dx": "DX", "utage": "SD"}

total_list = TotalList()


def lxns_to_df_id(song_id: Any, chart_type: str | None = None) -> str:
    """将落雪曲目 ID 转换为水鱼格式的 ID。

    :param song_id: 落雪曲目 ID。
    :param chart_type: 谱面类型，`standard` 或 `dx`。
    :return: 水鱼格式的曲目 ID。无法解析时返回空字符串。
    """
    try:
        sid = int(song_id)
    except (TypeError, ValueError):
        return ""
    if sid >= MAIMAI_UTAGE_ID_MIN:
        return str(sid)
    if chart_type == "dx":
        sid += MAIMAI_DX_ID_OFFSET
    return str(sid)


def df_to_lxns_id(song_id: Any) -> str:
    """将水鱼格式的曲目 ID 还原为落雪曲目 ID。

    :param song_id: 水鱼格式的曲目 ID。
    :return: 落雪曲目 ID。无法解析时返回空字符串。
    """
    try:
        sid = int(song_id)
    except (TypeError, ValueError):
        return ""
    if is_dx_id(sid):
        sid -= MAIMAI_DX_ID_OFFSET
    return str(sid)


def is_dx_id(song_id: Any) -> bool:
    """判断水鱼格式的曲目 ID 是否指向 DX 谱面。

    :param song_id: 水鱼格式的曲目 ID。
    :return: 是否属于 DX 谱面。
    """
    try:
        sid = int(song_id)
    except (TypeError, ValueError):
        return False
    return MAIMAI_DX_ID_OFFSET <= sid < MAIMAI_UTAGE_ID_MIN


def score_rating(score: dict, ds: float) -> int:
    """读取或计算单曲 Rating。

    :param score: 落雪成绩。
    :param ds: 该谱面的定数。
    :return: 单曲 Rating。
    """
    rating = score.get("dx_rating")
    if rating is not None:
        return int(rating)
    if not ds:
        return 0
    from .maimaidx_utils import compute_rating

    return compute_rating(ds, float(score.get("achievements") or 0))


def map_score(score: dict, music: Any = None) -> dict:
    """将一条落雪成绩转换为水鱼格式。

    :param score: 落雪成绩。
    :param music: 本机曲库中对应的曲目，可为空。
    :return: 水鱼格式的成绩字典。
    """
    level_index = int(score.get("level_index") or 0)
    ds = 0.0
    if music and level_index < len(music.get("ds", [])):
        ds = float(music.get("ds", [])[level_index])
    title = score.get("song_name") or (music.get("title", "") if music else "")
    return {
        "song_id": lxns_to_df_id(score.get("id"), score.get("type")),
        "title": title,
        "type": _CHART_TYPE_DF.get(str(score.get("type", "")), "SD"),
        "level": score.get("level", ""),
        "level_index": level_index,
        "ds": ds,
        "achievements": float(score.get("achievements") or 0),
        "fc": score.get("fc") or "",
        "fs": score.get("fs") or "",
        "dxScore": int(score.get("dx_score") or 0),
        "rate": score.get("rate") or "",
        "ra": score_rating(score, ds),
    }


def top_rated(records: list[dict], count: int) -> list[dict]:
    """按单曲 Rating 降序截取前若干条成绩。

    :param records: 水鱼格式的成绩列表。
    :param count: 保留的记录条数。
    :return: 排序后的成绩列表。
    """
    return sorted(records, key=lambda record: record.get("ra", 0), reverse=True)[:count]


def plate_versions(version: str) -> list[str]:
    """返回版本标识对应的查分器版本名称，用于名牌板筛选。

    :param version: 名牌板的版本标识，例如 `舞`、`真`。
    :return: 版本名称列表。无法识别时为空列表。
    """
    if version == "真":
        return ["maimai", "maimai PLUS"]
    if version in ("覇", "舞"):
        return list(set(sd_plate_mapping.values()))
    if version in plate_mapping and version != "初":
        return [plate_mapping[version]]
    return []


def _rebind_cmd(msg: Bot.MessageSession) -> ActionTextElement:
    return ActionText(f"{msg.session_info.prefixes[0]}maimai bind lx")


def _cache_file(msg: Bot.MessageSession, name: str):
    cache_dir = cache_path / "maimai-record"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir / f"{(msg.session_info.sender_id or '').replace('|', '_')}_{name}.json"


async def get_bind_info(msg: Bot.MessageSession) -> LxnsProberBindInfo:
    """获取该用户的落雪绑定记录。

    :param msg: 消息会话。
    :return: 该用户的绑定记录。
    """
    bind_info = await LxnsProberBindInfo.get_by_sender_id(msg, create=False)
    if not bind_info or not bind_info.refresh_token:
        await msg.finish(
            I18NContext(
                "maimai.message.user_unbound",
                cmd=ActionText(f"{msg.session_info.prefixes[0]}maimai bind lx"),
            )
        )
    return bind_info


async def _prompt_error(msg: Bot.MessageSession, e: Exception) -> None:
    if isinstance(e, LxnsTokenRevoked):
        Logger.warning(f"LXNS refresh token is no longer valid: {e}")
        await msg.finish(I18NContext("maimai.message.oauth.lx.revoked", cmd=_rebind_cmd(msg)))
    if str(e).startswith(("400", "404")):
        await msg.finish(I18NContext("maimai.message.user_not_found.lx"))
    if str(e).startswith("403"):
        await msg.finish(I18NContext("maimai.message.forbidden"))
    if str(e).startswith("429"):
        await msg.send_message(I18NContext("maimai.message.oauth.rate_limit"))
    Logger.exception()


async def _with_cache(msg: Bot.MessageSession, cache_file, fetch):
    try:
        data = await fetch()
    except Exception as e:
        await _prompt_error(msg, e)
        if not cache_file.exists():
            raise e
        try:
            with open(cache_file, "rb") as f:
                data = orjson.loads(f.read())
        except Exception:
            raise e
        await msg.send_message(I18NContext("maimai.message.use_cache"))
        return data
    if data:
        try:
            with open(cache_file, "wb") as f:
                f.write(orjson.dumps(data))
        except Exception:
            Logger.exception()
    return data


def _require_oauth() -> None:
    if not LXNS_OAUTH_ENABLED:
        raise ConfigValueError("{I18N:error.config.secret.not_found}")


def _require_developer() -> None:
    if not LXNS_DEVELOPER_ENABLED:
        raise ConfigValueError("{I18N:error.config.secret.not_found}")


async def fetch_player(bind_info: LxnsProberBindInfo) -> dict:
    profile = unwrap(await request_player_data(bind_info, LXNS_MAIMAI_PLAYER_URL))
    return profile if isinstance(profile, dict) else {}


async def fetch_scores(bind_info: LxnsProberBindInfo) -> list[dict]:
    resp = unwrap(await request_player_data(bind_info, LXNS_MAIMAI_SCORES_URL))
    scores = resp.get("scores", []) if isinstance(resp, dict) else resp
    if not isinstance(scores, list):
        return []
    return [score for score in scores if isinstance(score, dict)]


async def load_scores(msg: Bot.MessageSession, bind_info: LxnsProberBindInfo, use_cache: bool = True) -> list[dict]:
    if not use_cache:
        return await fetch_scores(bind_info)
    return await _with_cache(msg, _cache_file(msg, "maimaidx_lx_scores"), lambda: fetch_scores(bind_info))


async def map_scores(scores: list[dict]) -> list[dict]:
    total = await total_list.get()
    return [map_score(score, total.by_id(lxns_to_df_id(score.get("id"), score.get("type")))) for score in scores]


async def get_total_record_lx(
    msg: Bot.MessageSession,
    utage: bool = False,
    use_cache: bool = True,
) -> dict:
    """获取完整成绩，格式与水鱼的 `/player/records` 一致。

    :param msg: 消息会话。
    :param utage: 是否保留宴会场曲目。
    :param use_cache: 是否读写本机缓存。
    :return: 包含 `nickname`、`rating` 与 `records` 的成绩字典。
    """
    _require_oauth()
    bind_info = await get_bind_info(msg)

    async def fetch():
        player = await fetch_player(bind_info)
        records = await map_scores(await fetch_scores(bind_info))
        if not utage:
            records = [record for record in records if int(record["song_id"] or 0) < MAIMAI_UTAGE_ID_MIN]
        return {
            "nickname": player.get("name", ""),
            "username": player.get("name", ""),
            "rating": player.get("rating", 0),
            "records": records,
        }

    return await _with_cache(msg, _cache_file(msg, "maimaidx_lx_total_record"), fetch)


def _raw_scores(data: dict | None, key: str) -> list[dict]:
    scores = (data or {}).get(key)
    if not isinstance(scores, list):
        return []
    return [score for score in scores if isinstance(score, dict)]


async def map_bests(bests: dict | None) -> dict:
    """将落雪按旧曲与现曲返回的 Best 转换为水鱼格式的 B35 与 B15。

    :param bests: 包含 `standard` 与 `dx` 2 组成绩的落雪响应。
    :return: 包含 `sd`（B35）与 `dx`（B15）2 份成绩列表的字典。
    """
    return {
        "sd": top_rated(await map_scores(_raw_scores(bests, "standard")), 35),
        "dx": top_rated(await map_scores(_raw_scores(bests, "dx")), 15),
    }


async def split_bests(scores: list[dict]) -> dict:
    records = await map_scores(scores)
    return {
        "sd": top_rated([record for record in records if record["type"] == "SD"], 35),
        "dx": top_rated([record for record in records if record["type"] == "DX"], 15),
    }


async def fetch_player_by_friend_code(friend_code: str) -> dict:
    resp = await request_developer_data(LXNS_MAIMAI_PLAYER_BY_FRIEND_CODE_URL.format(friend_code=friend_code))
    return resp if isinstance(resp, dict) else {}


async def fetch_bests_by_friend_code(friend_code: str) -> dict:
    resp = await request_developer_data(LXNS_MAIMAI_BESTS_BY_FRIEND_CODE_URL.format(friend_code=friend_code))
    return resp if isinstance(resp, dict) else {}


async def get_record_lx_dev(msg: Bot.MessageSession, friend_code: str, use_cache: bool = True) -> dict:
    """通过开发者端点按好友码获取 B35 与 B15，格式与水鱼的 `/query/player` 一致。

    :param msg: 消息会话。
    :param friend_code: 落雪好友码。
    :param use_cache: 是否读写本机缓存。
    :return: 包含 `nickname`、`rating` 与 `charts.sd` / `charts.dx` 的成绩字典。
    """
    _require_developer()

    async def fetch():
        player = await fetch_player_by_friend_code(friend_code)
        bests = await fetch_bests_by_friend_code(friend_code)
        charts = await map_bests(bests)
        return {
            "nickname": player.get("name", ""),
            "username": player.get("name", ""),
            "rating": player.get("rating", 0),
            "charts": charts,
        }

    return await _with_cache(msg, _cache_file(msg, f"maimaidx_bests_lx_{friend_code}"), fetch)


async def get_record_lx_oauth(msg: Bot.MessageSession, bind_info: LxnsProberBindInfo, use_cache: bool = True) -> dict:
    _require_oauth()

    async def fetch():
        player = await fetch_player(bind_info)
        try:
            resp = unwrap(await request_player_data(bind_info, LXNS_MAIMAI_BESTS_URL))
        except LxnsTokenRevoked:
            raise
        except Exception:
            # 该端点未在文档中记载，请求失败时回退至获取全量成绩并自行划分。
            Logger.exception()
            resp = None
        if isinstance(resp, dict) and (resp.get("standard") or resp.get("dx")):
            charts = await map_bests(resp)
        else:
            charts = await split_bests(await fetch_scores(bind_info))
        return {
            "nickname": player.get("name", ""),
            "username": player.get("name", ""),
            "rating": player.get("rating", 0),
            "charts": charts,
        }

    return await _with_cache(msg, _cache_file(msg, "maimaidx_bests_lx"), fetch)


async def get_record_lx(
    msg: Bot.MessageSession,
    token: LxnsProberBindInfo | None = None,
    friend_code: str = "",
    use_cache: bool = True,
) -> dict:
    """获取 B35 与 B15，格式与水鱼的 `/query/player` 一致。

    :param msg: 消息会话。
    :param token: 该用户的落雪绑定记录。为空时自行解析。
    :param friend_code: 要查询的好友码。为空时查询绑定账号。
    :param use_cache: 是否读写本机缓存。
    :return: 包含 `nickname`、`rating` 与 `charts.sd` / `charts.dx` 的成绩字典。
    """
    if friend_code:
        return await get_record_lx_dev(msg, friend_code, use_cache)
    if not token or not token.refresh_token:
        token = await get_bind_info(msg)
    if LXNS_DEVELOPER_ENABLED:
        own_code = await fetch_player_field(token, "friend_code", LXNS_MAIMAI_PLAYER_URL)
        if own_code:
            return await get_record_lx_dev(msg, own_code, use_cache)
    return await get_record_lx_oauth(msg, token, use_cache)


async def get_song_record_lx(msg: Bot.MessageSession, sid: str | list[str], use_cache: bool = True) -> dict:
    """获取指定曲目全部难度的成绩，格式与水鱼的 `/player/record` 一致。

    :param msg: 消息会话。
    :param sid: 水鱼格式的曲目 ID，可为列表。
    :param use_cache: 是否读写本机缓存。
    :return: 曲目 ID 到该曲成绩列表的映射。无成绩时为空字典。
    """
    ids = [str(s) for s in (sid if isinstance(sid, list) else [sid])]
    data = await get_total_record_lx(msg, utage=True, use_cache=use_cache)
    result = {}
    for i in ids:
        entries = [record for record in data.get("records", []) if str(record["song_id"]) == i]
        if entries:
            result[i] = entries
    return result


async def get_plate_lx(msg: Bot.MessageSession, payload: dict, version: str, use_cache: bool = True) -> dict:
    """按版本整理名牌板所需的成绩列表，格式与水鱼的 `verlist` 一致。

    :param msg: 消息会话。
    :param payload: 包含版本列表的查询参数，由调用方按名牌板填入。
    :param version: 名牌板的版本标识。参数未提供版本名称时据此推断。
    :param use_cache: 是否读写本机缓存。
    :return: 包含 `verlist` 的成绩字典。
    """
    _require_oauth()
    bind_info = await get_bind_info(msg)
    versions = {str(v) for v in (payload or {}).get("version", [])} or set(plate_versions(version))

    async def fetch():
        total = await total_list.get()
        verlist = []
        for score in await load_scores(msg, bind_info, use_cache):
            song_id = lxns_to_df_id(score.get("id"), score.get("type"))
            if not song_id or int(song_id) >= MAIMAI_UTAGE_ID_MIN:
                continue
            music = total.by_id(song_id)
            if versions and (not music or music.get("basic_info", {}).get("from") not in versions):
                continue
            verlist.append(
                {
                    "id": song_id,
                    "level_index": int(score.get("level_index") or 0),
                    "achievements": float(score.get("achievements") or 0),
                    "fc": score.get("fc") or "",
                    "fs": score.get("fs") or "",
                }
            )
        return {"verlist": verlist}

    return await _with_cache(msg, _cache_file(msg, f"maimaidx_lx_plate_{version}"), fetch)
