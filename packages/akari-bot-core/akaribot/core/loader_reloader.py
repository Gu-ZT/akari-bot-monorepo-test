"""模块全域加载与卸载、配置字段同步与事务化热重载状态机。"""

from __future__ import annotations

import asyncio
import importlib
import sys
from typing import Any

from akaribot.core.config import CFGManager
from akaribot.core.constants import lang_list
from akaribot.core.database.models import ModuleStatus
from akaribot.core.logger import Logger
from akaribot.core.module_runtime import ModuleRuntimeManager
from akaribot.core.scheduler import SchedulerLifecycle


def _loader_module():
    return sys.modules["akaribot.core.loader"]


def _jobqueue_server():
    from akaribot.core.queue.server import JobQueueServer

    return JobQueueServer


def _queue_drain_timeout():
    from akaribot.core.queue.base import QueueDrainTimeout

    return QueueDrainTimeout


def sync_config_fields(py_module: str) -> list[str]:
    """补充重载模块配置类中新增的带默认值字段，返回同步失败的错误信息列表。"""
    config_module_name = f"{py_module}.config"
    config_module = sys.modules.get(config_module_name)
    if config_module is None:
        return []

    errors = []
    for value in vars(config_module).values():
        fields = getattr(value, "__config_fields__", None)
        if not isinstance(fields, dict):
            continue
        for field_name, field in fields.items():
            try:
                if CFGManager.has(field_name, field["secret"], field["table_name"]):
                    continue
                default = field.get("default")
                if default is None:
                    errors.append(f"{config_module_name}.{field_name}: missing value requires pre-init generation")
                    continue
                CFGManager.edit_write(
                    field_name,
                    default,
                    field.get("cfg_type"),
                    field["secret"],
                    field["table_name"],
                )
            except Exception as e:
                errors.append(f"{config_module_name}.{field_name}: {e}")
    return errors


def reload_py_module(module_name: str, *, importlib_module: Any = importlib) -> int:
    """以全新命名空间重新导入目标 Python 包及其已加载子模块。"""
    module_names = [name for name in sys.modules if name == module_name or name.startswith(f"{module_name}.")]
    if module_name not in module_names:
        Logger.error(f"Cannot reload unknown Python module {module_name}.")
        return -999
    snapshot = {name: sys.modules[name] for name in module_names}
    try:
        Logger.info(f"Reloading {module_name} with a fresh module namespace ...")
        importlib_module.invalidate_caches()
        for name in module_names:
            sys.modules.pop(name, None)
        for name in module_names:
            importlib_module.import_module(name)
        loaded_module_names = [
            name for name in sys.modules if name == module_name or name.startswith(f"{module_name}.")
        ]
        Logger.success(f"Successfully reloaded {module_name}.")
        return len(loaded_module_names)
    except Exception:
        Logger.exception(f"Failed to reload {module_name}:")
        for name in list(sys.modules):
            if name == module_name or name.startswith(f"{module_name}."):
                sys.modules.pop(name, None)
        sys.modules.update(snapshot)
        return -999


async def load_module_impl(manager_cls: Any, module_name: str) -> bool:
    """在 Scheduler 维护窗口内持久化启用模块并同步计划任务与运行时。"""
    if module_name not in manager_cls.modules:
        return False
    module = manager_cls.modules[module_name]
    old_load = module._db_load
    async with SchedulerLifecycle.maintenance_window({module_name}):
        try:
            await ModuleStatus.set_module_loaded(module_name, True)
            module._db_load = True
            SchedulerLifecycle.reconcile_modules({module_name}, manager_cls.modules)
            ModuleRuntimeManager.activate(module_name)
        except BaseException:
            # Scheduler 注册异常或取消不得残留“数据库显示启用、实际无 Job”状态。
            try:
                await asyncio.shield(ModuleStatus.set_module_loaded(module_name, old_load))
                module._db_load = old_load
                SchedulerLifecycle.reconcile_modules({module_name}, manager_cls.modules)
                if old_load:
                    ModuleRuntimeManager.activate(module_name)
                else:
                    await ModuleRuntimeManager.suspend(module_name)
            except Exception:
                Logger.exception(f"Failed to restore module load state for {module_name}:")
            raise
    return True


async def unload_module_impl(manager_cls: Any, module_name: str) -> bool:
    """在队列与 Scheduler 维护窗口内持久化停用模块并暂停其运行时。"""
    if module_name not in manager_cls.modules:
        return False
    queue_drain_timeout = _queue_drain_timeout()

    module = manager_cls.modules[module_name]
    old_load = module._db_load
    # 与 reload 保持相同顺序，先处理完 Queue 处理器中的任务，再进入 Scheduler 维护。
    # 非排他 Queue 窗口仍允许轮询器接收模块清理产生的响应。
    try:
        async with _jobqueue_server().maintenance_window(exclusive=False):
            async with SchedulerLifecycle.maintenance_window({module_name}):
                try:
                    await ModuleStatus.set_module_loaded(module_name, False)
                    module._db_load = False
                    SchedulerLifecycle.reconcile_modules({module_name}, manager_cls.modules)
                    await ModuleRuntimeManager.suspend(module_name)
                except BaseException:
                    try:
                        await asyncio.shield(ModuleStatus.set_module_loaded(module_name, old_load))
                        module._db_load = old_load
                        SchedulerLifecycle.reconcile_modules({module_name}, manager_cls.modules)
                        if old_load:
                            ModuleRuntimeManager.activate(module_name)
                        else:
                            await ModuleRuntimeManager.suspend(module_name)
                    except Exception:
                        Logger.exception(f"Failed to restore module unload state for {module_name}:")
                    raise
    except queue_drain_timeout:
        Logger.warning(f"Skipped unloading {module_name}: JobQueue handlers are still running.")
        return False
    return True


async def reload_module_entry(manager_cls: Any, module_name: str) -> tuple[bool, int]:
    """在互斥锁、队列维护窗口与 Scheduler 维护窗口内触发模块热重载。"""
    # 此处不能等待另一个重载释放锁，双方会形成死锁。
    # 忙碌时直接失败，确保第二次请求不会修改模块注册表。
    if manager_cls._reload_lock.locked():
        Logger.warning(f"Another module reload is already in progress, skipped {module_name}.")
        return False, 0

    async with manager_cls._reload_lock:
        # 必须先处理完 Queue 处理器中的任务，再进入 Scheduler 维护。
        # 逆序执行会导致 `load`/`unload` 处理器阻塞在 Scheduler 锁上，与 `reload` 形成死锁。
        # Scheduler 窗口必须覆盖 `importlib.reload()`，避免旧函数通过 `__globals__` 读取正在更新的模块字典。
        queue_drain_timeout = _queue_drain_timeout()

        # 保持非排他窗口以停止接收新操作，同时允许轮询器继续接收响应、续租与执行模块清理 RPC。
        # 数据库替换会在内部再次嵌套排他窗口。
        try:
            async with _jobqueue_server().maintenance_window(exclusive=False):
                async with SchedulerLifecycle.maintenance_window():
                    return await manager_cls._reload_module(module_name)
        except queue_drain_timeout:
            Logger.warning(f"Skipped reloading {module_name}: JobQueue handlers are still running.")
            return False, 0


async def reload_module_impl(manager_cls: Any, module_name: str) -> tuple[bool, int]:
    """执行模块包闭包的事务化热重载，在提交边界之前支持完整回滚。"""
    loader_mod = _loader_module()
    py_module = manager_cls.return_py_module(module_name)
    reload_packages = manager_cls._reload_closure(py_module)
    reload_package_set = set(reload_packages)
    python_module_snapshot = {
        name: module
        for name, module in sys.modules.items()
        if any(name == package_name or name.startswith(f"{package_name}.") for package_name in reload_packages)
    }
    related_modules = manager_cls._module_names_for_py_modules(reload_package_set)
    locale_fingerprints = {
        package_name: manager_cls._locale_fingerprint(package_name) for package_name in reload_packages
    }
    changed_locale_packages = {
        package_name
        for package_name, fingerprint in locale_fingerprints.items()
        if manager_cls._locale_fingerprints.get(package_name, ()) != fingerprint
    }
    old_schema_fingerprints = {
        package_name: manager_cls._model_schema_fingerprint(package_name) for package_name in reload_packages
    }
    runtime_snapshot = ModuleRuntimeManager.prepare_reload(set(related_modules))
    runtime_names = set(related_modules)
    old_modules = {name: manager_cls.modules[name] for name in related_modules}
    old_origins = {name: manager_cls.modules_origin[name] for name in related_modules}
    old_deferred_bindings = manager_cls._deferred_bindings
    old_reload_package = manager_cls._reload_package
    status_names_to_replace = set(related_modules)
    statuses_replaced = False
    registrations_replaced = False
    committed = False
    count = -999
    old_statuses: dict[str, bool] = {}
    scheduler_names_to_replace = set(related_modules)
    old_schedules = SchedulerLifecycle.snapshot_modules(scheduler_names_to_replace)
    schedules_replaced = False

    def restore_registrations():
        for package_name in reversed(reload_packages):
            manager_cls._restore_module_registrations(package_name, old_modules, old_origins)
        # 恢复先前版本的注册记录后，必须重建订阅索引，否则原有订阅会全部失效。
        # 重建时 `staging` 尚未撤销，需要在 `abort_reload` 之后再次重建。
        manager_cls.refresh_modules_hooks()

    def restore_python_modules():
        for name in list(sys.modules):
            if any(name == package_name or name.startswith(f"{package_name}.") for package_name in reload_packages):
                sys.modules.pop(name, None)
        sys.modules.update(python_module_snapshot)

    async def restore_statuses():
        await ModuleStatus.filter(module_name__in=status_names_to_replace).delete()
        if old_statuses:
            await ModuleStatus.bulk_create(
                [ModuleStatus(module_name=name, load=load) for name, load in old_statuses.items()]
            )

    try:
        old_statuses = dict(
            await ModuleStatus.filter(module_name__in=related_modules).values_list("module_name", "load")
        )

        manager_cls._reload_package = py_module
        manager_cls._deferred_bindings = []
        manager_cls.remove_modules(related_modules)
        registrations_replaced = True
        count = 0
        for package_name in reload_packages:
            package_count = manager_cls.reload_py_module(package_name)
            if package_count < 0:
                count = -999
                break
            count += package_count
        if count <= 0:
            runtime_names.update(manager_cls._module_names_for_py_modules(reload_package_set))
            restore_python_modules()
            restore_registrations()
            await ModuleRuntimeManager.abort_reload(runtime_snapshot, runtime_names)
            manager_cls.refresh_modules_hooks()
            return False, count

        reloaded_modules = manager_cls._module_names_for_py_modules(reload_package_set)
        runtime_names.update(reloaded_modules)
        if not reloaded_modules:
            Logger.error(f"Reloaded Python packages {reload_packages}, but they did not register any modules.")
            restore_python_modules()
            restore_registrations()
            await ModuleRuntimeManager.abort_reload(runtime_snapshot, runtime_names)
            manager_cls.refresh_modules_hooks()
            return False, count

        config_errors = []
        for package_name in reload_packages:
            config_errors.extend(manager_cls._sync_config_fields(package_name))
        if config_errors:
            Logger.error(f"Failed to synchronize module configuration for {reload_packages}: {config_errors}")
            restore_python_modules()
            restore_registrations()
            await ModuleRuntimeManager.abort_reload(runtime_snapshot, runtime_names)
            manager_cls.refresh_modules_hooks()
            return False, count

        changed_schema_packages = [
            package_name
            for package_name in reload_packages
            if manager_cls._model_schema_fingerprint(package_name) != old_schema_fingerprints.get(package_name, ())
        ]
        if changed_schema_packages:
            Logger.error(
                f"Database model schema changed during reload for {changed_schema_packages}; "
                "restart and run database migration instead."
            )
            restore_python_modules()
            restore_registrations()
            await ModuleRuntimeManager.abort_reload(runtime_snapshot, runtime_names)
            manager_cls.refresh_modules_hooks()
            return False, count

        if manager_cls._deferred_bindings:
            missing_modules = sorted({name for name, _ in manager_cls._deferred_bindings})
            Logger.warning(
                f"Dropped deferred component bindings for modules not registered by "
                f"{reload_packages}: {missing_modules}"
            )

        manager_cls.refresh()
        new_statuses = {}
        for name in reloaded_modules:
            module = manager_cls.modules[name]
            load = old_statuses.get(name)
            if load is None:
                alias_first_words = {alias.split(maxsplit=1)[0] for alias in (module.alias or ())}
                old_name = next((alias for alias in alias_first_words if alias in old_statuses), None)
                load = old_statuses[old_name] if old_name else True
            new_statuses[name] = load
            module._db_load = bool(load and module.load)

        status_names_to_replace.update(reloaded_modules)
        scheduler_names_to_replace.update(reloaded_modules)
        # 在首个修改持久化状态的 `await` 之前设置该标记。
        # 避免协程在 `delete()` 提交后收到取消时，因未等到 `await` 返回而误判定为无需回滚。
        statuses_replaced = True
        await ModuleStatus.filter(module_name__in=status_names_to_replace).delete()
        if new_statuses:
            await ModuleStatus.bulk_create(
                [ModuleStatus(module_name=name, load=load) for name, load in new_statuses.items()]
            )

        # Scheduler 当前处于维护窗口，新 Job 会在窗口结束后才开始触发。
        # 若数据库重载失败，可连同 `ModuleStatus` 与注册表一起恢复原有 Job。
        SchedulerLifecycle.reconcile_modules(scheduler_names_to_replace, manager_cls.modules)
        schedules_replaced = True

        # 先构建可独立失败的数据库上下文，此时原有上下文与旧运行时仍保持可用。
        # 仅在全部校验成功后才执行不可逆的提交。
        prepared_db = await loader_mod.prepare_db_reload()
        if prepared_db is None:
            Logger.error(f"Reloaded Python module {py_module}, but failed to prepare its database models.")
            await restore_statuses()
            statuses_replaced = False
            restore_python_modules()
            restore_registrations()
            SchedulerLifecycle.restore_modules(old_schedules, scheduler_names_to_replace)
            schedules_replaced = False
            await ModuleRuntimeManager.abort_reload(runtime_snapshot, runtime_names)
            manager_cls.refresh_modules_hooks()
            return False, count

        active_modules = {
            name
            for name in runtime_names
            if name in manager_cls.modules and manager_cls.modules[name]._db_load and manager_cls.modules[name].load
        }
        # `commit_reload` 是版本切换的不可逆边界，取消仅可中断构建阶段。
        # 运行时已切换且旧版本已停止后，必须保持注册表和数据库现状。
        commit_task = asyncio.create_task(
            ModuleRuntimeManager.commit_reload(
                runtime_snapshot,
                runtime_names,
                active_modules,
                set(manager_cls.modules),
            ),
            name=f"module-reload-runtime-commit:{py_module}",
        )
        reload_cancelled = False
        try:
            await asyncio.shield(commit_task)
        except asyncio.CancelledError:
            reload_cancelled = True
            try:
                await commit_task
            except BaseException:
                await loader_mod.close_prepared_db_reload(prepared_db)
                raise
        try:
            # 旧运行时已停止，此时短时间排他占用 Queue 轮询并切换数据库上下文。
            # 避免轮询器在旧连接关闭过程中继续发出查询。
            loader_mod.activate_db_reload(prepared_db)
            async with _jobqueue_server().maintenance_window(exclusive=True):
                close_task = asyncio.create_task(
                    loader_mod.close_previous_db_context(prepared_db),
                    name=f"module-reload-close-previous-db:{py_module}",
                )
                try:
                    await asyncio.shield(close_task)
                except asyncio.CancelledError:
                    reload_cancelled = True
                    await close_task
        except BaseException:
            await loader_mod.close_prepared_db_reload(prepared_db)
            raise
        committed = True
        if reload_cancelled:
            raise asyncio.CancelledError()
        if changed_locale_packages:
            try:
                locale_errors = loader_mod.build_locale_snapshot(
                    list(lang_list.keys()), loader_mod.collect_locale_paths(), "akari-bot"
                )
                if locale_errors:
                    Logger.warning(
                        f"Failed to rebuild locale snapshot after reloading {reload_packages}: {locale_errors}"
                    )
                else:
                    for package_name in changed_locale_packages:
                        manager_cls._locale_fingerprints[package_name] = locale_fingerprints[package_name]
            except Exception:
                Logger.exception(f"Failed to rebuild locale snapshot after reloading {py_module}:")
        return True, count
    except asyncio.CancelledError:
        # 队列操作超时或 Server 关闭均会取消热重载，取消异常必须继续向上抛出。
        # 在向上传播之前，必须先恢复已修改的持久化状态与内存注册表。
        if not committed:
            if statuses_replaced:
                try:
                    await asyncio.shield(restore_statuses())
                except Exception:
                    Logger.exception(f"Failed to restore ModuleStatus rows for cancelled reload of {py_module}:")
            runtime_names.update(manager_cls._module_names_for_py_modules(reload_package_set))
            restore_python_modules()
            if registrations_replaced:
                restore_registrations()
            if schedules_replaced:
                SchedulerLifecycle.restore_modules(old_schedules, scheduler_names_to_replace)
            await ModuleRuntimeManager.abort_reload(runtime_snapshot, runtime_names)
            manager_cls.refresh_modules_hooks()
        raise
    except Exception:
        Logger.exception(f"Failed to reload module package {py_module}:")
        if not committed:
            runtime_names.update(manager_cls._module_names_for_py_modules(reload_package_set))
            if statuses_replaced:
                try:
                    await restore_statuses()
                except Exception:
                    Logger.exception(f"Failed to restore ModuleStatus rows for {py_module}:")
            if registrations_replaced:
                restore_python_modules()
                restore_registrations()
            if schedules_replaced:
                SchedulerLifecycle.restore_modules(old_schedules, scheduler_names_to_replace)
            await ModuleRuntimeManager.abort_reload(runtime_snapshot, runtime_names)
            manager_cls.refresh_modules_hooks()
            return False, count
        Logger.exception(f"Reload for {py_module} committed, but post-commit work failed:")
        return True, count
    finally:
        manager_cls._deferred_bindings = old_deferred_bindings
        manager_cls._reload_package = old_reload_package
