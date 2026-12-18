"""core.entrypoints.peers 节点快照入口单元测试。"""

import asyncio
import io
import json
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from akaribot.core import database as database_module
from akaribot.core.database import models as models_module
from akaribot.core.entrypoints import peers
from akaribot.testing import Tester, func_case


async def _test_snapshot_initializes_db_without_module_models():
    now = datetime.now(UTC)
    rows = [
        SimpleNamespace(
            peer_id="server-1",
            service="Server",
            role="server",
            state="ready",
            lease_until=now + timedelta(seconds=60),
            metadata={"platform_name": "Server"},
        ),
        SimpleNamespace(
            peer_id="client-1",
            service="Telegram",
            role="client",
            state="ready",
            lease_until=now - timedelta(seconds=60),
            metadata=None,
        ),
    ]
    init_mock = AsyncMock(return_value=True)
    close_mock = AsyncMock()
    all_mock = AsyncMock(return_value=rows)
    with (
        patch.object(database_module, "init_db", init_mock),
        patch.object(database_module, "close_db", close_mock),
        patch.object(models_module.JobQueuePeersTable, "all", all_mock),
    ):
        data = await peers._snapshot()

    return (
        init_mock.await_count == 1
        and init_mock.call_args.kwargs == {"load_module_db": False, "generate_schemas": False}
        and close_mock.await_count == 1
        and data["available"] is True
        and data["note"] == ""
        and len(data["peers"]) == 2
        and data["peers"][0]["online"] is True
        and data["peers"][0]["state"] == "ready"
        and data["peers"][1]["online"] is False
        and data["peers"][1]["state"] == "expired"
        and data["peers"][1]["metadata"] == {}
    )


async def _test_snapshot_handles_db_unavailable_fallback():
    init_mock = AsyncMock(side_effect=RuntimeError("db down"))
    close_mock = AsyncMock()
    with (
        patch.object(database_module, "init_db", init_mock),
        patch.object(database_module, "close_db", close_mock),
    ):
        data = await peers._snapshot()

    return (
        data["available"] is False and data["peers"] == [] and "db down" in data["note"] and close_mock.await_count == 0
    )


def _run_main_sync(sample: dict) -> tuple[int, str, int, str, str]:
    json_out = io.StringIO()
    text_out = io.StringIO()
    text_err = io.StringIO()
    with patch.object(peers, "_snapshot", AsyncMock(return_value=sample)):
        with redirect_stdout(json_out):
            json_code = peers.main(["--json"])
        with redirect_stdout(text_out), redirect_stderr(text_err):
            text_code = peers.main(["--text"])
    return json_code, json_out.getvalue(), text_code, text_out.getvalue(), text_err.getvalue()


async def _test_main_json_and_text_output():
    sample = {
        "peers": [
            {
                "peer_id": "server-1",
                "service": "Server",
                "role": "server",
                "state": "ready",
                "online": True,
                "lease_until": None,
                "metadata": {},
            }
        ],
        "available": True,
        "note": "",
    }
    json_code, json_text, text_code, text_output, text_err = await asyncio.to_thread(_run_main_sync, sample)

    return (
        json_code == 0
        and json.loads(json_text) == sample
        and text_code == 0
        and "server-1\tServer\tready\t在线" in text_output
        and text_err == ""
    )


@func_case
async def test_peers_entrypoint(tester: Tester):
    """core.entrypoints.peers 节点快照入口测试"""
    await tester.test(_test_snapshot_initializes_db_without_module_models, "快照仅初始化核心模型并区分在线与过期节点")
    await tester.test(_test_snapshot_handles_db_unavailable_fallback, "数据库不可用时返回回退状态")
    await tester.test(_test_main_json_and_text_output, "命令行 JSON 与文本输出格式")
    return tester
