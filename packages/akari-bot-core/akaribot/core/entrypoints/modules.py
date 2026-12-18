"""模块全局加载入口。

供 CLI 与 TUI 以子进程调用。``list`` 读取 ``module_status`` 数据表，``load`` 与 ``unload`` 通过
JobQueue RPC 交由运行中的 Server 执行 ``ModulesManager.load_module()`` 与 ``unload_module()``。

上述 2 个函数需要在队列与调度器的维护窗口内修改当前进程的模块索引，在独立进程中索引为空，直接调用仅会返回
``False``。

标准输出仅输出结果，提示与日志输出至标准错误。退出码 0 表示成功，1 表示运行时失败，2 表示输入参数错误。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from akaribot.core.i18n import t_core

# 等待 Server 确认模块变更的最长时间（单位为秒）。热加载需要处理完队列任务并获取调度器窗口，因此高于常规查询。
RPC_TIMEOUT_SECONDS = 60

# 节点注册与就绪的最长等待时间（单位为秒）。超时表明实例的 JobQueue 不可用。
PEER_READY_TIMEOUT_SECONDS = 15


class InstanceUnreachable(RuntimeError):
    """无法连接运行中的 Server 实例。"""


async def _status() -> dict[str, bool]:
    # 表不存在表示实例尚未完成首次启动，在外部表现上与状态为空一致，因此一并返回空映射。
    from akaribot.core.database import close_db, init_db
    from akaribot.core.database.models import ModuleStatus

    await init_db(load_module_db=False, generate_schemas=False)
    try:
        try:
            return dict(await ModuleStatus.all().values_list("module_name", "load"))
        except Exception as exc:  # noqa: BLE001 - 状态表不可读时回退为空记录，并如实输出原因。
            print(t_core("entrypoint.modules.warn.status_unreadable", error=exc), file=sys.stderr)
            return {}
    finally:
        await close_db()


def _declared() -> dict[str, str]:
    # 清单中的 `provides_modules` 覆盖内置模块与已安装模块包。声明为空的包仅在运行时才能
    # 确定注册名称，此处不生成条目，其模块名称由状态表补充，包名为空。
    from akaribot.core.registry import PackageRegistry

    PackageRegistry.discover()
    declared: dict[str, str] = {}
    for entry in PackageRegistry.modules().values():
        dist = entry.dist_name or f"akari-bot-module-{entry.name}"
        for name in entry.manifest.provides_modules:
            declared.setdefault(name, dist)
    return declared


def collect() -> tuple[list[dict], str]:
    """汇总各注册模块的全局加载状态。

    模块名称为发现层声明与状态表已有记录的并集，前者覆盖已安装模块包，后者覆盖内置
    模块。``loaded`` 仅在状态表有记录时为布尔值，无记录时以 ``null`` 表示尚未初始化。

    :return: 由按名称排序的 ``{name, loaded, installed_dist}`` 列表与操作提示说明组成的二元组。
    """
    declared = _declared()
    status = asyncio.run(_status())
    # 下划线开头的条目属于框架内部注册（如解析器策略与错误处理），仅供内部使用，直接过滤。
    names = sorted(name for name in set(declared) | set(status) if not name.startswith("_"))
    items = [{"name": name, "loaded": status.get(name), "installed_dist": declared.get(name, "")} for name in names]
    note = "" if status else t_core("entrypoint.modules.note.status_empty")
    return items, note


async def _connect_database_if_needed() -> bool:
    from akaribot.core.config.jobqueue import JobQueueConfig

    if JobQueueConfig.jobqueue_backend.strip().lower() != "database":
        return False
    from akaribot.core.database import init_db

    await init_db(load_module_db=False, generate_schemas=False)
    return True


async def _notify_server(module: str, action: str) -> bool:
    # 当前进程注册为临时节点执行单次 RPC 调用，保持模块索引与状态表只读。
    from akaribot.core.queue.backend import create_jobqueue_backend
    from akaribot.core.queue.base import JobQueueBase
    from akaribot.core.queue.contracts import ServerAPI
    from akaribot.core.queue.peer import PeerSelector

    class CliPeer(JobQueueBase):
        """仅发送单次请求的一次性 RPC 节点。"""

    poller = None
    database_connected = False
    try:
        try:
            # 后端与节点初始化失败在表现上与连接失败一致，均表明实例的 JobQueue 不可用。
            database_connected = await _connect_database_if_needed()
            CliPeer.configure_backend(create_jobqueue_backend())
            CliPeer.configure_peer(role="cli", service="CLI", capabilities=["rpc"])
        except Exception as exc:  # noqa: BLE001 - 配置未生成或后端不可用，均视为实例不可用。
            raise InstanceUnreachable(t_core("entrypoint.jobqueue.unavailable", error=exc)) from exc
        poller = asyncio.create_task(CliPeer.check_job_queue())
        try:
            await CliPeer.wait_ready(timeout=PEER_READY_TIMEOUT_SECONDS)
            servers = await CliPeer.registry.resolve(PeerSelector.service("Server"))
        except Exception as exc:  # noqa: BLE001 - 无法连接 JobQueue 与实例未运行在表现上一致。
            raise InstanceUnreachable(str(exc) or exc.__class__.__name__) from exc
        if not servers:
            raise InstanceUnreachable(t_core("entrypoint.jobqueue.no_online_server"))
        return bool(
            await ServerAPI.post_module_action.using(CliPeer).with_timeout(RPC_TIMEOUT_SECONDS)(
                module=module, action=action
            )
        )
    finally:
        if poller is not None:
            poller.cancel()
            await asyncio.gather(poller, return_exceptions=True)
        if database_connected:
            from akaribot.core.database import close_db

            await close_db()


def _known_modules() -> tuple[set[str], bool]:
    # 与 list 规则一致，过滤下划线开头的框架内部注册条目。
    declared = {name for name in _declared() if not name.startswith("_")}
    try:
        status = asyncio.run(_status())
    except Exception as exc:  # noqa: BLE001 - 校验仅用于提前拦截输入笔误，无法读取状态表时不应阻断操作。
        print(t_core("entrypoint.modules.warn.skip_validation", error=exc), file=sys.stderr)
        return declared, False
    return declared | set(status), bool(status)


def _load_or_unload(module: str, action: str) -> int:
    known, status_seen = _known_modules()
    if module not in known:
        key = (
            "entrypoint.modules.error.unknown_module"
            if status_seen
            else "entrypoint.modules.error.unknown_module_no_status"
        )
        print(t_core(key, module=repr(module)), file=sys.stderr)
        return 2

    from akaribot.core.queue.errors import RpcError, RpcTimeoutError

    try:
        changed = asyncio.run(_notify_server(module, action))
    except InstanceUnreachable as exc:
        print(t_core("entrypoint.modules.error.instance_stopped_detail", error=exc), file=sys.stderr)
        return 1
    except RpcTimeoutError as exc:
        print(t_core("entrypoint.modules.error.rpc_timeout", seconds=RPC_TIMEOUT_SECONDS, error=exc), file=sys.stderr)
        print(t_core("entrypoint.modules.error.rpc_timeout_hint"), file=sys.stderr)
        return 1
    except RpcError as exc:
        print(t_core("entrypoint.modules.error.notify_failed", error=exc), file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - 入口层统一捕获异常，错误信息面向调用方展示。
        print(t_core("entrypoint.modules.error.notify_failed", error=exc), file=sys.stderr)
        return 1

    if not changed:
        reject_key = (
            "entrypoint.modules.error.rejected_load" if action == "load" else "entrypoint.modules.error.rejected_unload"
        )
        print(t_core(reject_key, module=module), file=sys.stderr)
        return 1
    success_key = "entrypoint.modules.success.loaded" if action == "load" else "entrypoint.modules.success.unloaded"
    print(t_core(success_key, module=module))
    return 0


def main(argv: list[str] | None = None) -> int:
    """入口。

    :param argv: 命令行参数，默认使用 ``sys.argv[1:]``。
    :return: 进程退出码。
    """
    parser = argparse.ArgumentParser(
        prog="python -m akaribot.core.entrypoints.modules",
        description=t_core("entrypoint.modules.help.desc"),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    listing = sub.add_parser("list", help=t_core("entrypoint.modules.help.list"))
    listing.add_argument("--json", action="store_true", help=t_core("entrypoint.modules.help.list_json"))

    load = sub.add_parser("load", help=t_core("entrypoint.modules.help.load"))
    load.add_argument("module", help=t_core("entrypoint.modules.help.module_arg"))

    unload = sub.add_parser("unload", help=t_core("entrypoint.modules.help.unload"))
    unload.add_argument("module", help=t_core("entrypoint.modules.help.module_arg"))

    args = parser.parse_args(argv)

    if args.command == "list":
        try:
            items, note = collect()
        except Exception as exc:  # noqa: BLE001 - 入口层统一捕获异常，错误信息面向调用方展示。
            print(t_core("entrypoint.modules.error.read_status_failed", error=exc), file=sys.stderr)
            return 1
        if note:
            print(note, file=sys.stderr)
        if args.json:
            json.dump(items, sys.stdout, ensure_ascii=False)
            sys.stdout.write("\n")
            return 0
        for item in items:
            loaded = item["loaded"]
            state = "unknown" if loaded is None else ("loaded" if loaded else "unloaded")
            print(f"{item['name']}\t{state}\t{item['installed_dist'] or '-'}")
        return 0

    return _load_or_unload(args.module, args.command)


if __name__ == "__main__":
    sys.exit(main())
