"""Discord 适配器状态、初始化、管理、成员事件、资源清理与导入隔离单元测试。"""

import asyncio
import json
import subprocess
import sys
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call, patch

import discord

import akaribot.adapters.discord.bot as discord_bot_module
import akaribot.adapters.discord.client as discord_client
import akaribot.adapters.discord.context as discord_context
import akaribot.adapters.discord.events as discord_events
import akaribot.adapters.discord.slash_context as discord_slash_context
import akaribot.adapters.discord.slash_parser as discord_slash_parser
from akaribot.adapters.discord.context import DiscordContextManager
from akaribot.adapters.discord.info import sender_prefix, target_channel_prefix, target_dm_channel_prefix
from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.testing import Tester, func_case

_FORBIDDEN_CHAT_ADAPTER_MODULES = (
    "akaribot.core.utils.web_render",
    "akaribot.core.queue.server",
    "playwright",
    "tortoise",
    "asyncmy",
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


async def _reset_discord_client_init_task() -> None:
    task = discord_client._client_init_task
    if task is not None and not task.done():
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    discord_client._client_init_task = None


async def _test_discord_permission_state_maps_effective_channel_permissions() -> bool:
    permissions = discord.Permissions(
        view_channel=True,
        read_message_history=True,
        send_messages=True,
        manage_messages=True,
        moderate_members=True,
        add_reactions=True,
    )
    member = type("Member", (), {"id": 42, "guild_permissions": permissions})()
    guild = type("Guild", (), {"id": 7, "owner_id": 99, "me": member})()
    channel = type(
        "Channel",
        (),
        {"id": 8, "guild": guild, "permissions_for": lambda self, _: permissions},
    )()
    bot_user = type("User", (), {"id": 42})()
    session = SessionInfo(
        target_id="Discord|Channel|8",
        target_from="Discord|Channel",
        client_name="Discord",
        session_id="bot-state-discord",
    )
    with (
        patch.object(DiscordContextManager, "context", {session.session_id: type("Ctx", (), {"channel": channel})()}),
        patch.object(discord_context, "discord_bot", SimpleNamespace(user=bot_user)),
    ):
        state = await DiscordContextManager.check_bot_state(session)
    return (
        state.available is True
        and state.can_read_messages is True
        and state.can_manage_messages is True
        and state.can_restrict_members is True
        and state.permissions["moderate_members"] is True
    )


async def _test_concurrent_discord_events_share_initialization():
    await _reset_discord_client_init_task()
    started = asyncio.Event()
    release = asyncio.Event()
    calls = 0

    async def initialize(*args, **kwargs):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()

    try:
        with patch.object(discord_client, "client_init", new=initialize):
            first = asyncio.create_task(discord_client.ensure_client_initialized())
            await asyncio.wait_for(started.wait(), timeout=1)
            second = asyncio.create_task(discord_client.ensure_client_initialized())
            await asyncio.sleep(0)
            both_waiting = not first.done() and not second.done()

            release.set()
            await asyncio.gather(first, second)
            await discord_client.ensure_client_initialized()

        return calls == 1 and both_waiting
    finally:
        await _reset_discord_client_init_task()


async def _test_failed_discord_initialization_can_retry():
    await _reset_discord_client_init_task()
    calls = 0

    async def initialize(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("first initialization failed")

    try:
        with patch.object(discord_client, "client_init", new=initialize):
            try:
                await discord_client.ensure_client_initialized()
            except RuntimeError:
                pass
            else:
                return False

            await discord_client.ensure_client_initialized()
            return calls == 2
    finally:
        await _reset_discord_client_init_task()


async def _test_slash_session_waits_for_initialization():
    started = asyncio.Event()
    release = asyncio.Event()
    assigned = SimpleNamespace()
    assign = AsyncMock(return_value=assigned)

    class FakeApplicationContext:
        channel = SimpleNamespace(id=20)
        author = SimpleNamespace(id=1, name="tester")
        command = SimpleNamespace(id=30, __str__=lambda self: "wiki")

    async def wait_for_initialization():
        started.set()
        await release.wait()

    with (
        patch.object(discord_slash_parser.discord, "ApplicationContext", FakeApplicationContext),
        patch.object(discord_slash_parser, "ensure_client_initialized", new=wait_for_initialization),
        patch.object(discord_slash_parser.SessionInfo, "assign", new=assign),
    ):
        task = asyncio.create_task(discord_slash_parser.ctx_to_session(FakeApplicationContext(), "search"))
        await asyncio.wait_for(started.wait(), timeout=1)
        assign_blocked = assign.await_count == 0 and not task.done()
        release.set()
        result = await task

    return assign_blocked and result is assigned and assign.await_count == 1


async def _test_discord_permission_groups():
    role_10 = SimpleNamespace(id=10)
    role_20 = SimpleNamespace(id=20)
    member_1 = SimpleNamespace(add_roles=AsyncMock(), remove_roles=AsyncMock())
    member_2 = SimpleNamespace(add_roles=AsyncMock(), remove_roles=AsyncMock())
    guild = SimpleNamespace(
        id=123,
        get_role=Mock(side_effect=lambda role_id: {10: role_10, 20: role_20}.get(role_id)),
        fetch_roles=AsyncMock(),
        fetch_member=AsyncMock(side_effect=lambda member_id: {1: member_1, 2: member_2}[member_id]),
    )
    session = SessionInfo(
        target_id="Discord|Guild|123",
        target_from="Discord|Guild",
        client_name="Discord",
    )

    with patch("akaribot.adapters.discord.context.get_discord_guild", new=AsyncMock(return_value=guild)):
        await DiscordContextManager.grant_permission_group(
            session,
            ["Discord|Client|1", "Discord|Client|2"],
            ["10", "20"],
            "test",
        )
        await DiscordContextManager.revoke_permission_group(session, "Discord|Client|1", "10")

    member_1.add_roles.assert_awaited_once_with(role_10, role_20, reason="test")
    member_2.add_roles.assert_awaited_once_with(role_10, role_20, reason="test")
    member_1.remove_roles.assert_awaited_once_with(role_10, reason=None)
    return guild.fetch_roles.await_count == 0


async def _test_discord_management_uses_requested_user():
    member = SimpleNamespace(timeout=AsyncMock(), kick=AsyncMock(), ban=AsyncMock(), unban=AsyncMock())
    unbanned_user = SimpleNamespace(id=222)
    guild = SimpleNamespace(
        fetch_member=AsyncMock(return_value=member),
        unban=AsyncMock(),
    )
    channel = SimpleNamespace(guild=guild)
    fetch_channel = AsyncMock(return_value=channel)
    fetch_user = AsyncMock(return_value=unbanned_user)
    session = SimpleNamespace(
        target_from=target_channel_prefix,
        target_id=f"{target_channel_prefix}|123",
        sender_from=sender_prefix,
        sender_id=f"{sender_prefix}|111",
    )
    requested_user = f"{sender_prefix}|222"

    with (
        patch.object(discord_context.discord_bot, "fetch_channel", new=fetch_channel),
        patch.object(discord_context.discord_bot, "fetch_user", new=fetch_user),
    ):
        await DiscordContextManager.restrict_member(session, requested_user, duration=60, reason="r")
        await DiscordContextManager.unrestrict_member(session, requested_user)
        await DiscordContextManager.kick_member(session, requested_user, reason="k")
        await DiscordContextManager.ban_member(session, requested_user, reason="b")
        await DiscordContextManager.unban_member(session, requested_user)

    member_ids = [item.args for item in guild.fetch_member.await_args_list]
    return (
        member_ids == [(222,), (222,), (222,), (222,)]
        and member.timeout.await_count == 2
        and member.kick.await_count == 1
        and member.ban.await_count == 1
        and member.unban.await_count == 0
        and fetch_user.await_args.args == (222,)
        and guild.unban.await_args.args == (unbanned_user,)
    )


async def _test_discord_dm_permission_does_not_require_guild():
    session = SimpleNamespace(
        session_id="discord-dm-permission",
        target_from=target_dm_channel_prefix,
        target_id=f"{target_dm_channel_prefix}|123",
        sender_from=sender_prefix,
        sender_id=f"{sender_prefix}|222",
    )
    fetch_channel = AsyncMock()
    with patch.object(discord_context.discord_bot, "fetch_channel", new=fetch_channel):
        try:
            result = await DiscordContextManager.check_native_permission(session)
        except Exception:
            return False
    return result is True and fetch_channel.await_count == 0


async def _test_discord_send_failure_returns_empty():
    session = SessionInfo(
        target_id=f"{target_channel_prefix}|123",
        target_from=target_channel_prefix,
        sender_id=f"{sender_prefix}|222",
        sender_from=sender_prefix,
        client_name="Discord",
        session_id="discord-send-failure",
    )
    channel = SimpleNamespace()
    with (
        patch.object(discord_context.discord_bot, "fetch_channel", new=AsyncMock(return_value=channel)),
        patch.object(
            discord_context,
            "execute_discord_payloads",
            new=AsyncMock(side_effect=RuntimeError("send failed")),
        ),
    ):
        try:
            result = await DiscordContextManager.send_message(
                session,
                MessageChain.assign("hello"),
                quote=False,
            )
        except Exception:
            return False
    return result == []


async def _test_discord_raw_reaction_builds_usable_context():
    assigned = SimpleNamespace()
    assign = AsyncMock(return_value=assigned)
    process = AsyncMock()
    origin = SimpleNamespace(id=456)
    channel = SimpleNamespace(id=123, fetch_message=AsyncMock(return_value=origin))
    member = SimpleNamespace(id=222)
    payload = SimpleNamespace(
        user_id=222,
        channel_id=123,
        message_id=456,
        member=member,
        emoji=SimpleNamespace(name="✅"),
    )
    fake_bot = SimpleNamespace(
        user=SimpleNamespace(id=999),
        fetch_channel=AsyncMock(return_value=channel),
        fetch_user=AsyncMock(),
    )
    with (
        patch.object(discord_bot_module, "discord_bot", new=fake_bot),
        patch.object(discord_bot_module, "ensure_client_initialized", new=AsyncMock()),
        patch.object(discord_bot_module.SessionInfo, "assign", new=assign),
        patch.object(discord_bot_module.Bot, "process_message", new=process),
    ):
        await discord_bot_module.on_raw_reaction_add(payload)

    context = process.await_args.args[1]
    return (
        process.await_args.args[0] is assigned
        and context.channel is channel
        and context.user is member
        and context.message is origin
        and assign.await_args.kwargs.get("message_id") is None
        and assign.await_args.kwargs["reply_id"] == "456"
        and channel.fetch_message.await_args.args == (456,)
    )


async def _test_discord_reaction_context_preserves_operation_semantics():
    origin = SimpleNamespace(
        id=456,
        add_reaction=AsyncMock(),
        remove_reaction=AsyncMock(),
        delete=AsyncMock(),
    )
    member = SimpleNamespace(id=222)
    bot_user = SimpleNamespace(id=999)
    channel = SimpleNamespace(id=123)
    reaction_ctx = discord_context.DiscordReactionContext(
        channel=channel,
        user=member,
        message=origin,
        emoji="✅",
    )
    session = SessionInfo(
        target_id=f"{target_channel_prefix}|123",
        target_from=target_channel_prefix,
        sender_id=f"{sender_prefix}|222",
        sender_from=sender_prefix,
        client_name="Discord",
        session_id="discord-reaction-contract",
        message_id=None,
        reply_id="456",
        locale=SimpleNamespace(t=lambda key: key),
    )
    execute = AsyncMock(return_value=[])
    fake_bot = SimpleNamespace(user=bot_user, fetch_channel=AsyncMock(return_value=channel))
    with (
        patch.object(DiscordContextManager, "context", new={session.session_id: reaction_ctx}),
        patch.object(discord_context, "discord_bot", new=fake_bot),
        patch.object(discord_context, "build_discord_payloads", new=AsyncMock(return_value=[])),
        patch.object(discord_context, "build_discord_button_view", new=Mock(return_value=None)),
        patch.object(discord_context, "execute_discord_payloads", new=execute),
    ):
        await DiscordContextManager.send_message(session, MessageChain.assign("reply"), quote=True)
        await DiscordContextManager.delete_message(session, session.message_id)
        await DiscordContextManager.add_reaction(session, session.message_id, "🔥")
        await DiscordContextManager.remove_reaction(session, session.message_id, "🔥")

    return (
        execute.await_args.kwargs["reference"] is origin
        and origin.add_reaction.await_args_list == [call("🔥")]
        and origin.remove_reaction.await_args_list == [call("✅", member), call("🔥", bot_user)]
        and origin.delete.await_count == 0
    )


async def _test_discord_reaction_user_permission_fetches_member():
    fetched_member = SimpleNamespace(id=222)
    guild = SimpleNamespace(fetch_member=AsyncMock(return_value=fetched_member))
    channel = SimpleNamespace(
        id=123,
        guild=guild,
        permissions_for=Mock(return_value=SimpleNamespace(administrator=True)),
    )
    reaction_ctx = discord_context.DiscordReactionContext(
        channel=channel,
        user=SimpleNamespace(id=222),
        message=SimpleNamespace(id=456),
        emoji="✅",
    )
    session = SessionInfo(
        target_id=f"{target_channel_prefix}|123",
        target_from=target_channel_prefix,
        sender_id=f"{sender_prefix}|222",
        sender_from=sender_prefix,
        client_name="Discord",
        session_id="discord-reaction-permission",
    )
    with patch.object(DiscordContextManager, "context", new={session.session_id: reaction_ctx}):
        result = await DiscordContextManager.check_native_permission(session)
    return (
        result is True
        and guild.fetch_member.await_args.args == (222,)
        and channel.permissions_for.call_args.args == (fetched_member,)
    )


async def _test_discord_native_permission_queries_requested_member():
    member = SimpleNamespace(id=222)
    permissions = SimpleNamespace(administrator=True)
    guild = SimpleNamespace(get_member=Mock(return_value=None), fetch_member=AsyncMock(return_value=member))
    channel = SimpleNamespace(guild=guild, permissions_for=Mock(return_value=permissions))
    session = SessionInfo(
        target_id=f"{target_channel_prefix}|123",
        target_from=target_channel_prefix,
        sender_id=f"{sender_prefix}|111",
        sender_from=sender_prefix,
        client_name="Discord",
        session_id="discord-native-permission",
    )
    requested_user = f"{sender_prefix}|222"
    with patch.object(discord_context.discord_bot, "fetch_channel", new=AsyncMock(return_value=channel)):
        target_is_admin = await DiscordContextManager.check_native_permission(session, requested_user)
        permissions.administrator = False
        target_is_member = await DiscordContextManager.check_native_permission(session, requested_user)
    return (
        target_is_admin is True
        and target_is_member is False
        and guild.fetch_member.await_args.args == (222,)
        and channel.permissions_for.call_args.args == (member,)
    )


async def _test_discord_guild_member_joined():
    joined_at = datetime(2026, 8, 18, 12, 0, tzinfo=UTC)
    result, event = await _capture_event(
        discord_events,
        discord_events.guild_member_joined,
        "user-1",
        "guild-1",
        joined_at,
    )
    json.dumps(event["data"])
    return result == "task-id" and _event_matches(
        event,
        {
            "event_name": "guild_member_joined",
            "target_id": "Discord|Guild|guild-1",
            "target_from": "Discord|Guild",
            "client_name": "Discord",
            "sender_id": "Discord|Client|user-1",
            "sender_from": "Discord|Client",
            "data": {"joined_at": joined_at.isoformat()},
        },
    )


async def _test_discord_typing_end_cannot_miss_registration() -> bool:
    if not hasattr(DiscordContextManager, "typing_tasks"):
        return False

    session = SimpleNamespace(session_id="discord-typing-race")
    entered = asyncio.Event()
    exited = asyncio.Event()

    class _TypingContext:
        async def __aenter__(self):
            entered.set()
            return self

        async def __aexit__(self, *exc_info):
            exited.set()
            return False

    ctx = SimpleNamespace(channel=SimpleNamespace(typing=lambda: _TypingContext()))
    DiscordContextManager.context[session.session_id] = ctx
    try:
        await DiscordContextManager.start_typing(session)
        await asyncio.wait_for(entered.wait(), timeout=1)
        await DiscordContextManager.end_typing(session)
        await asyncio.wait_for(exited.wait(), timeout=1)
        return (
            session.session_id not in DiscordContextManager.typing_flags
            and session.session_id not in DiscordContextManager.typing_tasks
        )
    finally:
        DiscordContextManager.context.pop(session.session_id, None)
        DiscordContextManager.typing_flags.pop(session.session_id, None)
        task = DiscordContextManager.typing_tasks.pop(session.session_id, None)
        if task:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def _test_discord_imports_skip_orm_modules() -> bool:
    script = (
        "from unittest.mock import patch\n"
        "from akaribot.adapters.discord.config import DiscordConfig\n"
        "with patch.object(DiscordConfig, 'enable', False, create=True):\n"
        "    import akaribot.adapters.discord.bot\n"
    )
    return _run_isolated_import_guard(script, _FORBIDDEN_CHAT_ADAPTER_MODULES)


async def _test_discord_close_releases_typing_tasks():
    managers = (DiscordContextManager, discord_slash_context.DiscordSlashContextManager)
    entries = []
    for index, manager in enumerate(managers):
        session_id = f"discord-shutdown-typing-{index}"
        flag = asyncio.Event()
        task = asyncio.create_task(flag.wait())
        manager.typing_flags[session_id] = flag
        manager.typing_tasks[session_id] = task
        entries.append((manager, session_id, flag, task))

    cleanup = AsyncMock()
    sdk_close = AsyncMock()
    try:
        with (
            patch.object(discord_client, "client_cleanup", new=cleanup),
            patch.object(discord.Bot, "close", new=sdk_close),
        ):
            await discord_client.discord_bot.close()

        return (
            cleanup.await_count == 1
            and sdk_close.await_count == 1
            and all(flag.is_set() and task.done() for _, _, flag, task in entries)
            and all(not manager.typing_flags and not manager.typing_tasks for manager, _, _, _ in entries)
        )
    finally:
        for manager, session_id, flag, task in entries:
            flag.set()
            if not task.done():
                task.cancel()
            await asyncio.gather(task, return_exceptions=True)
            manager.typing_flags.pop(session_id, None)
            manager.typing_tasks.pop(session_id, None)


@func_case
async def test_discord_platform(tester: Tester):
    """Discord 适配器状态映射、初始化、管理、事件、资源清理与导入隔离测试。"""
    await tester.test(
        _test_discord_permission_state_maps_effective_channel_permissions,
        "Discord 使用频道最终权限映射机器人状态",
    )
    await tester.test(_test_concurrent_discord_events_share_initialization, "并发事件共享初始化任务")
    await tester.test(_test_failed_discord_initialization_can_retry, "初始化失败后允许重试")
    await tester.test(_test_slash_session_waits_for_initialization, "斜杠命令会话等待初始化完成")
    await tester.test(_test_discord_permission_groups, "Discord 权限组授予与移除测试")
    await tester.test(_test_discord_management_uses_requested_user, "Discord 成员管理使用目标用户")
    await tester.test(
        _test_discord_dm_permission_does_not_require_guild,
        "Discord 私聊权限检查直接通过且无需调用频道 API",
    )
    await tester.test(_test_discord_send_failure_returns_empty, "Discord 发送异常返回空消息 ID")
    await tester.test(_test_discord_raw_reaction_builds_usable_context, "Discord 原始表情回应构建可用上下文")
    await tester.test(
        _test_discord_reaction_context_preserves_operation_semantics,
        "Discord 表情回应区分删除用户回应与移除机器人回应",
    )
    await tester.test(
        _test_discord_reaction_user_permission_fetches_member,
        "Discord 表情回应权限检查补充获取成员",
    )
    await tester.test(
        _test_discord_native_permission_queries_requested_member,
        "Discord 原生权限查询指定成员",
    )
    await tester.test(_test_discord_guild_member_joined, "Discord 服务器成员加入事件转换测试")
    await tester.test(_test_discord_typing_end_cannot_miss_registration, "Discord 输入状态启动与停止并发竞争")
    await tester.test(_test_discord_imports_skip_orm_modules, "Discord 适配器导入隔离 ORM 与重型模块")
    await tester.test(_test_discord_close_releases_typing_tasks, "Discord 关闭时释放常规与斜杠命令输入状态")
    return tester
