"""平台原生权限组服务器队列转发测试。"""

from unittest.mock import patch

from akaribot.core.builtins.session.info import SessionInfo
from akaribot.core.queue.contracts import PlatformAPI
from akaribot.core.queue.peer import ServiceRoute
from akaribot.testing import Tester, func_case


async def _test_server_queue_forwarding():
    with patch("akaribot.core.builtins.session.info._current_client_peer_id", return_value=None):
        session = await SessionInfo.assign(
            target_id="Discord|Channel|123",
            target_from="Discord|Channel",
            client_name="Discord",
        )
    captured = []

    class Peer:
        @staticmethod
        async def call(target, method, payload, timeout=None):
            captured.append((target, method, payload, True))
            return None

        @staticmethod
        async def submit(target, method, payload, timeout=None):
            captured.append((target, method, payload, False))
            return "task-id"

    grant = await PlatformAPI.grant_permission_group.using(Peer)(
        session, ["Discord|Client|1", "Discord|Client|2"], ["10", "20"], "test"
    )
    revoke = await PlatformAPI.revoke_permission_group.using(Peer).submit(session, "Discord|Client|1", "10")
    grant_args = PlatformAPI.grant_permission_group.decode_arguments(captured[0][2]).arguments
    return (
        grant is None
        and revoke == "task-id"
        and captured[0][0:2]
        == (
            ServiceRoute(service="Discord", routing_key=session.target_id, role="client"),
            PlatformAPI.grant_permission_group.name,
        )
        and captured[0][3] is True
        and grant_args["user_id"] == ["Discord|Client|1", "Discord|Client|2"]
        and grant_args["permission_group_id"] == ["10", "20"]
        and grant_args["reason"] == "test"
        and grant_args["session_info"].support_permission_group is False
        and captured[1][0:2]
        == (
            ServiceRoute(service="Discord", routing_key=session.target_id, role="client"),
            PlatformAPI.revoke_permission_group.name,
        )
        and captured[1][3] is False
    )


@func_case
async def test_permission_groups(tester: Tester):
    """平台原生权限组的队列转发测试。"""
    await tester.test(_test_server_queue_forwarding, "权限组服务器队列转发测试")
    return tester
