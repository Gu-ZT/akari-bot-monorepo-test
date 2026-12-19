"""运行中进程的模块包热安装、单向卸载与数据库上下文切换。"""

from __future__ import annotations

import asyncio
import re
import sys
import traceback
from typing import Any

from akaribot.core.config import CFGManager
from akaribot.core.constants import PrivateData, lang_list
from akaribot.core.database import PreparedDatabaseReload
from akaribot.core.database.models import ModuleStatus
from akaribot.core.logger import Logger
from akaribot.core.module_runtime import ModuleRuntimeManager
from akaribot.core.registry import PackageEntry, PackageRegistry
from akaribot.core.scheduler import SchedulerLifecycle


def _loader_module():
    return sys.modules["akaribot.core.loader"]


def _jobqueue_server():
    from akaribot.core.queue.server import JobQueueServer

    return JobQueueServer


async def load_modules_impl(manager_cls: Any) -> None:
    """按依赖拓扑序导入全部已发现模块包、同步状态表并写入加载缓存。"""
    loader_mod = _loader_module()
    err_prompt = []

    Logger.info("Attempting to load modules...")

    # 不兼容 core API 或依赖不满足的包均由 `akaribot.core.registry.PackageRegistry.discover` 剔除。
    # 依赖这些包的成员也会一并排除，避免在导入时向索引写入无效模块。

    # 按声明依赖的拓扑序导入，使被依赖的包先完成注册，便于依赖方在导入阶段调用其公开接口。
    for entry in PackageRegistry.load_order():
        if entry.kind != "module":
            continue
        module_py_name = entry.import_path
        old_module_names = manager_cls._module_names_for_py_module(module_py_name)
        old_modules = {name: manager_cls.modules[name] for name in old_module_names}
        old_origins = {name: manager_cls.modules_origin[name] for name in old_module_names}
        try:
            Logger.debug(f"Loading {module_py_name}...")

            loader_mod.importlib.import_module(module_py_name)
            Logger.debug(f"Successfully loaded {module_py_name}!")

            config_module_name = f"{module_py_name}.config"
            try:
                loader_mod.importlib.import_module(config_module_name)
                Logger.debug(f"Successfully loaded {module_py_name}'s config definition!")
            except ModuleNotFoundError as e:
                # 仅忽略配置模块本身不存在的情况。
                # 配置文件内部缺少依赖同样会抛出 `ModuleNotFoundError`，必须向上抛出以避免模块处于部分加载状态。
                if e.name != config_module_name:
                    raise
                Logger.debug(f"Module {module_py_name}'s config definition not found, skipped.")

        except Exception:
            # `module()` 与各组件装饰器均在导入阶段注册。
            # 导入中途抛出异常时必须撤销该包本轮产生的注册，避免异常模块仍接收命令。
            manager_cls._restore_module_registrations(module_py_name, old_modules, old_origins)
            errmsg = f"Failed to load {module_py_name}: \n{traceback.format_exc()}"
            Logger.error(errmsg)
            err_prompt.append(errmsg)

    manager_cls.refresh_modules_aliases()
    module_names = list(manager_cls.modules.keys())
    module_aliases = {
        module_name: manager_cls.get_module_and_alias_first_words(module_name) for module_name in module_names
    }
    await ModuleStatus.init_modules(module_names, module_aliases)
    # 一次性查询全部模块状态，避免逐模块查询产生 N 次数据库往返，在模块较多或主数据库位于远端时降低延迟。
    module_status = dict(await ModuleStatus.all().values_list("module_name", "load"))
    for module_name, module in manager_cls.modules.items():
        if (module_name in module_status and not module_status[module_name]) or not module.load:
            module._db_load = False
        if module._db_load:
            ModuleRuntimeManager.activate(module_name)
        else:
            await ModuleRuntimeManager.suspend(module_name)

    Logger.success("All modules loaded.")

    PrivateData.ensure()
    loader_cache = PrivateData.path / ".cache_loader"
    with open(loader_cache, "w", encoding="utf-8") as open_loader_cache:
        if err_prompt:
            cleaned = re.sub(r"  File \"<frozen importlib.*?>\", .*?\n", "", "\n".join(err_prompt))
            open_loader_cache.write(cleaned)
        else:
            open_loader_cache.write("")
        # 将不兼容包的拒绝原因与加载失败记录一并写入，供启动提示与 `~module list` 展示。
        for line in PackageRegistry.report_lines():
            open_loader_cache.write(f"\n{line}")

    manager_cls.refresh()
    for module_name in manager_cls.modules:
        py_module = manager_cls.return_py_module(module_name)
        if py_module:
            manager_cls._locale_fingerprints.setdefault(py_module, manager_cls._locale_fingerprint(py_module))


def snapshot_package_index() -> dict[str, object]:
    """保存发现层缓存的当前快照，供热安装失败时恢复。"""
    # `PackageRegistry` 仅提供重建缓存的入口，因此需要先保存快照以便失败回滚。
    # 若安装失败后索引仍残留该包，下次重新挂载数据库会尝试导入已卸载的模型模块。
    return {
        "_entries": dict(PackageRegistry._entries),
        "_by_import_path": dict(PackageRegistry._by_import_path),
        "_incompatible": dict(PackageRegistry._incompatible),
        "_api_refused": dict(PackageRegistry._api_refused),
        "_dependency_rejected": dict(PackageRegistry._dependency_rejected),
    }


def restore_package_index(snapshot: dict[str, object]) -> None:
    """将发现层缓存恢复至指定快照。"""
    for name, value in snapshot.items():
        setattr(PackageRegistry, name, value)


def forget_package(entry: PackageEntry) -> None:
    """将指定模块包条目直接移出发现层缓存。"""
    # 卸载 RPC 先于 `uv pip uninstall` 执行，重新运行 `discover()` 仍会发现该包，因此直接更新索引缓存。
    PackageRegistry._entries.pop(f"{entry.kind}:{entry.name}", None)
    indexed = PackageRegistry._by_import_path.get(entry.import_path)
    if indexed is not None and indexed.kind == entry.kind and indexed.name == entry.name:
        PackageRegistry._by_import_path.pop(entry.import_path, None)


def reload_config_view() -> None:
    """重新枚举配置目录以发现新增模块包的配置文件。"""
    # 只读进程仅识别启动时列出的文件，新配置表必须通过 `load()` 重新枚举才会出现。
    # 此处失败仅记录日志，导入阶段读取新配置项时会触发只读检查并抛出异常。
    try:
        CFGManager.load()
    except Exception:
        Logger.exception("Failed to reload the config directory before installing a package.")


def rebuild_locale_snapshot(py_module: str) -> None:
    """重新构建语言快照以纳入新增或移除模块包的文案。"""
    loader_mod = _loader_module()
    try:
        locale_errors = loader_mod.build_locale_snapshot(
            list(lang_list.keys()), loader_mod.collect_locale_paths(), "akari-bot"
        )
    except Exception:
        Logger.exception(f"Failed to rebuild the locale snapshot for {py_module}:")
        return
    if locale_errors:
        Logger.warning(f"Failed to rebuild the locale snapshot for {py_module}: {locale_errors}")


async def swap_package_database(py_module: str, note: str) -> PreparedDatabaseReload | None:
    """在排他队列窗口中切换数据库上下文并关闭旧上下文。"""
    # 旧连接关闭期间不得允许轮询器发出查询，因此与 reload 的切换路径一致地嵌套排他窗口。
    # `note` 仅用于日志措辞，标识新上下文纳入还是移除该包的模型。
    loader_mod = _loader_module()
    prepared_db = await loader_mod.prepare_db_reload()
    if prepared_db is None:
        Logger.error(f"Failed to prepare a database context {note} {py_module}.")
        return None
    loader_mod.activate_db_reload(prepared_db)
    async with _jobqueue_server().maintenance_window(exclusive=True):
        close_task = asyncio.create_task(
            loader_mod.close_previous_db_context(prepared_db),
            name=f"package-change-close-previous-db:{py_module}",
        )
        try:
            await asyncio.shield(close_task)
        except asyncio.CancelledError:
            await close_task
            raise
    return prepared_db


async def install_package_entry(manager_cls: Any, entry: PackageEntry) -> bool:
    """在互斥锁与维护窗口内触发模块包热安装。"""
    py_module = entry.import_path
    if entry.kind != "module":
        Logger.error(f"{py_module} is not a module package; only module packages can be hot installed.")
        return False
    if manager_cls._module_names_for_py_module(py_module):
        Logger.warning(f"{py_module} is already registered; use the module reload action to replace its code.")
        return False
    # 采用与 `reload_module` 相同的策略，忙碌时直接返回 `False`，避免等待锁的时间计入 RPC 超时。
    if manager_cls._reload_lock.locked():
        Logger.warning(f"Another module reload or package change is in progress, skipped installing {py_module}.")
        return False

    async with manager_cls._reload_lock:
        # 先处理完 Queue 处理器中的任务，再进入 Scheduler 维护。数据库替换会在内部再次嵌套排他窗口。
        async with _jobqueue_server().maintenance_window(exclusive=False):
            async with SchedulerLifecycle.maintenance_window():
                return await manager_cls._install_package(entry)


async def install_package_impl(manager_cls: Any, entry: PackageEntry) -> bool:
    """执行已安装模块包的首次热加载与失败回滚。"""
    loader_mod = _loader_module()
    py_module = entry.import_path
    index_snapshot = manager_cls._snapshot_package_index()
    python_module_snapshot = {
        name: module for name, module in sys.modules.items() if manager_cls._origin_belongs_to(name, py_module)
    }
    prepared_db = None
    new_names: list[str] = []
    statuses_created = False

    # 撤销本次导入的写入与索引，已切换的数据库上下文保持现状。
    async def rollback():
        for name in list(sys.modules):
            if manager_cls._origin_belongs_to(name, py_module):
                sys.modules.pop(name, None)
        sys.modules.update(python_module_snapshot)
        manager_cls._restore_module_registrations(py_module, {}, {})
        manager_cls._restore_package_index(index_snapshot)
        if statuses_created and new_names:
            try:
                await asyncio.shield(ModuleStatus.filter(module_name__in=new_names).delete())
            except Exception:
                Logger.exception(f"Failed to delete ModuleStatus rows created for {py_module}.")
        if new_names:
            SchedulerLifecycle.reconcile_modules(new_names, manager_cls.modules)
            for name in new_names:
                await ModuleRuntimeManager.suspend(name)
        if prepared_db is not None:
            # 数据库切换是本次安装不可逆的一步，此处仅清理未激活的上下文。
            await loader_mod.close_prepared_db_reload(prepared_db)
        manager_cls.refresh()

    # 新安装的 entry point 仅在重新发现后才会出现。
    # `requires_core_api` 与声明依赖的校验由 `discover()` 完成，被剔除的包在此按拒绝原因返回。
    loader_mod.importlib.invalidate_caches()
    PackageRegistry.discover(force=True)
    fresh = PackageRegistry.by_import_path(py_module)
    if fresh is None or fresh.kind != "module":
        reason = PackageRegistry.incompatible().get(entry.dist_name or entry.name)
        Logger.error(f"Refused to install {entry.dist_name or py_module}: {reason or 'not registered by discovery'}")
        manager_cls._restore_package_index(index_snapshot)
        return False
    entry = fresh

    # 新包的配置由 CLI 在可写子进程中补充，当前进程必须在导入之前重新读取配置目录。
    manager_cls._reload_config_view()

    try:
        loader_mod.importlib.import_module(py_module)
        new_names = manager_cls._module_names_for_py_module(py_module)
        if not new_names:
            raise RuntimeError(f"{py_module} imported but registered no module.")

        # `discover()` 已将新包并入索引，因此新上下文覆盖“现有 + 新包”的模型。
        prepared_db = await manager_cls._swap_package_database(py_module, "including")
        if prepared_db is None:
            raise RuntimeError(f"Failed to prepare a database context including {py_module}.")

        # `init_modules` 会按传入清单清理缺失记录，因此需要传入全部已注册模块名称。
        aliases = {name: manager_cls.get_module_and_alias_first_words(name) for name in new_names}
        await ModuleStatus.init_modules(list(manager_cls.modules), aliases)
        statuses_created = True
        statuses = dict(await ModuleStatus.filter(module_name__in=new_names).values_list("module_name", "load"))
        for name in new_names:
            module = manager_cls.modules[name]
            module._db_load = bool(module.load and statuses.get(name, True))

        manager_cls.refresh_modules_aliases()
        manager_cls.refresh()
        manager_cls.refresh_modules_hooks()
        manager_cls._rebuild_locale_snapshot(py_module)
        manager_cls._locale_fingerprints[py_module] = manager_cls._locale_fingerprint(py_module)
        SchedulerLifecycle.reconcile_modules(new_names, manager_cls.modules)
        for name in new_names:
            if manager_cls.modules[name]._db_load:
                ModuleRuntimeManager.activate(name)
            else:
                await ModuleRuntimeManager.suspend(name)
        Logger.success(f"Hot installed module package {py_module}: {', '.join(sorted(new_names))}.")
        return True
    except BaseException:
        await rollback()
        raise


async def remove_package_impl(manager_cls: Any, entry: PackageEntry) -> bool:
    """从运行中进程按单向流程卸载模块包并清理注册表、索引与数据库上下文。"""
    py_module = entry.import_path
    # 采用与 `reload_module` 相同的策略，忙碌时直接返回 `False`，避免等待锁的时间计入 RPC 超时。
    if manager_cls._reload_lock.locked():
        Logger.warning(f"Another module reload or package change is in progress, skipped removing {py_module}.")
        return False

    async with manager_cls._reload_lock:
        module_names = [
            name for name in manager_cls._module_names_for_py_module(py_module) if name in manager_cls.modules
        ]
        async with _jobqueue_server().maintenance_window(exclusive=False):
            async with SchedulerLifecycle.maintenance_window():
                for module_name in module_names:
                    try:
                        await manager_cls.unload_module(module_name)
                    except Exception:
                        # 卸载为单向操作，单个模块停用失败不应残留不完整状态，继续完成索引与上下文清理。
                        Logger.exception(f"Failed to unload {module_name} while removing {py_module}:")
                manager_cls.remove_modules(module_names)
                # 卸载 RPC 先于 `uv pip uninstall` 执行，重新运行 `discover()` 仍会发现该包。
                # 此处直接将该包移出发现层索引，确保重新挂载数据库时排除其模型。
                manager_cls._forget_package(entry)
                swapped_db = await manager_cls._swap_package_database(py_module, "without")
                for name in list(sys.modules):
                    if manager_cls._origin_belongs_to(name, py_module):
                        sys.modules.pop(name, None)
                manager_cls._locale_fingerprints.pop(py_module, None)
                manager_cls.refresh()
                manager_cls._rebuild_locale_snapshot(py_module)
                if module_names:
                    try:
                        # 与启动阶段 `init_modules` 对缺失模块的清理一致，残留的 `load=False` 会误停用重新安装后的模块。
                        await ModuleStatus.filter(module_name__in=module_names).delete()
                    except Exception:
                        Logger.exception(f"Failed to delete ModuleStatus rows of the removed package {py_module}.")
                Logger.success(f"Removed module package {py_module} from the running process.")
                return swapped_db is not None
