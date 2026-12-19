"""Telegram 适配器状态映射、成员事件、导入隔离与退出清理单元测试。"""

import importlib
import json
import subprocess
import sys
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from aiogram.enums import ChatMemberStatus

from akaribot.adapters.telegram import events as telegram_events
from akaribot.adapters.telegram.config import AiogramConfig, AiogramSecretConfig
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.testing import Tester, func_case

_FORBIDDEN_CHAT_ADAPTER_MODULES = (
    "akaribot.core.utils.web_render",
    "akaribot.core.queue.server",
    "playwright",
    "tortoise",
    "asyncmy",
)

# 停用自动轮询并提供占位令牌，使子进程跳过网络连接与令牌校验。
_TELEGRAM_BOT_IMPORT_SCRIPT = (
    "from unittest.mock import patch\n"
    "from akaribot.adapters.telegram.config import AiogramConfig, AiogramSecretConfig\n"
    "with (\n"
    "    patch.object(AiogramConfig, 'enable', False, create=True),\n"
    "    patch.object(AiogramConfig, 'telegram_api_url', '', create=True),\n"
    "    patch.object(\n"
    "        AiogramSecretConfig,\n"
    "        'telegram_token',\n"
    "        '123456:ABC-DEF1234ghIkl-zyx57W2v1u123ew11',\n"
    "        create=True,\n"
    "    ),\n"
    "):\n"
    "    import akaribot.adapters.telegram.bot\n"
)


def _run_isolated_import_guard(script: str, forbidden: tuple[str, ...]) -> bool:
    check_script = (
        "import sys\n"
        f"{script}\n"
        f"forbidden = {forbidden!r}\n"
        "loaded = [\n"
        "    prefix for prefix in forbidden\n"
        "    if any(name == prefix or name.startswith(prefix + '.') for name in sys.modules)\n"
        "]\n"
        "assert not loaded, f'unexpected modules loaded: {loaded}'\n"
    )
    probe = subprocess.run(
        [sys.executable, "-c", check_script],
        capture_output=True,
        timeout=30,
        check=False,
    )
    return probe.returncode == 0


async def _capture_event(module, callback, *args, **kwargs):
    event_info = SimpleNamespace()
    assign = AsyncMock(return_value=event_info)
    process = AsyncMock(return_value="task-id")
    with patch.object(module.EventInfo, "assign", new=assign), patch.object(module.Bot, "process_event", new=process):
        result = await callback(*args, **kwargs)

    process.assert_awaited_once_with(event_info)
    return result, assign.await_args.kwargs


def _event_matches(actual, expected) -> bool:
    # 仅校验预期字典中声明的字段，避免平台新增事件字段触发误报。
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(
            key in actual and _event_matches(actual[key], value) for key, value in expected.items()
        )
    return actual == expected


async def _test_telegram_chat_member_status_uses_enum_value() -> bool:
    with (
        patch.object(AiogramConfig, "enable", False, create=True),
        patch.object(
            AiogramSecretConfig,
            "telegram_token",
            "123456:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghij",
            create=True,
        ),
    ):
        telegram_context = importlib.import_module("akaribot.adapters.telegram.context")
    session = SessionInfo(
        target_id="Telegram|Group|-10001",
        target_from="Telegram|Group",
        client_name="Telegram",
        session_id="bot-state-telegram",
    )
    member = SimpleNamespace(
        status=ChatMemberStatus.ADMINISTRATOR,
        can_delete_messages=True,
        can_restrict_members=True,
        can_promote_members=False,
        model_dump=lambda mode: {"status": "administrator"},
    )
    with (
        patch.object(
            telegram_context.aiogram_bot,
            "get_chat",
            new=AsyncMock(return_value=SimpleNamespace(id=-10001, type="group")),
        ),
        patch.object(telegram_context.aiogram_bot, "me", new=AsyncMock(return_value=SimpleNamespace(id=42))),
        patch.object(telegram_context.aiogram_bot, "get_chat_member", new=AsyncMock(return_value=member)),
    ):
        state = await telegram_context.TelegramContextManager.check_bot_state(session)
    return (
        state.joined is True
        and state.is_admin is True
        and state.can_manage_messages is True
        and state.can_restrict_members is True
        and state.raw["status"] == "administrator"
    )


async def _test_telegram_group_members_joined():
    joined_at = datetime(2026, 8, 18, 12, 1, tzinfo=UTC)
    message = SimpleNamespace(
        chat=SimpleNamespace(type="supergroup", id=-10001),
        new_chat_members=[SimpleNamespace(id=1), SimpleNamespace(id=2), SimpleNamespace(id=3)],
        date=joined_at,
        message_id=101,
    )
    dispatch = AsyncMock()
    with patch.object(telegram_events, "member_joined", new=dispatch):
        await telegram_events.handle_new_chat_members(message, bot_id=2, ignored_sender=["Telegram|User|3"])

    dispatch.assert_awaited_once_with(
        1,
        -10001,
        "supergroup",
        joined_at=joined_at,
        message_id=101,
    )

    result, event = await _capture_event(
        telegram_events,
        telegram_events.member_joined,
        1,
        -10001,
        "supergroup",
        joined_at,
        101,
    )
    json.dumps(event["data"])
    return result == "task-id" and _event_matches(
        event,
        {
            "event_name": "member_joined",
            "target_id": "Telegram|Supergroup|-10001",
            "target_from": "Telegram|Supergroup",
            "client_name": "Telegram",
            "sender_id": "Telegram|User|1",
            "sender_from": "Telegram|User",
            "data": {"joined_at": joined_at.isoformat(), "message_id": "101"},
        },
    )


async def _test_telegram_group_member_left():
    left_at = datetime(2026, 8, 18, 12, 2, tzinfo=UTC)
    message = SimpleNamespace(
        chat=SimpleNamespace(type="group", id=-10002),
        left_chat_member=SimpleNamespace(id=4),
        date=left_at,
        message_id=102,
    )
    dispatch = AsyncMock()
    with patch.object(telegram_events, "member_left", new=dispatch):
        await telegram_events.handle_left_chat_member(message, bot_id=2, ignored_sender=[])

    dispatch.assert_awaited_once_with(
        4,
        -10002,
        "group",
        left_at=left_at,
        message_id=102,
    )

    result, event = await _capture_event(
        telegram_events,
        telegram_events.member_left,
        4,
        -10002,
        "group",
        left_at,
        102,
    )
    json.dumps(event["data"])
    return result == "task-id" and _event_matches(
        event,
        {
            "event_name": "member_left",
            "target_id": "Telegram|Group|-10002",
            "target_from": "Telegram|Group",
            "client_name": "Telegram",
            "sender_id": "Telegram|User|4",
            "sender_from": "Telegram|User",
            "data": {"left_at": left_at.isoformat(), "message_id": "102"},
        },
    )


def _test_telegram_imports_stay_in_platform_process() -> bool:
    config_ok = _run_isolated_import_guard(
        "import akaribot.adapters.telegram.config",
        ("aiogram", *_FORBIDDEN_CHAT_ADAPTER_MODULES),
    )
    builder_ok = _run_isolated_import_guard(
        "import akaribot.adapters.telegram.message_builder",
        _FORBIDDEN_CHAT_ADAPTER_MODULES,
    )
    bot_ok = _run_isolated_import_guard(_TELEGRAM_BOT_IMPORT_SCRIPT, _FORBIDDEN_CHAT_ADAPTER_MODULES)
    return config_ok and builder_ok and bot_ok


async def _test_telegram_shutdown_cleans_core_client():
    with (
        patch("aiogram.client.bot.validate_token", return_value=None),
        patch.object(AiogramConfig, "enable", False),
    ):
        telegram_bot_module = importlib.import_module("akaribot.adapters.telegram.bot")
    try:
        if not hasattr(telegram_bot_module, "on_shutdown") or not hasattr(telegram_bot_module, "client_cleanup"):
            return False
        cleanup = AsyncMock()
        with patch.object(telegram_bot_module, "client_cleanup", new=cleanup):
            await telegram_bot_module.on_shutdown()
        return cleanup.await_count == 1
    finally:
        await telegram_bot_module.aiogram_bot.session.close()


@func_case
async def test_telegram_platform(tester: Tester):
    """Telegram 适配器状态映射、成员事件、导入隔离与退出清理测试。"""
    await tester.test(_test_telegram_chat_member_status_uses_enum_value, "Telegram 映射 ChatMember 状态")
    await tester.test(_test_telegram_group_members_joined, "Telegram 群组成员加入事件转换测试")
    await tester.test(_test_telegram_group_member_left, "Telegram 群组成员离开事件转换测试")
    await tester.test(_test_telegram_imports_stay_in_platform_process, "Telegram 重型依赖保持平台进程隔离")
    await tester.test(_test_telegram_shutdown_cleans_core_client, "Telegram 退出时清理核心客户端")
    return tester
