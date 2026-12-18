"""core.utils.container 的 TokenBucket 与 ExpiringTempDict 纯函数单元测试。"""

import asyncio
import time
from unittest.mock import patch

from akaribot.testing import func_case, Tester
from akaribot.core.utils.container import TokenBucket, ExpiringTempDict


def _test_token_bucket_basic():
    try:
        bucket = TokenBucket(capacity=10, refill_interval=10)
        if bucket.capacity != 10:
            return False
        if abs(bucket.peek() - 10.0) > 0.1:
            return False
        if bucket.consume(5) is not True:
            return False
        if abs(bucket.peek() - 5.0) > 0.1:
            return False
        if bucket.consume(6) is not False:
            return False
        if bucket.consume(5) is not True:
            return False
        if abs(bucket.peek() - 0.0) > 0.1:
            return False
        if bucket.consume(1) is not False:
            return False
        return True
    except Exception:
        return False


def _test_token_bucket_refill():
    try:
        bucket = TokenBucket(capacity=10, refill_interval=10)
        bucket.consume(10)
        bucket.refill(5)
        if abs(bucket.peek() - 5.0) > 0.1:
            return False
        bucket.refill(100)
        if abs(bucket.peek() - 10.0) > 0.1:
            return False
        return True
    except Exception:
        return False


def _test_token_bucket_wait_time():
    try:
        bucket = TokenBucket(capacity=10, refill_interval=10)
        if bucket.wait_time(5) != 0.0:
            return False
        bucket.consume(10)
        if bucket.wait_time(1) <= 0:
            return False
        return True
    except Exception:
        return False


def _test_token_bucket_bool():
    try:
        clock = iter([100.0, 100.0, 100.0, 100.000001, 101.0])
        with patch("akaribot.core.utils.container.time.time", side_effect=lambda: next(clock)):
            bucket = TokenBucket(capacity=10, refill_interval=10)
            if bool(bucket) is not True:
                return False
            bucket.consume(10)
            if bool(bucket) is not False:
                return False
            if bool(bucket) is not True:
                return False
        return True
    except Exception:
        return False


def _test_expiring_dict_basic():
    try:
        d = ExpiringTempDict(exp=3600)
        d["key1"] = "value1"
        if d["key1"] != "value1":
            return False
        d["key1"] = "value2"
        if d["key1"] != "value2":
            return False
        if "key1" not in d:
            return False
        if "key2" in d:
            return False
        del d["key1"]
        if "key1" in d:
            return False
        d["a"] = 1
        d["b"] = 2
        if len(d) != 2:
            return False
        return True
    except Exception:
        return False


def _test_expiring_dict_expiry():
    try:
        d = ExpiringTempDict(exp=0, ts=time.time() - 10)
        if d.is_expired() is not True:
            return False
        d2 = ExpiringTempDict(exp=3600)
        if d2.is_expired() is not False:
            return False
        return True
    except Exception:
        return False


def _test_expiring_dict_nested():
    try:
        d = ExpiringTempDict(exp=3600)
        nested = d["sub"]
        if not isinstance(nested, ExpiringTempDict):
            return False
        d["sub"]["key"] = "value"
        if d["sub"]["key"] != "value":
            return False
        return True
    except Exception:
        return False


def _test_expiring_dict_serialization():
    try:
        d = ExpiringTempDict(exp=3600)
        d["key"] = "value"
        d["nested"] = ExpiringTempDict(exp=3600)
        d["nested"]["inner"] = 42
        data = d.to_dict()
        if data["key"] != "value":
            return False
        if "_ts" not in data:
            return False
        if "_exp" not in data:
            return False
        d2 = ExpiringTempDict.from_dict(data)
        if d2["key"] != "value":
            return False
        return True
    except Exception:
        return False


def _test_expiring_dict_reclaims_nonempty_expired_leaves():
    now = time.time()
    root = ExpiringTempDict(exp=86400, ts=now - 10, root=True)
    for index in range(100):
        root[f"leaf-{index}"] = ExpiringTempDict(
            exp=60,
            ts=now - 120,
            data={"notified": False, "index": index},
            root=False,
        )
    root["live"] = ExpiringTempDict(exp=60, ts=now - 10, data={"notified": True}, root=False)
    root.clear_expired(now=now)
    return len(root) == 1 and "live" in root and root["live"]["notified"] is True


def _test_expiring_dict_reclaims_subtrees_after_root_ttl():
    now = time.time()
    # 根容器已超过 24 小时有效期，仍必须继续递归清理全部过期子节点。
    root = ExpiringTempDict(exp=86400, ts=now - 200000.0, root=True)
    for index in range(100):
        root[f"expired-{index}"] = ExpiringTempDict(exp=10, ts=now - 1000.0, root=False)
    root["live"] = ExpiringTempDict(exp=60, ts=now - 5, data={"ok": True}, root=False)
    root.clear_expired(now=now)
    return len(root) == 1 and "live" in root and root["live"]["ok"] is True


def _test_expiring_dict_nested_preserves_live_grandchild():
    now = time.time()
    root = ExpiringTempDict(exp=86400, ts=now - 100000.0, root=True)
    mid = ExpiringTempDict(exp=86400, ts=now - 100000.0, root=False)
    mid["expired"] = ExpiringTempDict(exp=10, ts=now - 100000.0, data={"x": 1}, root=False)
    mid["live"] = ExpiringTempDict(exp=60, ts=now - 10, data={"x": 2}, root=False)
    root["channel"] = mid

    root.clear_expired(now=now)
    if "channel" not in root or "expired" in mid.data or "live" not in mid.data:
        return False

    # 最后一个活跃叶子过期后，空中间层容器也随之回收。
    root.clear_expired(now=now + 120)
    return len(root) == 0


async def _test_expiring_dict_clear_all_concurrent_event_loop():
    now = time.time()
    root = ExpiringTempDict(exp=86400, ts=now - 90000, root=True)
    for index in range(600):
        root[f"old-{index}"] = ExpiringTempDict(exp=1, ts=now - 100, data={"v": index}, root=False)

    async def writer():
        for index in range(50):
            root[f"fresh-{index}"] = ExpiringTempDict(exp=3600, ts=now, data={"v": index}, root=False)
            await asyncio.sleep(0)

    await asyncio.gather(ExpiringTempDict.clear_all(now=now), writer())
    return all(f"old-{i}" not in root.data for i in range(600)) and all(f"fresh-{i}" in root.data for i in range(50))


@func_case
async def test_container(tester: Tester):
    """core.utils.container 的 TokenBucket 与 ExpiringTempDict 测试"""
    await tester.test(_test_token_bucket_basic, "TokenBucket 基本测试")
    await tester.test(_test_token_bucket_refill, "TokenBucket 补充测试")
    await tester.test(_test_token_bucket_wait_time, "TokenBucket 等待时间测试")
    await tester.test(_test_token_bucket_bool, "TokenBucket bool 测试")

    await tester.test(_test_expiring_dict_basic, "ExpiringTempDict 基本 CRUD 测试")
    await tester.test(_test_expiring_dict_expiry, "ExpiringTempDict 过期测试")
    await tester.test(_test_expiring_dict_nested, "ExpiringTempDict 嵌套测试")
    await tester.test(_test_expiring_dict_serialization, "ExpiringTempDict 序列化测试")
    await tester.test(_test_expiring_dict_reclaims_nonempty_expired_leaves, "非空过期叶容器回收测试")
    await tester.test(_test_expiring_dict_reclaims_subtrees_after_root_ttl, "根容器超时后子树仍完整回收测试")
    await tester.test(_test_expiring_dict_nested_preserves_live_grandchild, "多层嵌套保留活跃叶子并回收空中间层测试")
    await tester.test(_test_expiring_dict_clear_all_concurrent_event_loop, "clear_all 并发读写安全测试")

    return tester
