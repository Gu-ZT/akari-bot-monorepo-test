"""并行命令（跳过执行锁）的解析与执行测试。"""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from akaribot.core.builtins.parser.args import parse_template
from akaribot.core.builtins.parser.message import _execute_module
from akaribot.core.builtins.session.lock import ExecutionLockList
from akaribot.core.i18n import Locale
from akaribot.core.types import Module
from akaribot.core.types.module.component_meta import CommandMeta
from akaribot.testing import Tester, func_case

_MODULE_NAME = "__parallel_probe"


def _make_session(sender_id: str = "TEST|parallel-user"):
    session_info = SimpleNamespace(
        target_from="TEST",
        client_name="TEST",
        target_id="TEST|parallel-target",
        sender_id=sender_id,
        sender_union_id=None,
        target_union_id=None,
        tmp={},
        prefixes=["~"],
        messages=None,
        bot_name="Bot",
        muted=False,
        locale=Locale("zh_cn"),
        enabled_modules=[],
        require_enable_modules=False,
        typing_prompt_enabled=False,
        invalid_module_prompt_enabled=True,
        read_all_messages=True,
        refresh_info=AsyncMock(),
    )
    return SimpleNamespace(
        session_info=session_info,
        trigger_msg=f"{_MODULE_NAME} fetch",
        parsed_msg={},
        sent=[],
        send_message=AsyncMock(),
        start_typing=AsyncMock(),
        end_typing=AsyncMock(),
        check_super_user=lambda: False,
        wait_confirm=AsyncMock(return_value=True),
    )


def _clear_locks():
    ExecutionLockList._list.clear()
    ExecutionLockList._acquired_at.clear()
    ExecutionLockList._reservations.clear()


async def _run_module_command(msg, *, parallel: bool, observed: list):
    async def handler(session):
        observed.append((ExecutionLockList.count(), ExecutionLockList.state(session).lock_token))

    module = Module.assign(
        module_name=_MODULE_NAME,
        alias=None,
        recommend_modules=None,
        developers=None,
        base=True,
    )
    module._db_load = True
    module.command_list.add(
        CommandMeta(function=handler, command_template=parse_template(["fetch"]), parallel=parallel)
    )
    # 停用全部 parser Hook，隔离授权与频率限制等策略，仅观察执行锁行为。
    with patch("akaribot.core.builtins.parser.message.has_hook_subscribers", return_value=False):
        await _execute_module(msg, {_MODULE_NAME: module}, _MODULE_NAME, "[parallel test]", allow_recovery=False)


async def _test_parallel_command_releases_lease_before_execution():
    _clear_locks()
    msg = _make_session()
    observed = []
    try:
        if not await ExecutionLockList.acquire(msg):
            return False
        await _run_module_command(msg, parallel=True, observed=observed)
        # 执行期间已释放租约，结束后无残留。
        return observed == [(0, None)] and ExecutionLockList.count() == 0
    finally:
        ExecutionLockList.remove(msg)
        _clear_locks()


async def _test_normal_command_keeps_lease_during_execution():
    _clear_locks()
    msg = _make_session()
    observed = []
    try:
        if not await ExecutionLockList.acquire(msg):
            return False
        await _run_module_command(msg, parallel=False, observed=observed)
        return len(observed) == 1 and observed[0][0] == 1 and observed[0][1] is not None
    finally:
        ExecutionLockList.remove(msg)
        _clear_locks()


async def _test_parallel_command_runs_while_other_lease_held():
    _clear_locks()
    owner = _make_session()
    msg = _make_session()
    observed = []
    try:
        if not await ExecutionLockList.acquire(owner):
            return False
        await _run_module_command(msg, parallel=True, observed=observed)
        # 其他会话持有同一身份域的租约时，并行命令正常执行，同时保留对方的租约。
        return observed == [(1, None)] and ExecutionLockList.state(owner).lock_token is not None
    finally:
        ExecutionLockList.remove(owner)
        ExecutionLockList.remove(msg)
        _clear_locks()


@func_case
async def test_parser_parallel(tester: Tester):
    """akaribot.core.builtins.parser 并行命令执行锁测试"""
    await tester.test(_test_parallel_command_releases_lease_before_execution, "并行命令执行前让出执行锁")
    await tester.test(_test_normal_command_keeps_lease_during_execution, "常规命令执行期间持有执行锁")
    await tester.test(_test_parallel_command_runs_while_other_lease_held, "并行命令不受其他会话租约阻塞")
    return tester
