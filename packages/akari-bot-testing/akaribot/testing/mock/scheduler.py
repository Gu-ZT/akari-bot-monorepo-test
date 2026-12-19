"""计划任务模拟工具，用于测试模块的定时任务注册与执行。"""

from __future__ import annotations

import asyncio
from typing import Callable

from akaribot.core.constants.info import Info
from akaribot.core.loader import ModulesManager
from akaribot.core.module_runtime import ModuleRuntimeManager


def get_scheduled_tasks(module_name: str | None = None) -> list[dict]:
    """获取已注册的计划任务列表。

    :param module_name: 指定模块名称，为 None 时返回全部模块的计划任务。
    :return: 计划任务信息列表，每项包含 module_name、function 与 trigger。
    """
    tasks = []
    modules = ModulesManager.modules

    for name, mod in modules.items():
        if module_name and name != module_name:
            continue
        if not mod.schedule_list:
            continue
        for schedule in mod.schedule_list.set:
            tasks.append(
                {
                    "module_name": name,
                    "function": schedule.function,
                    "function_name": schedule.function.__name__
                    if hasattr(schedule.function, "__name__")
                    else str(schedule.function),
                    "trigger": schedule.trigger,
                    "trigger_type": type(schedule.trigger).__name__,
                }
            )

    return tasks


def get_schedule_summary() -> dict[str, list[str]]:
    """获取全部模块的计划任务概览。

    :return: ``{module_name: [trigger_type, ...]}`` 字典。
    """
    summary = {}
    tasks = get_scheduled_tasks()
    for t in tasks:
        name = t["module_name"]
        if name not in summary:
            summary[name] = []
        summary[name].append(t["trigger_type"])
    return summary


async def run_schedule_function(func: Callable, timeout: float = 30, *, module_name: str | None = None) -> dict:
    """手动执行一个计划任务函数。

    :param func: 计划任务函数。
    :param timeout: 超时时间（秒）。
    :param module_name: 可选模块名称，提供时在对应模块运行时上下文中执行。
    :return: ``{"success": bool, "error": str | None, "elapsed": float}`` 字典。
    """
    import time

    start = time.time()
    try:
        if module_name is None:
            await asyncio.wait_for(func(), timeout=timeout)
        else:
            async with ModuleRuntimeManager.use(module_name):
                await asyncio.wait_for(func(), timeout=timeout)
        return {"success": True, "error": None, "elapsed": time.time() - start}
    except asyncio.TimeoutError:
        return {"success": False, "error": "Timeout", "elapsed": time.time() - start}
    except Exception as e:
        return {"success": False, "error": f"{type(e).__name__}: {e}", "elapsed": time.time() - start}


async def run_all_schedules_for_module(module_name: str, timeout: float = 30) -> list[dict]:
    """执行指定模块的全部计划任务。

    :param module_name: 模块名称。
    :param timeout: 单个任务的超时时间（秒）。
    :return: 执行结果列表。
    """
    tasks = get_scheduled_tasks(module_name)
    results = []
    for t in tasks:
        result = await run_schedule_function(t["function"], timeout=timeout, module_name=t["module_name"])
        result["module_name"] = module_name
        result["function_name"] = t["function_name"]
        results.append(result)
    return results


class strict_http:
    """在上下文内使未录制的 HTTP 请求立即失败。"""

    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._previous = False

    def __enter__(self):
        self._previous = Info.http_mock_strict
        Info.http_mock_strict = self.enabled
        return self

    def __exit__(self, *exc_info):
        Info.http_mock_strict = self._previous
        return False


def reset_startup_mute(module_path: str) -> bool:
    """停用模块的首轮静默开关。

    :param module_path: 模块的导入路径，例如 ``akaribot.modules.mcv_rss``。
    :return: 是否确实存在并重置了该开关。
    """
    import importlib

    try:
        mod = importlib.import_module(module_path)
    except ImportError:
        return False

    current = getattr(mod, "startup_mute", None)
    if current is None:
        return False
    if isinstance(current, list):
        setattr(mod, "startup_mute", [False] * len(current))
    else:
        setattr(mod, "startup_mute", False)
    return True


async def force_run_schedule(
    module_name: str,
    module_path: str | None = None,
    stored_keys: tuple[str, ...] = (),
    timeout: float = 30,
) -> list[dict]:
    """忽略内部限制条件，立即触发指定模块的全部定时任务。

    :param module_name: 注册的模块名称，用于获取其定时任务。
    :param module_path: 模块导入路径，提供时会重置其 ``startup_mute``。
    :param stored_keys: 需要清空的持久化去重列表键名。
    :param timeout: 单个任务的超时时间（秒）。
    :return: 每个任务的执行结果列表。
    """
    from akaribot.core.builtins.bot import Bot
    from akaribot.core.services.storedata import update_stored_list

    if module_path:
        reset_startup_mute(module_path)
    for key in stored_keys:
        await update_stored_list(Bot.Info.client_name, key, [])

    return await run_all_schedules_for_module(module_name, timeout=timeout)


def get_module_hooks(module_name: str | None = None) -> dict[str, Callable]:
    """获取已注册且带名称的 Hook。

    :param module_name: 指定模块名称，为 None 时返回全部 Hook。
    :return: ``{Hook 完整名称: Hook 函数}`` 字典。
    """
    subscriptions = ModulesManager.modules_hook_subscriptions
    hooks = {
        name: subscription.function
        for name, entries in subscriptions.items()
        if entries
        for subscription in entries[:1]
    }
    if module_name is None:
        return hooks
    return {name: fn for name, fn in hooks.items() if name.split(".")[0] == module_name}


async def run_hook(hook_name: str, args: dict | None = None, session_info=None, timeout: float = 30) -> dict:
    """按名称手动触发一个带名称的 Hook。

    :param hook_name: Hook 完整名称，形如 ``wikilog.keepalive``。
    :param args: 传递给 Hook 的参数字典。
    :param session_info: 触发 Hook 的会话，部分 Hook 依赖其获取场景信息。
    :param timeout: 超时时间（秒）。
    :return: ``{"success": bool, "error": str | None, "result": Any}`` 字典。
    """
    from akaribot.core.builtins.hooks import dispatch_module_hook

    try:
        result = await dispatch_module_hook(
            hook_name,
            session_info=session_info,
            args=args,
            timeout=timeout,
        )
        return {"success": True, "error": None, "result": result}
    except asyncio.TimeoutError:
        return {"success": False, "error": "Timeout", "result": None}
    except Exception as e:
        return {"success": False, "error": f"{type(e).__name__}: {e}", "result": None}


__all__ = [
    "get_scheduled_tasks",
    "get_schedule_summary",
    "run_schedule_function",
    "run_all_schedules_for_module",
    "get_module_hooks",
    "run_hook",
    "force_run_schedule",
    "reset_startup_mute",
    "strict_http",
]
