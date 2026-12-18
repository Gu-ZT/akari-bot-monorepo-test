"""core.runtime 容器、跨事件循环同步原语与拆分后数据库模型单元测试。"""

import asyncio
import uuid

from tortoise import Tortoise

import akaribot.core.database as database_module
from akaribot.core.database import get_model_names
from akaribot.core.database.models import JobQueuesTable
from akaribot.core.database.union_cache import _union_mutation_lock
from akaribot.core.loader import ModulesManager
from akaribot.core.runtime import CoreRuntime, LoopLocalEvent, LoopLocalLock, use_runtime
from akaribot.core.scheduler import SchedulerLifecycle
from akaribot.testing import Tester, func_case


def _exercise_lock_across_two_loops(lock: LoopLocalLock) -> bool:
    async def run_once() -> bool:
        order: list[str] = []

        async def worker(tag: str, delay: float) -> None:
            async with lock:
                order.append(f"enter:{tag}")
                if not lock.locked():
                    order.append(f"unlocked:{tag}")
                await asyncio.sleep(delay)
                order.append(f"exit:{tag}")

        await asyncio.gather(worker("a", 0.01), worker("b", 0.0))
        return order == ["enter:a", "exit:a", "enter:b", "exit:b"]

    return asyncio.run(run_once()) and asyncio.run(run_once()) and not lock.locked()


def _exercise_event_across_two_loops(event: LoopLocalEvent) -> bool:
    async def run_waiter() -> bool:
        event.clear()

        async def setter() -> None:
            await asyncio.sleep(0.005)
            event.set()

        task = asyncio.create_task(setter())
        await asyncio.wait_for(event.wait(), timeout=1.0)
        await task
        return event.is_set()

    if not asyncio.run(run_waiter()):
        return False

    # 跨事件循环保留已触发状态，新循环中的 wait() 立即返回。
    async def run_preset() -> bool:
        await asyncio.wait_for(event.wait(), timeout=1.0)
        event.clear()
        return not event.is_set()

    return asyncio.run(run_preset()) and asyncio.run(run_waiter())


async def _test_loop_local_lock_across_event_loops():
    lock = LoopLocalLock()
    if not await asyncio.to_thread(_exercise_lock_across_two_loops, lock):
        return False

    # 核心子系统的全局互斥锁均已切换为跨事件循环实现。
    core_locks = (
        database_module._reload_lock,
        _union_mutation_lock,
        ModulesManager._reload_lock,
        SchedulerLifecycle._launch_lock,
        SchedulerLifecycle._maintenance_lock,
    )
    if not all(isinstance(item, LoopLocalLock) for item in core_locks):
        return False
    for item in core_locks:
        if not await asyncio.to_thread(_exercise_lock_across_two_loops, item):
            return False
    return True


async def _test_loop_local_event_across_event_loops():
    event = LoopLocalEvent()
    return await asyncio.to_thread(_exercise_event_across_two_loops, event)


def _test_core_runtime_isolation_and_reset():
    default_runtime = CoreRuntime.default()
    if CoreRuntime.current() is not default_runtime:
        return False

    isolated = CoreRuntime(name="isolated")
    reset_called = []

    def on_reset() -> None:
        reset_called.append("reset")

    isolated.register_reset_hook(on_reset)
    with use_runtime(isolated) as active:
        if active is not isolated or CoreRuntime.current() is not isolated:
            return False
        isolated.state["probe"] = 42
        lock_a = isolated.get_lock("sync")
        lock_b = isolated.get_lock("sync")
        event_a = isolated.get_event("ready")
        event_b = isolated.get_event("ready")
        if lock_a is not lock_b or event_a is not event_b:
            return False
        if "probe" in default_runtime.state:
            return False
        isolated.reset_all()
        if isolated.state or isolated.get_lock("sync") is lock_a or isolated.get_event("ready") is event_a:
            return False

    return CoreRuntime.current() is default_runtime and reset_called == ["reset"]


def _test_split_database_models_discovery():
    expected_tables = {
        "sender_union_bind",
        "target_union_bind",
        "sender_union_info",
        "target_union_info",
        "stored_data",
        "analytics_data",
        "module_status",
        "database_version",
        "unfriendly_actions",
        "job_queues",
        "job_queue_peers",
        "malicious_login",
        "schema_migrations",
    }
    discovered = set(get_model_names(["akaribot.core.database.models"]))
    registered = {model._meta.db_table for model in Tortoise.apps["models"].values()}
    return expected_tables.issubset(discovered) and expected_tables.issubset(registered)


async def _test_job_queues_claim_batch_atomicity():
    peer_tag = f"test-claim-batch-{uuid.uuid4().hex[:8]}"
    task_ids = [uuid.uuid4() for _ in range(12)]
    anon_ids = [uuid.uuid4() for _ in range(4)]
    all_ids = [*task_ids, *anon_ids]
    try:
        await JobQueuesTable.bulk_create(
            [
                JobQueuesTable(
                    task_id=task_id,
                    target_peer=peer_tag,
                    action="probe",
                    args={"index": index},
                    status="pending",
                )
                for index, task_id in enumerate(all_ids)
            ]
        )

        # 空集合直接返回空列表。
        if await JobQueuesTable.claim_batch([], f"{peer_tag}-a") != []:
            return False

        # 2 个节点并发认领同一批候选任务时，双方结果互不相交且合计覆盖全部候选任务。
        claimed_a, claimed_b = await asyncio.gather(
            JobQueuesTable.claim_batch(task_ids, f"{peer_tag}-a", lease_seconds=30),
            JobQueuesTable.claim_batch(task_ids, f"{peer_tag}-b", lease_seconds=30),
        )
        ids_a = {row.task_id for row in claimed_a}
        ids_b = {row.task_id for row in claimed_b}
        if not ids_a.isdisjoint(ids_b) or (ids_a | ids_b) != set(task_ids):
            return False
        if any(row.status != "processing" or row.claimed_by != f"{peer_tag}-a" for row in claimed_a):
            return False
        if any(row.status != "processing" or row.claimed_by != f"{peer_tag}-b" for row in claimed_b):
            return False

        # 已认领的任务不会由第 3 个节点再次认领。
        if await JobQueuesTable.claim_batch(task_ids, f"{peer_tag}-c") != []:
            return False

        # 未提供 peer_id 时同样并发安全，并保持 claimed_by 为 None。
        anon_a, anon_b = await asyncio.gather(
            JobQueuesTable.claim_batch(anon_ids, None),
            JobQueuesTable.claim_batch(anon_ids, None),
        )
        anon_ids_a = {row.task_id for row in anon_a}
        anon_ids_b = {row.task_id for row in anon_b}
        if not anon_ids_a.isdisjoint(anon_ids_b) or (anon_ids_a | anon_ids_b) != set(anon_ids):
            return False
        if any(row.status != "processing" or row.claimed_by is not None for row in (*anon_a, *anon_b)):
            return False
        return True
    finally:
        await JobQueuesTable.filter(task_id__in=all_ids).delete()


@func_case
async def test_runtime_container(tester: Tester):
    """core.runtime 与数据库模型拆分测试"""
    await tester.test(_test_loop_local_lock_across_event_loops, "LoopLocalLock 跨事件循环互斥测试")
    await tester.test(_test_loop_local_event_across_event_loops, "LoopLocalEvent 跨事件循环唤醒测试")
    await tester.test(_test_core_runtime_isolation_and_reset, "CoreRuntime 上下文隔离与重置测试")
    await tester.test(_test_split_database_models_discovery, "拆分后数据库模型完整发现测试")
    await tester.test(_test_job_queues_claim_batch_atomicity, "JobQueuesTable.claim_batch 并发原子认领测试")
    return tester
