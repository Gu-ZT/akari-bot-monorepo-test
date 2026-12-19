"""无数据库客户端初始化、Union 轻量快照与服务端 Union RPC 单元测试。"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from unittest.mock import AsyncMock, patch

from akaribot.core.builtins.converter import converter
from akaribot.core.builtins.session.info import EventInfo, SessionInfo
from akaribot.core.builtins.session.union_snapshot import (
    UNION_SNAPSHOT_CACHE_TTL_SECONDS,
    SenderUnionSnapshot,
    TargetUnionSnapshot,
    clear_union_snapshot_cache,
)
import akaribot.core.client.init as client_init_module
from akaribot.core.config.jobqueue import JobQueueConfig
from akaribot.core.database.models import SenderUnionInfo, TargetUnionInfo, UnfriendlyActionRecords
from akaribot.core.logger import Logger
from akaribot.core.queue import codec, server
from akaribot.core.queue.contracts import ServerAPI
from akaribot.testing import Tester, func_case


def _wire(value):
    return json.loads(json.dumps(value, ensure_ascii=False, allow_nan=False))


def _test_websocket_client_init_skips_database_and_tortoise() -> bool:
    script = """
import asyncio
import sys
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import akaribot.core.client.init as client_init_module
from akaribot.core.builtins.session.features import Features
from akaribot.core.config.jobqueue import JobQueueConfig, JobQueueSecretConfig
from akaribot.core.database.state import is_db_initialized

async def main():
    init_db_spy = AsyncMock(return_value=True)
    with (
        patch.object(JobQueueConfig, "jobqueue_backend", "websocket"),
        patch.object(JobQueueSecretConfig, "jobqueue_websocket_token", "test-ws-token"),
        patch.object(client_init_module, "init_db", new=init_db_spy),
        patch.object(client_init_module, "connect_locale_snapshot"),
        patch.object(client_init_module.JobQueueClient, "configure_peer", new=Mock()),
        patch.object(client_init_module.Bot, "ContextSlots", [SimpleNamespace(features=Features())]),
        patch.object(client_init_module.Bot, "fetched_session_ctx_slot", 0),
    ):
        await client_init_module.client_init(queue=False, rename_logger=False)
        assert init_db_spy.await_count == 0
        assert client_init_module.JobQueueClient.backend.name == "websocket"
        assert is_db_initialized() is False
        await client_init_module.client_cleanup()

asyncio.run(main())
forbidden = ("tortoise", "asyncmy", "aiosqlite", "akaribot.core.loader")
loaded = [
    prefix
    for prefix in forbidden
    if any(name == prefix or name.startswith(prefix + ".") for name in sys.modules)
]
assert not loaded, f"unexpected modules loaded: {loaded}"
"""
    probe = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=30, check=False)
    if probe.returncode != 0:
        Logger.error(f"Subprocess check failed: {probe.stderr}")
    return probe.returncode == 0


def _test_client_init_needs_db_resolution() -> bool:
    with patch.object(JobQueueConfig, "jobqueue_backend", "websocket"):
        ws_default = client_init_module._should_init_db(False, None)
        ws_module_db = client_init_module._should_init_db(True, None)
        ws_force_true = client_init_module._should_init_db(False, True)
        ws_force_false = client_init_module._should_init_db(True, False)
    with patch.object(JobQueueConfig, "jobqueue_backend", "database"):
        db_default = client_init_module._should_init_db(False, None)
        db_force_false = client_init_module._should_init_db(False, False)
    return (
        ws_default is False
        and ws_module_db is True
        and ws_force_true is True
        and ws_force_false is False
        and db_default is True
        and db_force_false is False
    )


async def _test_dbless_session_assign_uses_rpc_and_3s_cache() -> bool:
    clear_union_snapshot_cache()
    target_id = "DBLESS|Group|100"
    sender_id = "DBLESS|User|200"
    rpc_payload = {
        "target": {
            "union_id": "UTID|dbless-target",
            "locale": "zh_cn",
            "blocked": False,
            "muted": True,
            "modules": ["wiki"],
            "custom_admins": ["USID|admin"],
            "banned_users": ["USID|banned"],
            "target_data": {"in_post_whitelist": True, "timezone_offset": "+8", "command_prefix": ["!"]},
            "channel_id": 2,
            "markdown": True,
            "dark_mode": True,
            "timezone_offset": "+8",
        },
        "sender": {
            "union_id": "USID|dbless-sender",
            "blocked": False,
            "trusted": True,
            "superuser": True,
            "warns": 1,
            "petal": 42,
            "sender_data": {"use_markdown": False, "dark_mode": True, "timezone_offset": "+9"},
            "markdown": False,
            "dark_mode": True,
            "timezone_offset": "+9",
        },
    }
    resolve_rpc = AsyncMock(return_value=rpc_payload)
    now_value = time.monotonic()

    try:
        with (
            patch("akaribot.core.builtins.session.info.is_db_initialized", return_value=False),
            patch.object(ServerAPI, "resolve_session_unions", new=resolve_rpc),
            patch("akaribot.core.builtins.session.union_snapshot.time.monotonic", side_effect=lambda: now_value),
        ):
            first = await SessionInfo.assign(
                target_id=target_id,
                target_from="DBLESS|Group",
                client_name="DBLESS",
                sender_id=sender_id,
            )
            if resolve_rpc.await_count != 1:
                return False
            if not isinstance(first.target_union_info, TargetUnionSnapshot):
                return False
            if not isinstance(first.sender_union_info, SenderUnionSnapshot):
                return False
            if not (
                first.target_union_id == "UTID|dbless-target"
                and first.sender_union_id == "USID|dbless-sender"
                and first.target_union_info.target_data.get("in_post_whitelist") is True
                and first.target_union_info.markdown is True
                and first.target_union_info.dark_mode is True
                and first.target_union_info.timezone_offset == "+8"
                and first.sender_union_info.markdown is False
                and first.sender_union_info.dark_mode is True
                and first.sender_union_info.trusted is True
                and first.dark_mode is True
                and first.superuser is True
                and first.muted is True
                and first.petal == 42
                and first.target_channel_id == 2
                and "!" in first.prefixes
            ):
                return False

            # 验证就地修改已返回快照不会污染缓存，且 3 s 内再次构建命中本地缓存而不重复调用 RPC。
            first.target_union_info.target_data["in_post_whitelist"] = False
            second = await SessionInfo.assign(
                target_id=target_id,
                target_from="DBLESS|Group",
                client_name="DBLESS",
                sender_id=sender_id,
            )
            if resolve_rpc.await_count != 1:
                return False
            if second.target_union_info.target_data.get("in_post_whitelist") is not True:
                return False

            # `EventInfo` 在无数据库模式下同样复用短期缓存。
            event_info = await EventInfo.assign("member_join", target_id=target_id, sender_id=sender_id)
            if resolve_rpc.await_count != 1 or event_info.target_union_id != "UTID|dbless-target":
                return False

            # 超过 3 s 缓存有效期后重新向服务端获取最新快照。
            now_value += UNION_SNAPSHOT_CACHE_TTL_SECONDS + 1.0
            third = await SessionInfo.assign(
                target_id=target_id,
                target_from="DBLESS|Group",
                client_name="DBLESS",
                sender_id=sender_id,
            )
            return resolve_rpc.await_count == 2 and third.target_union_id == "UTID|dbless-target"
    finally:
        clear_union_snapshot_cache()


async def _test_converter_roundtrip_preserves_snapshot_and_legacy_payload() -> bool:
    target_id = "DBLESS-CONV|Group|1"
    sender_id = "DBLESS-CONV|User|1"
    target = await TargetUnionInfo.resolve_union(target_id)
    sender = await SenderUnionInfo.resolve_union(sender_id)
    try:
        await target.edit_target_data("in_post_whitelist", True)
        await target.edit_target_data("dark_mode", True)
        await sender.edit_sender_data("use_markdown", False)
        await sender.edit_sender_data("dark_mode", True)

        session = await SessionInfo.assign(
            target_id=target_id,
            target_from="DBLESS-CONV|Group",
            client_name="DBLESS-CONV",
            sender_id=sender_id,
        )
        wire_payload = _wire(converter.unstructure(session))
        restored = converter.structure(wire_payload, SessionInfo)

        snapshot_ok = (
            isinstance(restored.target_union_info, TargetUnionSnapshot)
            and isinstance(restored.sender_union_info, SenderUnionSnapshot)
            and restored.target_union_info.union_id == target.union_id
            and restored.target_union_info.target_data.get("in_post_whitelist") is True
            and restored.target_union_info.dark_mode is True
            and restored.sender_union_info.union_id == sender.union_id
            and restored.sender_union_info.sender_data.get("use_markdown") is False
            and restored.sender_union_info.markdown is False
            and restored.sender_union_info.dark_mode is True
            and restored.has_populated_unions() is False
        )

        # 兼容仅包含 `_type` 与 `union_id` 的旧格式测试或跨进程数据。
        legacy_payload = dict(wire_payload)
        legacy_payload["target_union_info"] = {"_type": "TargetUnionInfo", "union_id": "UTID|legacy-only"}
        legacy_payload["sender_union_info"] = {"_type": "SenderUnionInfo", "union_id": "USID|legacy-only"}
        legacy_restored = converter.structure(legacy_payload, SessionInfo)
        legacy_ok = (
            isinstance(legacy_restored.target_union_info, TargetUnionSnapshot)
            and legacy_restored.target_union_info.union_id == "UTID|legacy-only"
            and legacy_restored.target_union_info.target_data == {}
            and isinstance(legacy_restored.sender_union_info, SenderUnionSnapshot)
            and legacy_restored.sender_union_info.union_id == "USID|legacy-only"
        )
        return snapshot_ok and legacy_ok
    finally:
        await sender.delete_union()
        await target.delete_union()


async def _dispatch_server_rpc(method, handler, *args, **kwargs):
    encoded = _wire(method.encode_arguments(*args, **kwargs))
    raw_result = await method.dispatch(handler, encoded)
    return codec.decode(_wire(raw_result), method.result_type)


async def _test_server_api_union_rpcs_end_to_end() -> bool:
    prefix = "DBLESS-RPC|Guild|99|"
    target_a = f"{prefix}ch1"
    target_b = f"{prefix}ch2"
    target_single = "DBLESS-RPC|Group|1"
    sender_normal = "DBLESS-RPC|User|1"
    sender_su = "DBLESS-RPC|User|2"
    sender_ghost = "DBLESS-RPC|User|ghost"
    unknown_target = "DBLESS-RPC|Group|missing"

    u_a = await TargetUnionInfo.resolve_union(target_a)
    u_b = await TargetUnionInfo.resolve_union(target_b)
    u_single = await TargetUnionInfo.resolve_union(target_single)
    s_normal = await SenderUnionInfo.resolve_union(sender_normal)
    s_su = await SenderUnionInfo.resolve_union(sender_su)
    try:
        await u_single.edit_target_data("in_post_whitelist", True)
        await s_normal.edit_attr("trusted", True)
        await s_su.edit_attr("superuser", True)

        # 验证 `resolve_session_unions` 的正常解析以及 `create=False` 时缺失场景的返回值。
        resolved = await _dispatch_server_rpc(
            ServerAPI.resolve_session_unions,
            server.resolve_session_unions,
            target_id=target_single,
            sender_id=sender_normal,
            create=False,
        )
        t_snap = TargetUnionSnapshot.from_dict(resolved["target"])
        s_snap = SenderUnionSnapshot.from_dict(resolved["sender"])
        missing_resolved = await _dispatch_server_rpc(
            ServerAPI.resolve_session_unions,
            server.resolve_session_unions,
            target_id=unknown_target,
            sender_id=None,
            create=False,
        )
        if not (
            t_snap.union_id == u_single.union_id
            and t_snap.target_data.get("in_post_whitelist") is True
            and s_snap.union_id == s_normal.union_id
            and s_snap.trusted is True
            and missing_resolved == {"target": None, "sender": None}
        ):
            return False

        # 验证 `query_union_policy` 返回权限标志，且 `create_target=False` 时保持数据库无新增记录。
        policy = await _dispatch_server_rpc(
            ServerAPI.query_union_policy,
            server.query_union_policy,
            target_id=unknown_target,
            sender_id=sender_su,
            create_target=False,
            create_sender=False,
        )
        if not (
            policy
            == {
                "target_blocked": False,
                "sender_blocked": False,
                "sender_superuser": True,
                "sender_trusted": False,
            }
            and await TargetUnionInfo.get_by_target_id(unknown_target, create=False) is None
        ):
            return False

        # 验证 `check_mute=True` 且未达阈值时保持未封禁状态。
        mute_res = await _dispatch_server_rpc(
            ServerAPI.record_unfriendly_action,
            server.record_unfriendly_action,
            sender_id=sender_normal,
            action="restrict",
            target_id=target_single,
            reason="60",
            check_mute=True,
            block_target=True,
            untrust_sender=True,
        )
        u_single_check = await TargetUnionInfo.get_by_target_id(target_single, create=False)
        s_normal_check = await SenderUnionInfo.get_by_sender_id(sender_normal, create=False)
        if not (
            mute_res
            == {
                "triggered": False,
                "muted": False,
                "sender_superuser": False,
                "recorded_count": 1,
                "target_ids": [target_single],
            }
            and u_single_check.blocked is False
            and s_normal_check.trusted is True
        ):
            return False

        # 验证常规发送者执行 `kick` 且 `check_mute=False` 时触发封禁与取消信任。
        kick_res = await _dispatch_server_rpc(
            ServerAPI.record_unfriendly_action,
            server.record_unfriendly_action,
            sender_id=sender_normal,
            action="kick",
            target_id=target_single,
            reason="",
            check_mute=False,
            block_target=True,
            untrust_sender=True,
        )
        u_single_after = await TargetUnionInfo.get_by_target_id(target_single, create=False)
        s_normal_after = await SenderUnionInfo.get_by_sender_id(sender_normal, create=False)
        if not (
            kick_res
            == {
                "triggered": True,
                "muted": False,
                "sender_superuser": False,
                "recorded_count": 1,
                "target_ids": [target_single],
            }
            and u_single_after.blocked is True
            and s_normal_after.trusted is False
        ):
            return False

        # 验证 `target_prefix` 批量记录生效，且超级用户保持未封禁状态。
        su_prefix_res = await _dispatch_server_rpc(
            ServerAPI.record_unfriendly_action,
            server.record_unfriendly_action,
            sender_id=sender_su,
            action="kick",
            target_prefix=prefix,
            reason="",
            check_mute=False,
            block_target=True,
            untrust_sender=True,
        )
        u_a_after = await TargetUnionInfo.get_by_target_id(target_a, create=False)
        u_b_after = await TargetUnionInfo.get_by_target_id(target_b, create=False)
        if not (
            su_prefix_res["triggered"] is False
            and su_prefix_res["sender_superuser"] is True
            and su_prefix_res["recorded_count"] == 2
            and set(su_prefix_res["target_ids"]) == {target_a, target_b}
            and u_a_after.blocked is False
            and u_b_after.blocked is False
        ):
            return False

        # 验证无匹配前缀时直接返回空结果，保持发送者记录表不变。
        empty_prefix_res = await _dispatch_server_rpc(
            ServerAPI.record_unfriendly_action,
            server.record_unfriendly_action,
            sender_id=sender_ghost,
            action="kick",
            target_prefix="DBLESS-RPC|Guild|nonexistent|",
            reason="",
            check_mute=False,
            block_target=True,
            untrust_sender=True,
        )
        return (
            empty_prefix_res
            == {
                "triggered": False,
                "muted": False,
                "sender_superuser": False,
                "recorded_count": 0,
                "target_ids": [],
            }
            and await SenderUnionInfo.get_by_sender_id(sender_ghost, create=False) is None
        )
    finally:
        await UnfriendlyActionRecords.filter(sender_id__in=[sender_normal, sender_su, sender_ghost]).delete()
        await s_su.delete_union()
        await s_normal.delete_union()
        await u_single.delete_union()
        await u_b.delete_union()
        await u_a.delete_union()


@func_case
async def test_dbless_client(tester: Tester):
    """无数据库客户端初始化、Union 快照缓存与服务端 Union RPC 测试。"""
    await tester.test(
        _test_websocket_client_init_skips_database_and_tortoise,
        "WebSocket 客户端初始化不加载 tortoise 测试",
    )
    await tester.test(_test_client_init_needs_db_resolution, "client_init needs_db 判定逻辑测试")
    await tester.test(
        _test_dbless_session_assign_uses_rpc_and_3s_cache,
        "无数据库 SessionInfo.assign 通过 RPC 与 3 s 快照缓存测试",
    )
    await tester.test(
        _test_converter_roundtrip_preserves_snapshot_and_legacy_payload,
        "converter 双向快照序列化与旧格式数据兼容测试",
    )
    await tester.test(_test_server_api_union_rpcs_end_to_end, "3 个新增 ServerAPI Union 接口端到端测试")
    return tester
