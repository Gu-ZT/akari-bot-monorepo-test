"""模块发现加载、组件注册表与生命周期协调入口。"""

import asyncio
import importlib
from typing import Callable

from akaribot.core.builtins.session.info import EventInfo
from akaribot.core.database import (
    PreparedDatabaseReload,
    activate_db_reload,
    close_prepared_db_reload,
    close_previous_db_context,
    prepare_db_reload,
)
from akaribot.core.database.models import register_module_alias_resolver
from akaribot.core.i18n import build_locale_snapshot, collect_locale_paths
from akaribot.core.logger import Logger
from akaribot.core.module_runtime import ModuleRuntimeManager
from akaribot.core.registry import PackageEntry, PackageRegistry
from akaribot.core.runtime import LoopLocalLock
from akaribot.core.types import Module
from akaribot.core.types.module.component_meta import (
    CommandMeta,
    EventMeta,
    HookMeta,
    RegexMeta,
    ScheduleMeta,
)
from akaribot.core.utils.platform_scope import platform_scope
from . import loader_depgraph, loader_installer, loader_reloader


async def load_modules():
    """按依赖拓扑序发现并加载全部已注册模块包。"""
    await loader_installer.load_modules_impl(ModulesManager)


class ModulesManager:
    """模块注册、加载和事件分发管理器。"""

    modules: dict[str, Module] = {}
    modules_aliases: dict[str, str] = {}
    # 按别名首词预建的索引，每组条目按别名长度降序排列。
    _alias_first_word_index: dict[str, tuple[tuple[str, list[str], str, str], ...]] = {}
    _alias_first_word_target: dict[str, str] = {}
    _alias_target_index: dict[str, tuple[str, ...]] = {}
    _alias_index_ref: dict[str, str] | None = None
    _alias_index_len: int = -1
    modules_hooks: dict[str, Callable] = {}
    modules_hook_modules: dict[str, str] = {}
    # 带名称的 Hook 与 parser Hook 统一建立订阅索引，复用共享的资格检查与版本控制机制。
    modules_hook_subscriptions: dict[str, list] = {}
    module_hook_subscriptions: dict[str, list] = {}
    # parser 入口订阅按 HookPoint 映射至已排序订阅列表，与带名称的 Hook 分开索引。
    parser_hook_subscriptions: dict = {}
    modules_events: dict[str, list[tuple[str, EventMeta]]] = {}
    modules_origin: dict[str, str] = {}
    _deferred_bindings = []
    _reload_lock = LoopLocalLock()
    _reload_package: str | None = None
    _locale_fingerprints: dict[str, tuple[tuple[str, str], ...]] = {}
    _dependency_graph: dict[str, set[str]] = {}
    # 记录已发出告警的“包对”，避免每次重建依赖图时重复提示同一处未声明依赖。
    _undeclared_dependency_warned: set[tuple[str, str]] = set()
    _return_cache = {}

    @classmethod
    def _locale_fingerprint(cls, py_module: str) -> tuple[tuple[str, str], ...]:
        return loader_depgraph.locale_fingerprint(py_module)

    @classmethod
    def _sync_config_fields(cls, py_module: str) -> list[str]:
        return loader_reloader.sync_config_fields(py_module)

    @classmethod
    def _stable_schema_value(cls, value):
        return loader_depgraph.stable_schema_value(value)

    @classmethod
    def _field_schema_fingerprint(cls, field_obj):
        return loader_depgraph.field_schema_fingerprint(field_obj)

    @classmethod
    def _model_schema_fingerprint(cls, py_module: str) -> tuple[tuple, ...]:
        return loader_depgraph.model_schema_fingerprint(py_module)

    @classmethod
    def add_module(cls, module: Module, py_module_name: str):
        """加入模块。"""
        if module.module_name not in cls.modules:
            cls.modules[module.module_name] = module
            cls.modules_origin[module.module_name] = py_module_name
            if cls._reload_package:
                deferred = []
                for deferred_module, meta in cls._deferred_bindings:
                    if deferred_module == module.module_name:
                        cls.bind_to_module(deferred_module, meta)
                    else:
                        deferred.append((deferred_module, meta))
                cls._deferred_bindings = deferred
        else:
            raise ValueError(f'Duplicate bind prefix "{module.module_name}"')

    @classmethod
    def remove_modules(cls, modules):
        """移除模块。"""
        for module in modules:
            if module in cls.modules:
                cls.modules.pop(module)
                cls.modules_origin.pop(module)
            else:
                raise ValueError(f'Module "{module}" is not exist.')

    @classmethod
    def _rebuild_alias_index(cls) -> None:
        aliases = cls.modules_aliases
        by_first_word: dict[str, list[tuple[str, list[str], str, str]]] = {}
        first_word_target: dict[str, str] = {}
        by_target: dict[str, list[str]] = {}
        for alias, target in aliases.items():
            alias_words = alias.split(" ")
            if not alias_words or not alias_words[0]:
                continue
            alias_first = alias_words[0]
            target_first = target.split(maxsplit=1)[0] if target else ""
            by_first_word.setdefault(alias_first, []).append((alias, alias_words, target, target_first))
            if alias_first not in first_word_target and target_first:
                first_word_target[alias_first] = target_first
            if target_first and alias_first != target_first:
                targets = by_target.setdefault(target_first, [])
                if alias_first not in targets:
                    targets.append(alias_first)
        cls._alias_first_word_index = {
            word: tuple(sorted(items, key=lambda item: -len(item[0]))) for word, items in by_first_word.items()
        }
        cls._alias_first_word_target = first_word_target
        cls._alias_target_index = {target: tuple(words) for target, words in by_target.items()}
        cls._alias_index_ref = aliases
        cls._alias_index_len = len(aliases)

    @classmethod
    def _ensure_alias_index(cls) -> None:
        # 测试可能直接替换或就地修改 modules_aliases，发现引用或长度变化时同步重建索引。
        if cls._alias_index_ref is not cls.modules_aliases or cls._alias_index_len != len(cls.modules_aliases):
            cls._rebuild_alias_index()

    @classmethod
    def get_aliases_for_first_word(cls, first_word: str) -> tuple[tuple[str, list[str], str, str], ...]:
        """按别名首词返回已按别名长度降序排列的别名项。"""
        cls._ensure_alias_index()
        return cls._alias_first_word_index.get(first_word, ())

    @classmethod
    def refresh_modules_aliases(cls):
        """刷新模块别名。"""
        cls.modules_aliases.clear()
        for m in cls.modules:
            module = cls.modules[m]
            if module.alias:
                cls.modules_aliases.update(module.alias)
        cls._rebuild_alias_index()

    @classmethod
    def get_module_and_alias_first_words(cls, module_or_alias: str) -> list[str]:
        """返回模块名称及其所有别名的首词。"""
        input_words = module_or_alias.split(maxsplit=1)
        if not input_words:
            return []

        cls._ensure_alias_index()
        first_word = input_words[0]
        module_name = first_word if first_word in cls.modules else cls._alias_first_word_target.get(first_word)
        if not module_name or module_name not in cls.modules:
            return []

        return [module_name, *cls._alias_target_index.get(module_name, ())]

    @classmethod
    def refresh_modules_hooks(cls):
        """刷新模块 Hook。"""
        from akaribot.core.builtins.parser.hooks import HookPoint, build_subscription

        cls.modules_hooks.clear()
        cls.modules_hook_modules.clear()
        cls.modules_hook_subscriptions.clear()
        cls.module_hook_subscriptions.clear()
        cls.parser_hook_subscriptions.clear()
        point_index: dict = {}
        for m in cls.modules:
            module = cls.modules[m]
            if not module.hooks_list:
                continue
            for index, hook in enumerate(module.hooks_list.set):
                if hook.point:
                    try:
                        point = HookPoint(hook.point)
                    except ValueError:
                        Logger.error(f"Module {module.module_name} registered unknown hook point: {hook.point}")
                        continue
                    point_index.setdefault(point, []).append(build_subscription(module.module_name, hook, index))
                    continue
                hook_name = module.module_name + (("." + hook.name) if hook.name else "")
                cls.modules_hooks.update({hook_name: hook.function})
                cls.modules_hook_modules[hook_name] = module.module_name
                subscription = build_subscription(module.module_name, hook, index)
                cls.modules_hook_subscriptions.setdefault(hook_name, []).append(subscription)
                cls.module_hook_subscriptions.setdefault(module.module_name, []).append(subscription)
        for point, subs in point_index.items():
            subs.sort(key=lambda s: (s.priority, s.module_name, s.subscription_id))
            cls.parser_hook_subscriptions[point] = subs
        for subs in cls.modules_hook_subscriptions.values():
            subs.sort(key=lambda s: (s.priority, s.module_name, s.subscription_id))
        for subs in cls.module_hook_subscriptions.values():
            subs.sort(key=lambda s: (s.priority, s.module_name, s.subscription_id))

    @classmethod
    def refresh_modules_events(cls):
        """刷新模块事件。"""
        cls.modules_events.clear()
        for module_name, module in cls.modules.items():
            for event in module.events_list.set:
                cls.modules_events.setdefault(event.name, []).append((module_name, event))

    @classmethod
    def refresh(cls):
        """刷新模块状态。"""
        cls.refresh_modules_aliases()
        cls.refresh_modules_hooks()
        cls.refresh_modules_events()
        cls._return_cache.clear()

    @classmethod
    async def dispatch_event(cls, event_info: EventInfo):
        """分发平台事件。"""
        if not isinstance(event_info, EventInfo):
            raise TypeError("event_info must be an EventInfo")

        target_from = event_info.target_from
        target_union_info = event_info.target_union_info
        available_modules = (
            cls.return_modules_list(
                target_from,
                event_info.client_name,
                platform_from=event_info.platform_from,
                platform_name=event_info.platform_name,
            )
            if target_from
            else cls.modules
        )
        handler_functions = []
        for module_name, event_meta in cls.modules_events.get(event_info.event_name, []):
            module = cls.modules.get(module_name)
            if not module or not module._db_load or module_name not in available_modules:
                continue
            if event_meta not in module.events_list.get(
                target_from, event_info.client_name, event_info.platform_from, event_info.platform_name
            ):
                continue
            if target_union_info and not module.base and module_name not in (target_union_info.modules or []):
                continue
            handler_functions.append((module_name, event_meta.function))
        if handler_functions:

            async def invoke(module_name: str, function: Callable, event_info: EventInfo):
                async with ModuleRuntimeManager.use(module_name):
                    return await function(event_info)

            # 逐处理器隔离异常，单个订阅失败时捕获并继续执行其余订阅。
            results = []
            for module_name, function in handler_functions:
                try:
                    results.append(await invoke(module_name, function, event_info))
                except asyncio.CancelledError:
                    raise
                except Exception:
                    Logger.exception(f"Event handler in module {module_name} failed for {event_info.event_name}.")
                    results.append(None)
            return results
        return []

    @classmethod
    def search_related_module(cls, module, include_self=True):
        """查找相关模块。"""
        if module in cls.modules_origin:
            modules = []
            py_module = cls.return_py_module(module)
            for m in cls.modules_origin:
                if cls._origin_belongs_to(cls.modules_origin[m], py_module):
                    modules.append(m)
            if not include_self:
                modules.remove(module)
            return modules
        raise ValueError(f'Could not find "{module}" in modules_origin dict')

    @staticmethod
    def _origin_belongs_to(origin: str, py_module: str) -> bool:
        return origin == py_module or origin.startswith(f"{py_module}.")

    @classmethod
    def _module_names_for_py_module(cls, py_module: str) -> list[str]:
        return [
            module_name
            for module_name, origin in cls.modules_origin.items()
            if cls._origin_belongs_to(origin, py_module)
        ]

    @classmethod
    def _restore_module_registrations(
        cls,
        py_module: str,
        modules: dict[str, Module],
        origins: dict[str, str],
    ):
        for module_name in cls._module_names_for_py_module(py_module):
            cls.modules.pop(module_name, None)
            cls.modules_origin.pop(module_name, None)
        cls.modules.update(modules)
        cls.modules_origin.update(origins)
        cls.refresh()

    @classmethod
    def return_py_module(cls, module):
        """获取模块所属的包导入路径。

        :param module: 模块注册名称。
        :return: 包导入路径。该模块未注册或所属包未知时为 ``None``。
        """
        origin = cls.modules_origin.get(module)
        if not origin:
            return None
        entry = PackageRegistry.by_import_path(origin)
        if entry is None or entry.kind != "module":
            return None
        return entry.import_path

    @classmethod
    def _import_roots(cls) -> set[str]:
        return PackageRegistry.import_roots("module")

    @classmethod
    def _namespace_prefix(cls, module_name: str) -> str | None:
        return loader_depgraph.namespace_prefix(module_name, cls._import_roots())

    @classmethod
    def _normalize_package_name(cls, module_name: str) -> str | None:
        return loader_depgraph.normalize_package_name(module_name, cls._import_roots())

    @classmethod
    def _scan_package_dependencies(cls, package_name: str) -> set[str]:
        return loader_depgraph.scan_package_dependencies(package_name, cls._import_roots())

    @classmethod
    def _declared_package_dependencies(cls, package_name: str) -> set[str]:
        return loader_depgraph.declared_package_dependencies(package_name)

    @classmethod
    def _rebuild_dependency_graph(cls):
        return loader_depgraph.rebuild_dependency_graph(cls)

    @classmethod
    def _warn_undeclared_dependencies(cls, package_name: str, undeclared: set[str]) -> None:
        loader_depgraph.warn_undeclared_dependencies(package_name, undeclared, cls._undeclared_dependency_warned)

    @classmethod
    def _reload_closure(cls, py_module: str) -> list[str]:
        return loader_depgraph.reload_closure(cls, py_module)

    @classmethod
    def _module_names_for_py_modules(cls, py_modules: set[str]) -> list[str]:
        return [
            module_name
            for module_name, origin in cls.modules_origin.items()
            if cls.return_py_module(module_name) in py_modules
        ]

    @classmethod
    def bind_to_module(
        cls,
        module_name: str,
        meta: CommandMeta | RegexMeta | ScheduleMeta | HookMeta | EventMeta,
    ):
        """将组件元数据绑定至指定模块。"""
        if module_name in cls.modules:
            if isinstance(meta, CommandMeta):
                cls.modules[module_name].command_list.add(meta)
            elif isinstance(meta, RegexMeta):
                cls.modules[module_name].regex_list.add(meta)
            elif isinstance(meta, ScheduleMeta):
                cls.modules[module_name].schedule_list.add(meta)
            elif isinstance(meta, HookMeta):
                cls.modules[module_name].hooks_list.add(meta)
            elif isinstance(meta, EventMeta):
                cls.modules[module_name].events_list.add(meta)
        elif cls._reload_package:
            # 子模块按 sys.modules 顺序重载，扩展同级模块的装饰器可能先于目标模块执行。
            # 等待目标 module() 重新注册后再绑定，避免命令、Hook 或 Event 静默丢失。
            cls._deferred_bindings.append((module_name, meta))

    @classmethod
    def return_modules_list(
        cls,
        target_from: str | None = None,
        client_name: str | None = None,
        platform_from: str | None = None,
        platform_name: str | None = None,
        use_cache: bool = True,
    ) -> dict[str, Module]:
        """按当前会话的平台判断条件筛选可用模块。

        :param target_from: 场景前缀，例如 ``Telegram|Group``。
        :param client_name: 客户端身份，例如 ``Telegram`` 或 ``Telegram-alt``。
        :param platform_from: 平台场景前缀，例如 ``Telegram|Group``。默认按 ``target_from`` 推导。
        :param platform_name: 平台展示名称，例如 ``Telegram``。默认按 ``client_name`` 推导。
        :param use_cache: 是否复用按四元组缓存的结果。
        :return: 模块名称到模块的映射。
        """
        # 过滤结果取决于 4 段判定条件，缓存键必须全部携带。若仅按 target_from 构造缓存键，
        # 同一场景配置不同客户端名称时会获取旧结果，遗漏平台 2 段判定则会导致不同实例复用错误缓存。
        cache_key = (target_from, client_name, platform_from, platform_name)
        if target_from and use_cache and cache_key in cls._return_cache:
            return cls._return_cache[cache_key]
        modules = {module_name: cls.modules[module_name] for module_name in sorted(cls.modules)}

        if target_from:
            scope = platform_scope(target_from, client_name, platform_from, platform_name)
            returns = {}
            for m in modules:
                if isinstance(modules[m], Module):
                    available = modules[m].available_for
                    exclude = modules[m].exclude_from
                    if not modules[m].load:
                        continue
                    if scope & set(exclude):
                        continue
                    if scope & set(available) or "*" in available:
                        returns.update({m: modules[m]})
            cls._return_cache[cache_key] = returns
            return returns
        return modules

    @classmethod
    async def load_module(cls, module_name: str):
        """全域加载该机器人模块。"""
        return await loader_reloader.load_module_impl(cls, module_name)

    @classmethod
    async def unload_module(cls, module_name: str):
        """全域卸载该机器人模块。"""
        return await loader_reloader.unload_module_impl(cls, module_name)

    @classmethod
    async def reload_module(cls, module_name: str):
        """重载该机器人模块（以及该模块所在文件的其他模块）。"""
        return await loader_reloader.reload_module_entry(cls, module_name)

    @classmethod
    async def _reload_module(cls, module_name: str):
        return await loader_reloader.reload_module_impl(cls, module_name)

    @classmethod
    def reload_py_module(cls, module_name: str):
        """重载该 Python 模块。"""
        return loader_reloader.reload_py_module(module_name, importlib_module=importlib)

    @classmethod
    def _snapshot_package_index(cls) -> dict[str, object]:
        return loader_installer.snapshot_package_index()

    @classmethod
    def _restore_package_index(cls, snapshot: dict[str, object]) -> None:
        loader_installer.restore_package_index(snapshot)

    @classmethod
    def _forget_package(cls, entry: PackageEntry) -> None:
        loader_installer.forget_package(entry)

    @classmethod
    def _reload_config_view(cls) -> None:
        loader_installer.reload_config_view()

    @classmethod
    def _rebuild_locale_snapshot(cls, py_module: str) -> None:
        loader_installer.rebuild_locale_snapshot(py_module)

    @classmethod
    async def install_package(cls, entry: PackageEntry) -> bool:
        """将已安装但尚未接入的模块包热加载至当前进程。

        该方法处理模块包的首次接入，并重建数据库上下文以纳入新包的模型。

        :param entry: 发现层提供的模块包条目。
        :return: 是否接入成功。包已注册、正在重载或被发现层拒绝时返回 ``False``。
        :raises Exception: 导入及其后续步骤的异常在完成回滚后继续向上抛出。
        """
        return await loader_installer.install_package_entry(cls, entry)

    @classmethod
    async def _install_package(cls, entry: PackageEntry) -> bool:
        return await loader_installer.install_package_impl(cls, entry)

    @classmethod
    async def remove_package(cls, entry: PackageEntry) -> bool:
        """从运行中的进程卸载模块包，供 CLI 随后卸载对应包。

        该方法按单向卸载流程依次停用全部注册名称、移出发现层索引、重新挂载不包含该包模型的
        数据库上下文，并清理 ``sys.modules``。

        :param entry: 发现层提供的模块包条目。
        :return: 数据库上下文是否重新挂载成功。卸载流程按单向操作执行完成，失败时直接返回状态。
        """
        return await loader_installer.remove_package_impl(cls, entry)

    @classmethod
    async def _swap_package_database(cls, py_module: str, note: str) -> PreparedDatabaseReload | None:
        return await loader_installer.swap_package_database(py_module, note)


def _resolve_module_and_alias_first_words(module_name: str) -> list[str]:
    return ModulesManager.get_module_and_alias_first_words(module_name)


register_module_alias_resolver(_resolve_module_and_alias_first_words)

__all__ = [
    "ModulesManager",
    "PreparedDatabaseReload",
    "activate_db_reload",
    "build_locale_snapshot",
    "close_prepared_db_reload",
    "close_previous_db_context",
    "collect_locale_paths",
    "load_modules",
    "prepare_db_reload",
]
