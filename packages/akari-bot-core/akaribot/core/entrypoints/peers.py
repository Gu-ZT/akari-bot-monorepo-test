"""JobQueue 节点快照入口。

供 CLI 与 TUI 以子进程调用。连接状态的唯一来源为数据表 ``job_queue_peers`` 中的租约，``Alive`` 仅为进程内缓存。

无法获取数据时按回退状态处理，输出 ``available: false`` 与原因并返回退出码 0，供调用方展示为未知。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime

from akaribot.core.i18n import t_core


async def _snapshot() -> dict:
    # core 的配置在导入阶段加载，实例配置缺失时导入即会抛出异常，因此将导入纳入回退路径。
    try:
        from akaribot.core.database import close_db, init_db
        from akaribot.core.database.models import JobQueuePeersTable

        await init_db(load_module_db=False, generate_schemas=False)
    except Exception as exc:  # noqa: BLE001 - 数据库不可用属于回退状态。
        return {"peers": [], "available": False, "note": t_core("entrypoint.peers.error.db_unavailable", error=exc)}

    try:
        rows = await JobQueuePeersTable.all()
    except Exception as exc:  # noqa: BLE001 - 数据表不存在时同样回退。
        return {"peers": [], "available": False, "note": t_core("entrypoint.peers.error.table_unreadable", error=exc)}
    finally:
        await close_db()

    now = datetime.now(UTC)
    peers = []
    for row in rows:
        lease = row.lease_until
        # 租约是连接状态的唯一来源，已过期的记录即使仍保留在数据表中，也判定为离线。
        expired = lease is not None and lease.replace(tzinfo=lease.tzinfo or UTC) <= now
        peers.append(
            {
                "peer_id": row.peer_id,
                "service": row.service,
                "role": row.role,
                "state": "expired" if expired else row.state,
                "online": not expired and row.state == "ready",
                "lease_until": lease.isoformat() if lease else None,
                "metadata": row.metadata or {},
            }
        )
    return {"peers": peers, "available": True, "note": ""}


def main(argv: list[str] | None = None) -> int:
    """入口。

    :param argv: 命令行参数，默认使用 ``sys.argv[1:]``。
    :return: 进程退出码。
    """
    parser = argparse.ArgumentParser(
        prog="python -m akaribot.core.entrypoints.peers",
        description=t_core("entrypoint.peers.help.desc"),
    )
    # 默认输出 JSON，同时保留 `--json` 选项以与 TUI 数据源的调用方式保持一致。
    parser.add_argument("--json", action="store_true", help=t_core("entrypoint.peers.help.json"))
    parser.add_argument("--text", action="store_true", help=t_core("entrypoint.peers.help.text"))
    args = parser.parse_args(argv)

    data = asyncio.run(_snapshot())
    if not args.text:
        json.dump(data, sys.stdout, ensure_ascii=False, default=str)
        sys.stdout.write("\n")
        return 0

    for peer in data["peers"]:
        mark = t_core("entrypoint.peers.state.online" if peer["online"] else "entrypoint.peers.state.offline")
        print(f"{peer['peer_id']}\t{peer['service']}\t{peer['state']}\t{mark}")
    if not data["available"]:
        print(t_core("entrypoint.peers.error.unavailable", note=data["note"]), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
