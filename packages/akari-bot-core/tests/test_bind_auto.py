"""akaribot.modules.core.common_tools.bind 的 bind auto 握手并发正确性与口令防重放单元测试（需要数据库）。"""

import asyncio
import re
from types import SimpleNamespace
from unittest.mock import AsyncMock

from akaribot.core.builtins.message.chain import MessageChain
from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.constants.exceptions import SessionFinished
from akaribot.core.database.models import TargetUnionInfo, TargetUnionBind
from akaribot.core.module_runtime import ModuleRuntimeManager
from akaribot.testing import func_case, Tester
from akaribot.testing.mock.session import MockMessageSession
from akaribot.modules.core.common_tools.bind import (
    _close_handshake,
    _complete_channel_handshake,
    _pending_confirms,
    _pending_probes,
    _respond_probe,
    _start_handshake,
    cleanup_bind_handshake_state,
)

PROBE_PATTERN = re.compile(r"bind channel (probe|confirm) (\S+)")


async def _session(target_id: str, text: str = "", sender: str = "admin") -> MockMessageSession:
    msg = MockMessageSession(text, is_ci=True)
    await msg.async_init(text)
    client = target_id.split("|")[0]
    msg.session_info = await SessionInfo.assign(
        target_id=target_id,
        client_name=client,
        target_from="|".join(target_id.split("|")[:2]),
        sender_id=f"{client}|{sender}",
        sender_from=client,
        messages=MessageChain.assign(text),
    )
    msg.session_info.superuser = True

    async def _yes(message_chain=None, **kwargs):
        # 实际确认流程需要等待回复并释放控制权，此处同样让出一次调度以便并发用例交错执行。
        await asyncio.sleep(0)
        return True

    msg.wait_confirm = _yes
    msg.check_permission = _yes
    return msg


async def _run(target_id: str, handler, *args, sender: str = "admin") -> list[str]:
    msg = await _session(target_id, sender=sender)
    try:
        await handler(msg, *args)
    except SessionFinished:
        pass
    return msg.action


def _tokens(lines: list[str], kind: str) -> list[str]:
    found = []
    for line in lines:
        match = PROBE_PATTERN.search(str(line))
        if match and match.group(1) == kind:
            found.append(match.group(2))
    return found


async def _handshake(prefix: str) -> tuple[str, str]:
    a, b = f"{prefix}A|Group|1", f"{prefix}B|Group|1"

    token_a = _tokens(await _run(a, _start_handshake), "probe")[0]
    token_b = _tokens(await _run(b, _start_handshake), "probe")[0]

    # 2 轮 `probe` 交叉送达。避让机制应使其中 1 轮退出，仅剩 1 轮进入 `confirm`。
    confirms = [(b, t) for t in _tokens(await _run(b, _respond_probe, token_a, sender="peer_bot"), "confirm")]
    confirms += [(a, t) for t in _tokens(await _run(a, _respond_probe, token_b, sender="peer_bot"), "confirm")]

    for responder, confirm_token in confirms:
        # `confirm` 由发起方接收，由响应方发送。
        initiator = a if responder == b else b
        await _run(initiator, _close_handshake, confirm_token, sender="peer_bot")
    return a, b


async def _orphan_unions() -> int:
    bound = set(await TargetUnionBind.all().values_list("union_id", flat=True))
    return sum(
        1 for union_id in await TargetUnionInfo.all().values_list("union_id", flat=True) if union_id not in bound
    )


async def _test_only_one_round_survives():
    try:
        a, b = "ONEROUND1|Group|1", "ONEROUND2|Group|1"
        token_a = _tokens(await _run(a, _start_handshake), "probe")[0]
        token_b = _tokens(await _run(b, _start_handshake), "probe")[0]

        # 若不避让，双方均会响应对方并产生 2 个 `confirm`，导致同一对场景被合并 2 次。
        confirms = _tokens(await _run(b, _respond_probe, token_a, sender="peer_bot"), "confirm")
        confirms += _tokens(await _run(a, _respond_probe, token_b, sender="peer_bot"), "confirm")
        return len(confirms) == 1

    except Exception:
        return False


async def _test_concurrent_completion_merges_once():
    try:
        a, b = "RACE1|Group|1", "RACE2|Group|1"
        await TargetUnionInfo.resolve_union(a)
        await TargetUnionInfo.resolve_union(b)
        before = await _orphan_unions()

        # 绕过避让机制直接构造 2 轮交互，模拟避让未生效的最坏情况（例如某一平台的 `probe` 投递延迟）。
        rounds = []
        for initiator_id, responder_id in ((a, b), (b, a)):
            rounds.append(
                {
                    "initiator": await _session(initiator_id),
                    "responder": await _session(responder_id),
                    "initiator_bot_id": f"{responder_id.split('|')[0]}|peer_bot",
                    "responder_bot_id": f"{initiator_id.split('|')[0]}|peer_bot",
                }
            )
        await asyncio.gather(*(_complete_channel_handshake(entry) for entry in rounds))

        target_a = await TargetUnionInfo.resolve_union(a)
        target_b = await TargetUnionInfo.resolve_union(b)
        if target_a.union_id != target_b.union_id:
            return False
        # 若双方各自创建分组，后创建的分组不会包含任何指向它的场景记录。
        if await _orphan_unions() != before:
            return False
        # 互认记录必须写入实际生效的场景组，写入未引用的分组等同于未写入。
        return sorted(target_a.list_peer_bots(a) + target_a.list_peer_bots(b)) == ["RACE1|peer_bot", "RACE2|peer_bot"]

    except Exception:
        return False


async def _test_unbind_forgets_peer_bots():
    try:
        a, b = await _handshake("FORGET")
        target = await TargetUnionInfo.resolve_union(a)
        if not target.list_peer_bots(a):
            return False

        await target.unbind_id(b)

        # 解析器依据此名单屏蔽对端机器人。保留的场景若仍记录对方，
        # 重新配对使用的 `probe` / `confirm` 会被直接丢弃，握手流程无法完成，双方因此无法重新建立关联。
        stayed = await TargetUnionInfo.resolve_union(a)
        left = await TargetUnionInfo.resolve_union(b)
        return not stayed.list_peer_bots(a) and not left.list_peer_bots(b)

    except Exception:
        return False


async def _test_rebind_after_unbind():
    try:
        a, b = await _handshake("REBIND")
        target = await TargetUnionInfo.resolve_union(a)
        await target.unbind_id(b)

        await _handshake("REBIND")

        rebound_a = await TargetUnionInfo.resolve_union(a)
        rebound_b = await TargetUnionInfo.resolve_union(b)
        if rebound_a.union_id != rebound_b.union_id:
            return False
        return sorted(rebound_a.list_peer_bots(a) + rebound_a.list_peer_bots(b)) == [
            "REBINDA|peer_bot",
            "REBINDB|peer_bot",
        ]

    except Exception:
        return False


async def _test_peer_bots_scoped_per_target():
    try:
        a, b = await _handshake("SCOPE")
        target = await TargetUnionInfo.resolve_union(a)

        # 账号按照观察方所在平台的命名空间记录，若混合在扁平列表中便无法区分所属平台。
        return target.list_peer_bots(a) == ["SCOPEA|peer_bot"] and target.list_peer_bots(b) == ["SCOPEB|peer_bot"]

    except Exception:
        return False


async def _test_second_handshake_is_noop():
    try:
        a, b = await _handshake("REPEAT")
        before = await TargetUnionInfo.resolve_union(a)

        await _handshake("REPEAT")

        after = await TargetUnionInfo.resolve_union(a)
        if after.union_id != before.union_id:
            return False
        return (await TargetUnionInfo.resolve_union(b)).union_id == after.union_id

    except Exception:
        return False


async def _test_probe_token_single_use():
    try:
        a, b = "REPLAY1|Group|1", "REPLAY2|Group|1"
        token_a = _tokens(await _run(a, _start_handshake), "probe")[0]

        # 对端机器人正常认领，返回一枚 `confirm` 确认口令。
        claimed = _tokens(await _run(b, _respond_probe, token_a, sender="peer_bot"), "confirm")
        # 常规发送者复制场景中的同一条命令并发送。口令若再次生效，系统会误将该发送者记录为对端机器人。
        replayed = _tokens(await _run(b, _respond_probe, token_a, sender="human"), "confirm")
        return len(claimed) == 1 and not replayed

    except Exception:
        return False


async def _test_confirm_rejects_other_session():
    try:
        a, b, outsider = "XSESS1|Group|1", "XSESS2|Group|1", "XSESS1|Group|2"
        token_a = _tokens(await _run(a, _start_handshake), "probe")[0]
        confirm_token = _tokens(await _run(b, _respond_probe, token_a, sender="peer_bot"), "confirm")[0]

        # 口令被转发至另一场景。响应方发送的口令仅会出现在双方共存的场景中，出现在其他位置均不生效。
        await _run(outsider, _close_handshake, confirm_token, sender="human")
        if (await TargetUnionInfo.resolve_union(a)).union_id == (await TargetUnionInfo.resolve_union(b)).union_id:
            return False

        # 同一枚口令由发起场景接收时仍应正常完成握手。
        await _run(a, _close_handshake, confirm_token, sender="peer_bot")
        return (await TargetUnionInfo.resolve_union(a)).union_id == (await TargetUnionInfo.resolve_union(b)).union_id

    except Exception:
        return False


async def _test_replayed_token_not_recorded_as_bot():
    try:
        a, b = "IMPOST1|Group|1", "IMPOST2|Group|1"
        token_a = _tokens(await _run(a, _start_handshake), "probe")[0]
        confirm_token = _tokens(await _run(b, _respond_probe, token_a, sender="peer_bot"), "confirm")[0]
        await _run(a, _close_handshake, confirm_token, sender="peer_bot")

        # 2 条口令命令均以明文形式出现在场景中，常规发送者直接原样复制并发送。
        await _run(b, _respond_probe, token_a, sender="human")
        await _run(a, _close_handshake, confirm_token, sender="human")

        # 互认名单属于解析器的屏蔽依据，常规发送者一旦混入，其后续发言会被全部忽略。
        target = await TargetUnionInfo.resolve_union(a)
        recorded = target.list_peer_bots(a) + target.list_peer_bots(b)
        return sorted(recorded) == ["IMPOST1|peer_bot", "IMPOST2|peer_bot"]

    except Exception:
        return False


async def _test_probe_send_failure_cleans_state_and_releases():
    msg = await _session("FAILPROBE|Group|1")
    before = set(_pending_probes)
    held = 0
    released = 0

    async def hold():
        nonlocal held
        held += 1

    async def release():
        nonlocal released
        released += 1

    async def fail_send(*_args, **_kwargs):
        raise RuntimeError("send failed")

    msg.hold = hold
    msg.release = release
    msg.send_message = fail_send
    try:
        await _start_handshake(msg)
    except RuntimeError:
        return set(_pending_probes) == before and held == 1 and released == 1
    return False


async def _test_confirm_send_failure_cleans_state_and_releases():
    token = "confirm-send-failure"
    initiator = await _session("FAILCONFIRM1|Group|1")
    responder = await _session("FAILCONFIRM2|Group|1", sender="peer_bot")
    entry = {"initiator": initiator}
    _pending_probes[token] = entry
    before_confirms = set(_pending_confirms)
    held = 0
    released = 0

    async def hold():
        nonlocal held
        held += 1

    async def release():
        nonlocal released
        released += 1

    async def fail_send(*_args, **_kwargs):
        raise RuntimeError("send failed")

    responder.hold = hold
    responder.release = release
    responder.send_message = fail_send
    try:
        await _respond_probe(responder, token)
    except RuntimeError:
        return (
            set(_pending_confirms) == before_confirms and entry.get("claimed") is False and held == 1 and released == 1
        )
    finally:
        _pending_probes.pop(token, None)
    return False


async def _test_completion_releases_both_contexts_when_one_release_fails():
    initiator_release = AsyncMock(side_effect=ValueError("first release failed"))
    responder_release = AsyncMock()
    initiator = SimpleNamespace(
        session_info=SimpleNamespace(refresh_info=AsyncMock(side_effect=RuntimeError("handshake failed"))),
        release=initiator_release,
    )
    responder = SimpleNamespace(session_info=SimpleNamespace(refresh_info=AsyncMock()), release=responder_release)

    try:
        await _complete_channel_handshake({"initiator": initiator, "responder": responder})
    except RuntimeError:
        return initiator_release.await_count == 1 and responder_release.await_count == 1
    return False


async def _test_handshake_cleanup_cancels_expiry_and_releases():
    await cleanup_bind_handshake_state()
    msg = await _session("CANCELTASK|Group|1")
    msg.hold = AsyncMock()
    msg.release = AsyncMock()

    await _start_handshake(msg)
    runtime = ModuleRuntimeManager.get_or_create("bind")
    active = any(not task.done() for task in runtime.tasks) and bool(_pending_probes)
    await runtime.stop("test")
    runtime.activate()
    await asyncio.sleep(0)
    return (
        active and not _pending_probes and not _pending_confirms and not runtime.tasks and msg.release.await_count == 1
    )


@func_case
async def test_bind_auto(tester: Tester):
    """akaribot.modules.core.common_tools.bind 的 bind auto 握手测试"""
    await tester.test(_test_only_one_round_survives, "握手避让测试")
    await tester.test(_test_concurrent_completion_merges_once, "并发完成握手仅合并 1 次测试")
    await tester.test(_test_peer_bots_scoped_per_target, "互认记录按场景分开测试")
    await tester.test(_test_unbind_forgets_peer_bots, "解绑摘除互认记录测试")
    await tester.test(_test_rebind_after_unbind, "解绑后重新绑定测试")
    await tester.test(_test_second_handshake_is_noop, "重复握手无副作用测试")
    await tester.test(_test_probe_token_single_use, "probe 口令一次性测试")
    await tester.test(_test_confirm_rejects_other_session, "confirm 口令跨场景拒绝测试")
    await tester.test(_test_replayed_token_not_recorded_as_bot, "口令重放不误记机器人测试")
    await tester.test(_test_probe_send_failure_cleans_state_and_releases, "probe 发送失败清理测试")
    await tester.test(_test_confirm_send_failure_cleans_state_and_releases, "confirm 发送失败清理测试")
    await tester.test(_test_completion_releases_both_contexts_when_one_release_fails, "双方上下文完整释放测试")
    await tester.test(_test_handshake_cleanup_cancels_expiry_and_releases, "握手后台清理测试")

    return tester
