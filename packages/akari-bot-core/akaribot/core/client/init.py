import asyncio
import random
import time

from akaribot.core.builtins.bot import Bot
from akaribot.core.builtins.converter import converter
from akaribot.core.builtins.session.features import Features
from akaribot.core.builtins.session.union_snapshot import clear_union_snapshot_cache
from akaribot.core.constants import Info
from akaribot.core.database.state import is_db_initialized
from akaribot.core.i18n import connect_locale_snapshot
from akaribot.core.logger import Logger
from akaribot.core.queue.backend import create_jobqueue_backend
from akaribot.core.queue.client import JobQueueClient
from akaribot.core.queue.rpc import set_default_peer


_queue_task: asyncio.Task[None] | None = None
_initialization_task: asyncio.Task[None] | None = None
_db_initialized_by_client: bool = False
QUEUE_RESTART_DELAY = 0.1
QUEUE_RESTART_MAX_DELAY = 5.0
QUEUE_RESTART_BACKOFF_FACTOR = 2.0
QUEUE_RESTART_JITTER = 0.2
QUEUE_HEALTHY_RESET_SECONDS = 5.0


async def init_db(
    load_module_db: bool = True,
    db_models: list[str] | None = None,
    generate_schemas: bool = False,
) -> bool:
    """按需导入并初始化客户端数据库连接。"""
    from akaribot.core.database import init_db as _init_db

    return await _init_db(
        load_module_db=load_module_db,
        db_models=db_models,
        generate_schemas=generate_schemas,
    )


async def close_db() -> None:
    """按需导入并关闭客户端数据库连接。"""
    from akaribot.core.database import close_db as _close_db

    await _close_db()


def _should_init_db(load_module_db: bool, needs_db: bool | None) -> bool:
    if needs_db is not None:
        return bool(needs_db)
    if load_module_db:
        return True
    from akaribot.core.config.jobqueue import JobQueueConfig

    backend = str(JobQueueConfig.jobqueue_backend or "").strip().lower()
    return backend == "database"


async def check_queue() -> None:
    """监控客户端队列轮询。瞬时异常后按有界指数退避与抖动重新启动。"""
    delay = QUEUE_RESTART_DELAY
    while True:
        started = time.monotonic()
        try:
            await JobQueueClient.check_job_queue()
        except asyncio.CancelledError:
            raise
        except Exception:
            Logger.exception(f"Client queue poller for {Info.client_name} stopped unexpectedly, restarting.")
        else:
            Logger.error(f"Client queue poller for {Info.client_name} returned unexpectedly, restarting.")
        if time.monotonic() - started >= QUEUE_HEALTHY_RESET_SECONDS:
            delay = QUEUE_RESTART_DELAY
        wait_seconds = max(0.0, delay * (1.0 + random.uniform(-QUEUE_RESTART_JITTER, QUEUE_RESTART_JITTER)))
        await asyncio.sleep(wait_seconds)
        delay = min(delay * QUEUE_RESTART_BACKOFF_FACTOR, QUEUE_RESTART_MAX_DELAY)


def _restart_finished_task(task: asyncio.Task[None] | None, name: str) -> bool:
    if task is None:
        return True
    if not task.done():
        return False
    if not task.cancelled() and (error := task.exception()) is not None:
        Logger.error(f"{name} stopped unexpectedly: {error!r}")
    return True


async def _client_init_once(
    target_prefix_list: list | None = None,
    sender_prefix_list: list | None = None,
    queue=True,
    load_module_db=False,
    rename_logger: bool = True,
    needs_db: bool | None = None,
) -> None:
    global _queue_task, _db_initialized_by_client

    set_default_peer(JobQueueClient)

    started_tasks: list[tuple[str, asyncio.Task[None]]] = []
    database_attempted = False
    use_db = _should_init_db(bool(load_module_db), needs_db)
    try:
        if rename_logger:
            Logger.rename(Info.client_name)
        if use_db:
            database_attempted = True
            if not await init_db(load_module_db=load_module_db, generate_schemas=False):
                raise RuntimeError(f"Failed to initialize database for {Info.client_name}.")
            _db_initialized_by_client = True
        features = Bot.ContextSlots[Bot.fetched_session_ctx_slot].features
        feature_data = converter.unstructure(features, Features)
        JobQueueClient.configure_backend(create_jobqueue_backend())
        JobQueueClient.configure_peer(
            role="client",
            service=Info.client_name,
            capabilities=["rpc", "signals", *(name for name, supported in feature_data.items() if supported)],
            metadata={
                "target_prefix_list": target_prefix_list or [],
                "sender_prefix_list": sender_prefix_list or [],
                "ctx_slot_index": Bot.fetched_session_ctx_slot,
                "features": feature_data,
                # 多实例下 `client_name` 包含实例后缀，平台展示名称仅能由客户端在此声明。
                # Server 端构造主动会话时进程无平台身份，必须从目标节点元数据中获取。
                "platform_name": Info.platform_name,
            },
        )
        if queue and _restart_finished_task(_queue_task, "Client queue poller"):
            _queue_task = asyncio.create_task(check_queue(), name=f"{Info.client_name}-queue-poller")
            started_tasks.append(("queue", _queue_task))
        if queue:
            await JobQueueClient.wait_ready()
        connect_locale_snapshot("akari-bot")
        Logger.info(f"Hello, {Info.client_name}!")
    except BaseException:
        # 初始化需要保持原子性，任一步骤失败时撤销本轮已启动的任务并关闭连接，确保下次重试从干净状态开始。
        for _, task in started_tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*(task for _, task in started_tasks), return_exceptions=True)
        for name, task in started_tasks:
            if name == "queue" and _queue_task is task:
                _queue_task = None
        if started_tasks or JobQueueClient._registered:
            try:
                await JobQueueClient.begin_shutdown()
                await JobQueueClient.cancel_process_tasks()
                await JobQueueClient.stop_job_queue()
            except Exception:
                Logger.exception(f"Failed to roll back JobQueue peer for {Info.client_name}.")
        if database_attempted:
            _db_initialized_by_client = False
            await close_db()
        raise


async def client_init(
    target_prefix_list: list | None = None,
    sender_prefix_list: list | None = None,
    queue=True,
    load_module_db=False,
    rename_logger: bool = True,
    needs_db: bool | None = None,
) -> None:
    """初始化平台客户端。

    :param needs_db: 是否初始化数据库连接。为 ``None`` 时仅在加载模块数据表或队列后端为 ``database`` 时启用。
    """
    global _initialization_task

    task = _initialization_task
    if task is not None and task.done() and (task.cancelled() or task.exception() is not None):
        task = None
    if task is None:
        task = asyncio.create_task(
            _client_init_once(
                target_prefix_list,
                sender_prefix_list,
                queue=queue,
                load_module_db=load_module_db,
                rename_logger=rename_logger,
                needs_db=needs_db,
            ),
            name=f"{Info.client_name}-client-init",
        )
        _initialization_task = task
    await asyncio.shield(task)


async def client_cleanup() -> None:
    """取消客户端初始化和队列任务，并按需关闭数据库连接。"""
    global _queue_task, _initialization_task, _db_initialized_by_client
    initialization_task = _initialization_task
    if initialization_task is not None and not initialization_task.done():
        initialization_task.cancel()
        await asyncio.gather(initialization_task, return_exceptions=True)

    queue_task = _queue_task
    if queue_task is not None and not queue_task.done():
        async with JobQueueClient.shutdown_window():
            queue_task.cancel()
            await asyncio.gather(queue_task, return_exceptions=True)
            await JobQueueClient.stop_job_queue()
    else:
        await JobQueueClient.cancel_process_tasks()
        await JobQueueClient.stop_job_queue()
    _initialization_task = None
    _queue_task = None
    clear_union_snapshot_cache()
    await Bot.cancel_pending_messages()
    if _db_initialized_by_client or is_db_initialized():
        _db_initialized_by_client = False
        await close_db()


__all__ = ["check_queue", "client_init", "client_cleanup"]
