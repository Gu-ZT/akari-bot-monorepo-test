"""Web 适配器状态、输入状态生命周期、连接替换与退出清理单元测试。"""

import asyncio
import importlib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi import WebSocketDisconnect

import akaribot.adapters.web.client as web_client
from akaribot.adapters.web.config import WebConfig
from akaribot.adapters.web.context import WebContextManager
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.builtins.temp import Temp
from akaribot.testing import Tester, func_case


async def _test_webui_reports_full_state() -> bool:
    session = SessionInfo(
        target_id="Web|Group|state",
        target_from="Web|Group",
        client_name="Web",
        session_id="bot-state-web",
    )
    state = await WebContextManager.check_bot_state(session)
    return all(
        getattr(state, name) is True
        for name in (
            "available",
            "joined",
            "is_owner",
            "is_admin",
            "can_read_messages",
            "can_read_all_messages",
            "can_send_messages",
            "can_send_proactive_messages",
            "can_manage_messages",
            "can_manage_members",
            "can_restrict_members",
            "can_react",
            "can_send_private_messages",
        )
    )


async def _test_web_typing_end_cannot_miss_registration() -> bool:
    session = SimpleNamespace(session_id="web-typing-race", message_id="1")
    WebContextManager.context[session.session_id] = {"message": "hello"}

    class _FakeWebSocket:
        def __init__(self):
            self.statuses = []

        async def send_text(self, payload: str):
            self.statuses.append(payload)

    websocket = _FakeWebSocket()
    previous_websocket = Temp.data.get("web_chat_websocket")
    Temp.data["web_chat_websocket"] = websocket
    WebContextManager.context[session.session_id]["websocket"] = websocket
    try:
        await WebContextManager.start_typing(session)
        await WebContextManager.end_typing(session)
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        cleaned = (
            session.session_id not in WebContextManager.typing_flags
            and session.session_id not in WebContextManager.typing_tasks
        )
        return cleaned and not any('"status":"start"' in payload for payload in websocket.statuses)
    finally:
        if previous_websocket is None:
            Temp.data.pop("web_chat_websocket", None)
        else:
            Temp.data["web_chat_websocket"] = previous_websocket
        WebContextManager.context.pop(session.session_id, None)
        WebContextManager.typing_flags.pop(session.session_id, None)
        task = WebContextManager.typing_tasks.pop(session.session_id, None)
        if task:
            task.cancel()


async def _test_web_disconnect_keeps_newer_websocket() -> bool:
    with patch.object(WebConfig, "enable", False, create=True):
        web_bot = importlib.import_module("akaribot.adapters.web.bot")

    class _FakeWebSocket:
        def __init__(self):
            self.accepted = asyncio.Event()
            self.disconnect = asyncio.Event()

        async def accept(self):
            self.accepted.set()

        async def receive_text(self):
            await self.disconnect.wait()
            raise WebSocketDisconnect(code=1000)

        async def close(self):
            return None

    first = _FakeWebSocket()
    second = _FakeWebSocket()
    previous_websocket = Temp.data.get("web_chat_websocket")
    first_task = asyncio.create_task(web_bot.websocket_chat(first))
    second_task = None
    try:
        await asyncio.wait_for(first.accepted.wait(), timeout=1)
        if Temp.data.get("web_chat_websocket") is not first:
            return False

        second_task = asyncio.create_task(web_bot.websocket_chat(second))
        await asyncio.wait_for(second.accepted.wait(), timeout=1)
        if Temp.data.get("web_chat_websocket") is not second:
            return False

        first.disconnect.set()
        await asyncio.wait_for(first_task, timeout=1)
        return Temp.data.get("web_chat_websocket") is second
    finally:
        first.disconnect.set()
        second.disconnect.set()
        tasks = [first_task]
        if second_task:
            tasks.append(second_task)
        await asyncio.gather(*tasks, return_exceptions=True)
        if previous_websocket is None:
            Temp.data.pop("web_chat_websocket", None)
        else:
            Temp.data["web_chat_websocket"] = previous_websocket


async def _run_web_lifespan(raise_inside: bool) -> bool:
    if not hasattr(web_client, "client_cleanup"):
        return False

    client_init = AsyncMock()
    client_cleanup = AsyncMock()
    union_info = SimpleNamespace(edit_attr=AsyncMock())
    resolve_union = AsyncMock(return_value=union_info)

    caught = False
    with (
        patch.object(web_client, "client_init", new=client_init),
        patch.object(web_client, "client_cleanup", new=client_cleanup),
        patch.object(web_client.SenderUnionInfo, "resolve_union", new=resolve_union),
        patch.object(web_client, "dist_path", new=Path("__missing_webui__")),
    ):
        try:
            async with web_client.lifespan(web_client.app):
                if raise_inside:
                    raise RuntimeError("lifespan body failed")
        except RuntimeError as exc:
            caught = str(exc) == "lifespan body failed"

    return (
        client_init.await_count == 1
        and resolve_union.await_count == 1
        and union_info.edit_attr.await_count == 1
        and client_cleanup.await_count == 1
        and (caught if raise_inside else not caught)
    )


async def _test_web_lifespan_cleans_up_after_application_error():
    return await _run_web_lifespan(True)


@func_case
async def test_web_platform(tester: Tester):
    """Web 适配器权限状态、输入状态生命周期、连接替换与异常退出清理测试。"""
    await tester.test(_test_webui_reports_full_state, "WebUI 返回完整机器人权限")
    await tester.test(_test_web_typing_end_cannot_miss_registration, "Web 输入状态启动与停止并发竞争")
    await tester.test(_test_web_disconnect_keeps_newer_websocket, "Web 旧连接断开时保留新连接")
    await tester.test(_test_web_lifespan_cleans_up_after_application_error, "Web lifespan 异常退出时清理客户端")
    return tester
