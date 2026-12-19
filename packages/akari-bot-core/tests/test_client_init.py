"""客户端初始化与清理机制单元测试。"""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import akaribot.core.client.init as client_init_module
from akaribot.core.builtins.session.features import Features
from akaribot.testing import Tester, func_case


async def _test_database_failure_cleanup_allows_retry():
    old_queue_task = client_init_module._queue_task
    old_initialization_task = client_init_module._initialization_task
    client_init_module._queue_task = None
    client_init_module._initialization_task = None
    init_db = AsyncMock(side_effect=[False, True])
    close_db = AsyncMock()
    configure_peer = Mock()

    try:
        with (
            patch.object(client_init_module, "init_db", new=init_db),
            patch.object(client_init_module, "close_db", new=close_db),
            patch.object(client_init_module.JobQueueClient, "configure_peer", new=configure_peer),
            patch.object(client_init_module, "connect_locale_snapshot"),
            patch.object(client_init_module.Bot, "ContextSlots", [SimpleNamespace(features=Features())]),
            patch.object(client_init_module.Bot, "fetched_session_ctx_slot", 0),
        ):
            try:
                await client_init_module.client_init(queue=False, rename_logger=False, needs_db=True)
            except RuntimeError:
                pass
            else:
                return False

            await client_init_module.client_init(queue=False, rename_logger=False, needs_db=True)
            return init_db.await_count == 2 and close_db.await_count == 1 and configure_peer.call_count == 1
    finally:
        client_init_module._queue_task = old_queue_task
        client_init_module._initialization_task = old_initialization_task


async def _test_client_background_tasks_are_idempotent():
    queue_started = asyncio.Event()
    queue_release = asyncio.Event()

    async def queue_poller():
        queue_started.set()
        await queue_release.wait()

    old_queue_task = client_init_module._queue_task
    old_initialization_task = client_init_module._initialization_task
    client_init_module._queue_task = None
    client_init_module._initialization_task = None
    init_db = AsyncMock(return_value=True)
    try:
        with (
            patch.object(client_init_module, "init_db", new=init_db),
            patch.object(client_init_module, "check_queue", new=queue_poller),
            patch.object(client_init_module.JobQueueClient, "configure_peer"),
            patch.object(client_init_module.JobQueueClient, "wait_ready", new=AsyncMock()),
            patch.object(client_init_module.Bot, "ContextSlots", [SimpleNamespace(features=Features())]),
            patch.object(client_init_module.Bot, "fetched_session_ctx_slot", 0),
        ):
            await client_init_module.client_init(rename_logger=False, needs_db=True)
            await asyncio.wait_for(queue_started.wait(), timeout=1)
            first_queue_task = client_init_module._queue_task

            await client_init_module.client_init(rename_logger=False, needs_db=True)
            return (
                first_queue_task is client_init_module._queue_task
                and init_db.await_count == 1
                and {"load_module_db": False, "generate_schemas": False}.items() <= init_db.await_args.kwargs.items()
            )
    finally:
        queue_release.set()
        tasks = [client_init_module._queue_task]
        for task in tasks:
            if task is not None and not task.done():
                task.cancel()
        await asyncio.gather(*(task for task in tasks if task is not None), return_exceptions=True)
        client_init_module._queue_task = old_queue_task
        client_init_module._initialization_task = old_initialization_task


async def _test_failed_ready_barrier_unregisters_peer_before_closing_database():
    async def queue_poller():
        await asyncio.Event().wait()

    old_queue_task = client_init_module._queue_task
    old_initialization_task = client_init_module._initialization_task
    client_init_module._queue_task = None
    client_init_module._initialization_task = None
    begin_shutdown = AsyncMock()
    cancel_process_tasks = AsyncMock()
    stop_job_queue = AsyncMock()
    close_db = AsyncMock()
    try:
        with (
            patch.object(client_init_module, "init_db", new=AsyncMock(return_value=True)),
            patch.object(client_init_module, "close_db", new=close_db),
            patch.object(client_init_module, "check_queue", new=queue_poller),
            patch.object(client_init_module.JobQueueClient, "configure_peer"),
            patch.object(
                client_init_module.JobQueueClient,
                "wait_ready",
                new=AsyncMock(side_effect=RuntimeError("ready failed")),
            ),
            patch.object(client_init_module.JobQueueClient, "begin_shutdown", new=begin_shutdown),
            patch.object(client_init_module.JobQueueClient, "cancel_process_tasks", new=cancel_process_tasks),
            patch.object(client_init_module.JobQueueClient, "stop_job_queue", new=stop_job_queue),
            patch.object(client_init_module.Bot, "ContextSlots", [SimpleNamespace(features=Features())]),
            patch.object(client_init_module.Bot, "fetched_session_ctx_slot", 0),
        ):
            try:
                await client_init_module.client_init(rename_logger=False, needs_db=True)
            except RuntimeError as exc:
                return (
                    str(exc) == "ready failed"
                    and begin_shutdown.await_count == 1
                    and cancel_process_tasks.await_count == 1
                    and stop_job_queue.await_count == 1
                    and close_db.await_count == 1
                )
        return False
    finally:
        task = client_init_module._queue_task
        if task is not None and not task.done():
            task.cancel()
        if task is not None:
            await asyncio.gather(task, return_exceptions=True)
        client_init_module._queue_task = old_queue_task
        client_init_module._initialization_task = old_initialization_task


@func_case
async def test_client_init(tester: Tester):
    """客户端初始化失败清理与幂等性测试。"""
    await tester.test(_test_database_failure_cleanup_allows_retry, "数据库初始化失败清理后允许重试")
    await tester.test(_test_client_background_tasks_are_idempotent, "客户端后台任务具备幂等性")
    await tester.test(
        _test_failed_ready_barrier_unregisters_peer_before_closing_database,
        "就绪等待失败时先注销节点再关闭数据库",
    )
    return tester
