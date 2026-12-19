"""phigros 历史版本曲目信息兼容性单元测试。"""

from unittest.mock import patch

from akaribot.core.builtins.session.features import Features
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.builtins.session.internal import MessageSession
from akaribot.core.constants.exceptions import SessionFinished
from akaribot.testing import func_case, Tester
from akaribot.modules.phigros import _require_song_info
from akaribot.modules.phigros.libraries.assets import (
    is_legacy_song_info,
    parse_difficulty_tsv,
    to_difficulty_table,
)

# 旧版曲目信息中的曲目 ID 规范化为小写，作曲字段名称为 composer，定数以字符串存储。
LEGACY_SONG_INFO = {
    "glaciaxion.sunsetray": {
        "name": "Glaciaxion",
        "composer": "SunsetRay",
        "diff": {"EZ": "1.0", "HD": "6.5", "IN": "12.6", "AT": "-"},
    },
    "credits.frums": {
        "name": "Credits",
        "composer": "Frums",
        "diff": {"EZ": "-", "HD": "-", "IN": "-"},
    },
}

# 当前 assets.py 生成的曲目 ID 保留原始大小写与标点，定数为浮点数。
CURRENT_SONG_INFO = {
    "Glaciaxion.SunsetRay": {
        "name": "Glaciaxion",
        "artist": "SunsetRay",
        "illustrator": "艾若拉",
        "charter": {"EZ": "Barbarianerman"},
        "diff": {"EZ": 1.0, "HD": 6.5, "IN": 12.6},
    },
}


def _test_to_difficulty_table_tolerates_legacy_values():
    table = to_difficulty_table(LEGACY_SONG_INFO)
    return table["glaciaxion.sunsetray"] == [1.0, 6.5, 12.6, 0.0, 0.0] and table["credits.frums"] == [0.0] * 5


def _test_is_legacy_song_info():
    return (
        is_legacy_song_info(LEGACY_SONG_INFO) is True
        and is_legacy_song_info(CURRENT_SONG_INFO) is False
        and is_legacy_song_info({}) is False
    )


def _test_parse_difficulty_tsv_skips_non_numeric():
    diff = parse_difficulty_tsv("Glaciaxion.SunsetRay\t1.0\t6.5\t-\n")
    return diff["Glaciaxion.SunsetRay"] == {"EZ": 1.0, "HD": 6.5}


async def _prompt_key_of(song_info: dict) -> str | None:
    session_info = await SessionInfo.assign(
        target_id="TEST|Group|phigros_legacy",
        target_from="TEST|Group",
        client_name="TEST",
        sender_id="TEST|1",
        features=Features(),
    )
    msg = MessageSession(session_info=session_info)
    captured = {}

    async def _finish(self, message_chain=None, **kwargs):
        captured["key"] = getattr(message_chain, "key", None)
        raise SessionFinished

    with (
        patch("akaribot.modules.phigros.song_info_exists", return_value=True),
        patch("akaribot.modules.phigros.load_song_info", return_value=song_info),
        patch.object(MessageSession, "finish", new=_finish),
    ):
        try:
            await _require_song_info(msg)
        except SessionFinished:
            return captured.get("key")
    return None


async def _test_require_song_info_rejects_legacy():
    return await _prompt_key_of(LEGACY_SONG_INFO) == "phigros.message.file_outdated"


async def _test_require_song_info_accepts_current():
    return await _prompt_key_of(CURRENT_SONG_INFO) is None


@func_case
async def test_phigros_legacy_assets(tester: Tester):
    """phigros 历史版本曲目信息的容错与识别测试。"""
    await tester.test(_test_to_difficulty_table_tolerates_legacy_values, "旧版字符串定数容错")
    await tester.test(_test_is_legacy_song_info, "旧版结构识别")
    await tester.test(_test_parse_difficulty_tsv_skips_non_numeric, "跳过 TSV 中的非数值占位符")
    await tester.test(_test_require_song_info_rejects_legacy, "拦截旧版结构并提示重新生成")
    await tester.test(_test_require_song_info_accepts_current, "当前结构正常放行")
    return tester
