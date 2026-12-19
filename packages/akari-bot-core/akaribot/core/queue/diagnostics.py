"""进程内存占用采集。"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass
from typing import Any

import psutil

from akaribot.core.logger import Logger

# 非节点进程以固定标签标识，本地化由展示层处理。
DAEMON_LABEL = "daemon"
HUB_LABEL = "jobqueue-hub"
# 广播采集整体失败时的占位标签，避免与进程不存在混淆。
PEERS_LABEL = "peers"

# 进程内存占用缓存的有效时长（单位为秒）。ping 为公开命令，缓存可抑制连续调用引发的重复广播采集。
USAGE_CACHE_TTL_SECONDS = 5
# 单次广播采集的最长等待时间（单位为秒），避免单个无响应进程使 ping 阻塞至默认超时。
USAGE_GATHER_TIMEOUT_SECONDS = 3
# 单个进程失败原因的最大字符长度，避免远端异常消息过长影响回复。
REASON_MAX_LENGTH = 120


@dataclass(frozen=True)
class ProcessUsage:
    """单个进程的内存占用。``memory`` 为字节，``metric`` 说明统计方式。"""

    name: str
    pid: int | None
    memory: int
    metric: str
    threads: int | None = None


@dataclass(frozen=True)
class ProcessUnavailable:
    """未能获取内存占用的进程及其原因。"""

    name: str
    reason: str


def collect_self_usage() -> dict[str, int]:
    """采集当前进程的内存指标。``uss`` 无法获取时不写入该键，由调用方改用 ``rss``。"""
    process = psutil.Process()
    usage = {
        "pid": process.pid,
        "rss": process.memory_info().rss,
        "threads": process.num_threads(),
    }
    try:
        usage["uss"] = process.memory_full_info().uss
    except (psutil.Error, OSError):
        # 容器内缺少 smaps 等场景下可能无法读取自身 USS，此时静默回退使用 `rss`。
        pass
    return usage


def collect_external_usage(pid: int | None) -> dict[str, int] | None:
    """按 PID 读取本机其他进程的内存指标，进程不存在或不可读时返回 None。"""
    if not pid:
        return None
    try:
        process = psutil.Process(pid)
        return {
            "pid": pid,
            "rss": process.memory_info().rss,
            "threads": process.num_threads(),
        }
    except (psutil.Error, OSError):
        return None


def build_usage(name: str, usage: dict[str, int]) -> ProcessUsage | None:
    """将原始指标转换为展示行，缺少可用指标的数据视为无效。"""
    memory = usage.get("uss")
    metric = "USS"
    if not isinstance(memory, int):
        memory = usage.get("rss")
        metric = "RSS"
    if not isinstance(memory, int):
        return None
    pid = usage.get("pid")
    threads = usage.get("threads")
    return ProcessUsage(
        name=name,
        pid=pid if isinstance(pid, int) else None,
        memory=memory,
        metric=metric,
        threads=threads if isinstance(threads, int) else None,
    )


def summarize_process_usage(
    results: dict[str, list],
    errors: dict[str, str],
    peers: dict[str, dict],
) -> tuple[list[ProcessUsage], list[ProcessUnavailable]]:
    """将信号广播分发的逐实例结果整理为按服务名称排序的展示行。

    :param results: ``SignalReport.results``，即 ``peer_id`` 到各进程内订阅者返回值的映射。
    :param errors: ``SignalReport.errors``，即 ``peer_id`` 到失败原因的映射。
    :param peers: ``Alive.values`` 快照，用于将 ``peer_id`` 还原为服务名称。
    """

    def display_name(peer_id: str) -> str:
        data = peers.get(peer_id) or {}
        service = data.get("service") or data.get("client_name")
        return service if isinstance(service, str) and service else peer_id

    usages = []
    failures = []
    for peer_id, values in results.items():
        name = display_name(peer_id)
        usage = None
        for value in values:
            if isinstance(value, dict):
                usage = build_usage(name, value)
            if usage is not None:
                break
        if usage is None:
            # 指标数据无效的进程仍需要列出，避免该进程从输出中缺失。
            failures.append(ProcessUnavailable(name, "invalid"))
            continue
        usages.append(usage)
    for peer_id, reason in errors.items():
        failures.append(ProcessUnavailable(display_name(peer_id), str(reason)[:REASON_MAX_LENGTH]))
    usages.sort(key=lambda usage: (usage.name, usage.pid or 0))
    failures.sort(key=lambda failure: failure.name)
    return usages, failures


def usage_payload(
    usages: list[ProcessUsage],
    failures: list[ProcessUnavailable],
) -> dict[str, Any]:
    """将内存占用汇总转换为可通过 RPC 与 JSON 传递的纯字典。"""
    return {
        "items": [
            {
                "name": usage.name,
                "pid": usage.pid,
                "memory": usage.memory,
                "metric": usage.metric,
                "threads": usage.threads,
            }
            for usage in usages
        ],
        "failures": [{"name": failure.name, "reason": failure.reason} for failure in failures],
    }


_usage_cache: tuple[float, list[ProcessUsage], list[ProcessUnavailable]] | None = None
_usage_lock = asyncio.Lock()


async def gather_process_usage(
    use_cache: bool = True,
) -> tuple[list[ProcessUsage], list[ProcessUnavailable]]:
    """汇总各进程的内存占用。"""
    global _usage_cache

    now = time.monotonic()
    if use_cache and _usage_cache and now - _usage_cache[0] < USAGE_CACHE_TTL_SECONDS:
        return _usage_cache[1], _usage_cache[2]

    async with _usage_lock:
        # 等待锁期间可能已有采集完成，重新检查缓存以免重复广播采集。
        now = time.monotonic()
        if use_cache and _usage_cache and now - _usage_cache[0] < USAGE_CACHE_TTL_SECONDS:
            return _usage_cache[1], _usage_cache[2]

        from akaribot.core.alive import Alive
        from akaribot.core.constants import Info
        from .contracts import ProcessAPI
        from .peer import PeerSelector

        usages = []
        for label, pid in ((DAEMON_LABEL, Info.daemon_pid), (HUB_LABEL, Info.hub_pid)):
            external = collect_external_usage(pid)
            if external and (usage := build_usage(label, external)):
                usages.append(usage)

        failures: list[ProcessUnavailable] = []
        try:
            report = await ProcessAPI.resource_usage.with_timeout(USAGE_GATHER_TIMEOUT_SECONDS).gather(
                PeerSelector.all()
            )
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            # 广播采集整体失败时仍返回非节点进程数据，并附加一条节点数据缺失的失败记录。
            Logger.exception("Failed to gather per-process resource usage.")
            failures = [ProcessUnavailable(PEERS_LABEL, type(exc).__name__)]
        else:
            peer_usages, failures = summarize_process_usage(report.results, report.errors, dict(Alive.values))
            usages.extend(peer_usages)

        _usage_cache = (time.monotonic(), usages, failures)
        return usages, failures
