"""服务器主运行模块。

该模块作为服务器的主入口，负责以下工作：

- 设置信号处理器（捕获 Ctrl+C）。
- 启动服务器主循环。
- 初始化队列处理。
"""

import asyncio
import signal
import sys

from akaribot.core.constants import Info, lang_list
from akaribot.core.database import register_reload_maintenance_window
from akaribot.core.logger import Logger
from akaribot.core.queue.server import JobQueueServer
from akaribot.core.queue.rpc import set_default_peer
from akaribot.core.scheduler import SchedulerLifecycle
from akaribot.core.server.init import init_async, load_prompt
from akaribot.core.server.terminate import (
    RESTART_EXIT_CODE,
    _wait_for_restart_exit,
    cleanup_sessions,
    is_restart_requested,
    register_restart_trigger,
    reset_restart_state,
)

from akaribot.core.i18n import build_locale_snapshot, collect_locale_paths, connect_locale_snapshot

stop_event = asyncio.Event()


def inner_ctrl_c_signal_handler(sig, frame):
    stop_event.set()


def register_signal_handlers() -> None:
    """在主线程注册 SIGINT 信号处理器，非主线程调用时跳过。"""
    try:
        signal.signal(signal.SIGINT, inner_ctrl_c_signal_handler)
    except ValueError:
        # 非主线程无法注册信号处理器，交由外部停止事件控制退出。
        pass


def _queue_reload_maintenance_window():
    return JobQueueServer.maintenance_window(exclusive=True)


def _scheduler_reload_maintenance_window():
    return SchedulerLifecycle.maintenance_window()


def register_server_reload_maintenance_windows() -> None:
    """为数据库热重载注册服务端的队列与定时任务维护窗口。"""
    register_reload_maintenance_window(_queue_reload_maintenance_window)
    register_reload_maintenance_window(_scheduler_reload_maintenance_window)


async def main(process_stop_event=None) -> int:
    """服务器主函数，返回进程退出码（正常退出为 0，请求重启为 33）。"""
    Logger.info("Starting AkariBot Server...")
    reset_restart_state()
    register_restart_trigger(stop_event.set)
    set_default_peer(JobQueueServer)
    register_server_reload_maintenance_windows()
    queue_task = None
    prompt_task = None
    try:
        locale_loaded_err = build_locale_snapshot(list(lang_list.keys()), collect_locale_paths(), "akari-bot")
        connect_locale_snapshot("akari-bot")
        await init_async(send_prompt=False)
        queue_task = asyncio.create_task(JobQueueServer.check_job_queue(), name="server-queue-poller")
        await JobQueueServer.wait_ready()
        # 重启提示在后台发送，避免等待客户端上线期间阻塞主循环响应停止与重启事件。
        prompt_task = asyncio.create_task(load_prompt(locale_loaded_err), name="server-restart-prompt")
        await asyncio.sleep(0)
        while not stop_event.is_set() and not (process_stop_event and process_stop_event.is_set()):
            # 队列轮询是 Server 收发消息的核心机制。轮询异常退出时必须及时向上抛出，以便守护进程检测并重启。
            stop_wait = asyncio.create_task(stop_event.wait(), name="server-stop-wait")
            try:
                done, _ = await asyncio.wait(
                    {queue_task, stop_wait},
                    timeout=0.5,
                    return_when=asyncio.FIRST_COMPLETED,
                )
            finally:
                if not stop_wait.done():
                    stop_wait.cancel()
                    await asyncio.gather(stop_wait, return_exceptions=True)
            if queue_task in done:
                if queue_task.cancelled():
                    if JobQueueServer._shutting_down:
                        await _wait_for_restart_exit()
                        if (
                            stop_event.is_set()
                            or is_restart_requested()
                            or (process_stop_event and process_stop_event.is_set())
                        ):
                            break
                        raise RuntimeError("Server queue poller stopped during shutdown without restarting.")
                    raise RuntimeError("Server queue poller was cancelled unexpectedly.")
                if error := queue_task.exception():
                    raise error
                raise RuntimeError("Server queue poller stopped unexpectedly.")
    finally:
        register_restart_trigger(None)
        Logger.info("Stopping AkariBot Server...")
        if prompt_task is not None:
            if not prompt_task.done():
                prompt_task.cancel()
            await asyncio.gather(prompt_task, return_exceptions=True)
        await cleanup_sessions()
        # `cleanup_sessions()` 会在释放依赖 Queue 的后台上下文后停止轮询器。
        # 此处确保局部 `queue_task` 在任意异常退出路径下均被取消并等待结束。
        if queue_task is not None:
            if not queue_task.done():
                queue_task.cancel()
            await asyncio.gather(queue_task, return_exceptions=True)
        Logger.success("AkariBot Server stopped successfully.")
    return RESTART_EXIT_CODE if is_restart_requested() else 0


def run_async(
    subprocess: bool = False,
    binary_mode: bool = False,
    process_stop_event=None,
    daemon_pid: int | None = None,
    hub_pid: int | None = None,
):
    """运行服务器。

    :param subprocess: 是否以子进程模式运行。
    :param binary_mode: 是否启用二进制模式。
    :param process_stop_event: 守护进程用于请求平滑停止的事件。
    :param daemon_pid: 守护进程 PID，用于统计非节点进程的内存占用。
    :param hub_pid: 内置 JobQueue Hub 子进程 PID，用于统计非节点进程的内存占用。
    """
    Info.subprocess = subprocess
    Info.binary_mode = binary_mode
    Info.daemon_pid = daemon_pid
    Info.hub_pid = hub_pid
    register_signal_handlers()
    exit_code = asyncio.run(main(process_stop_event))
    if exit_code:
        sys.exit(exit_code)


if __name__ == "__main__":
    run_async()
