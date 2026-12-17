import asyncio
import importlib
import inspect
from dataclasses import dataclass
from typing import Any

from tortoise import Tortoise
from tortoise.context import TortoiseContext

from akaribot.core.builtins.temp import Temp
from akaribot.core.logger import Logger
from .compat import install_tortoise_transaction_compat
from .link import get_db_link, prepare_db_link
from .local import DB_LINK
from .migration import run_startup_migrations
from .models import DBModel

install_tortoise_transaction_compat()

_reload_lock = asyncio.Lock()


@dataclass(slots=True)
class PreparedDatabaseReload:
    """A fully initialized database context waiting for atomic activation."""

    context: TortoiseContext
    previous_context: TortoiseContext | None
    database_list: list[str]
    activated: bool = False


def fetch_module_db():
    """获取各模块包的数据库模型模块路径列表。"""
    from akaribot.core.registry import PackageRegistry

    database_list = PackageRegistry.db_model_paths()

    Logger.debug(f"Database list: {database_list}")
    return database_list


def get_model_names(models_path: list[str]) -> list[str]:
    """返回指定模型模块中全部数据表名。"""
    table_names = []
    for p in models_path:
        m = importlib.import_module(p)
        for _, obj in inspect.getmembers(m, inspect.isclass):
            if issubclass(obj, DBModel) and obj is not DBModel:
                meta = getattr(obj, "Meta", None)
                if meta and hasattr(meta, "table"):
                    table_names.append(meta.table)

    return table_names


def get_model_fields(models_path: list[str], table_name: str) -> list[dict[str, Any]]:
    """返回模型字段。"""
    for p in models_path:
        m = importlib.import_module(p)
        for _, obj in inspect.getmembers(m, inspect.isclass):
            if issubclass(obj, DBModel) and obj is not DBModel:
                meta = getattr(obj, "Meta", None)
                if meta and getattr(meta, "table", None) == table_name:
                    field_info = []
                    for field_name, field_obj in obj._meta.fields_map.items():
                        info = {
                            "name": field_name,
                            "type": type(field_obj).__name__,
                            "max_length": getattr(field_obj, "max_length", -1),
                            "nullable": field_obj.null,
                        }
                        field_info.append(info)
                    return field_info
    return []


async def init_db(
    load_module_db: bool = True,
    db_models: list[str] | None = None,
    generate_schemas: bool = False,
) -> bool:
    context = None
    try:
        database_list = fetch_module_db() if load_module_db else []
        database_list += db_models if db_models else []
        context = await Tortoise.init(
            config={
                "connections": {
                    "default": get_db_link(),
                    "local": prepare_db_link(DB_LINK),
                },
                "apps": {
                    "models": {
                        "models": ["akaribot.core.database.models"] + database_list,
                        "default_connection": "default",
                    },
                    "local_models": {
                        "models": ["akaribot.core.database.local"],
                        "default_connection": "local",
                    },
                },
            },
            _enable_global_fallback=True,
        )

        if generate_schemas:
            await Tortoise.generate_schemas(safe=True)
            # 迁移仅在创建数据表的写入进程中执行，读取进程以只读方式访问表结构。
            await run_startup_migrations()

        Temp.data["modules_db_list"] = database_list
        return True
    except asyncio.CancelledError:
        # 初始化流程可能在部分连接建立后被取消。清理完成后保留取消语义，
        # 确保上层生命周期控制逻辑能够正常停止。
        try:
            await asyncio.shield(Tortoise.close_connections())
        except Exception:
            Logger.exception("Failed to clean up cancelled database initialization.")
        raise
    except Exception:
        Logger.exception()
        # Tortoise.init() 可能在部分连接建立后失败。若将未完成初始化的
        # 全局状态残留给调用方，后续重试将复用或覆盖不完整的连接注册表。
        # init_db() 对外以 False 表示失败，因此在返回前必须完成自身状态回滚。
        try:
            await Tortoise.close_connections()
        except Exception:
            Logger.exception("Failed to clean up partial database initialization.")
        return False
    finally:
        # Tortoise.init() 在无当前上下文时会将初始化上下文写入当前任务。
        # 该上下文会被复制给队列轮询等后续任务，在重载替换全局上下文后，这些任务
        # 仍会持有旧对象。初始化完成后应恢复为仅使用全局回退状态。
        if isinstance(context, TortoiseContext):
            context.__exit__(None, None, None)


def _database_config(load_module_db: bool, db_models: list[str] | None) -> tuple[dict, list[str]]:
    database_list = fetch_module_db() if load_module_db else []
    database_list += db_models if db_models else []
    return (
        {
            "connections": {
                "default": get_db_link(),
                "local": prepare_db_link(DB_LINK),
            },
            "apps": {
                "models": {
                    "models": ["akaribot.core.database.models"] + database_list,
                    "default_connection": "default",
                },
                "local_models": {
                    "models": ["akaribot.core.database.local"],
                    "default_connection": "local",
                },
            },
        },
        database_list,
    )


async def prepare_db_reload(db_models: list[str] | None = None) -> PreparedDatabaseReload | None:
    """Build a replacement context while the old one remains active."""
    from tortoise import context as tortoise_context

    previous_context = tortoise_context.get_current_context()
    config, database_list = _database_config(True, db_models)
    context = TortoiseContext()
    token = tortoise_context._current_context.set(context)
    try:
        await context.init(config=config, _enable_global_fallback=False)
    except asyncio.CancelledError:
        try:
            await asyncio.shield(context.close_connections())
        except Exception:
            Logger.exception("Failed to clean up cancelled database reload preparation.")
        raise
    except Exception:
        Logger.exception()
        try:
            await context.close_connections()
        except Exception:
            Logger.exception("Failed to clean up failed database reload preparation.")
        return None
    finally:
        tortoise_context._current_context.reset(token)
    return PreparedDatabaseReload(context, previous_context, database_list)


def activate_db_reload(prepared: PreparedDatabaseReload) -> None:
    """Atomically publish a prepared context to all tasks using the global fallback."""
    if prepared.activated:
        return
    from tortoise import context as tortoise_context

    # Tortoise 仅提供 set_global_context，但缺少可替换现有 global 的公开 API。
    # 在切换前新上下文已完全初始化，此处以原子方式替换全局上下文。
    tortoise_context._global_context = prepared.context
    if tortoise_context._current_context.get() is prepared.previous_context:
        # 避免将新上下文绑定至当前任务，否则后续子任务会继续继承任务级对象，
        # 在下一次重载替换全局上下文时将导致旧上下文泄漏。
        tortoise_context._current_context.set(None)
    Temp.data["modules_db_list"] = list(prepared.database_list)
    prepared.activated = True


async def close_prepared_db_reload(prepared: PreparedDatabaseReload) -> None:
    """Discard a prepared context that was not activated."""
    if prepared.activated:
        return
    try:
        await prepared.context.close_connections()
    except Exception:
        Logger.exception("Failed to close an unused prepared database context.")


async def close_previous_db_context(prepared: PreparedDatabaseReload) -> None:
    """Close the context replaced by an activated database reload."""
    if not prepared.activated or prepared.previous_context is None:
        return
    if prepared.previous_context is prepared.context:
        return
    try:
        await prepared.previous_context.close_connections()
    except Exception:
        Logger.exception("Failed to close the previous database context after reload.")


async def reload_db(db_models: list[str] | None = None):
    async with _reload_lock:
        from akaribot.core.queue.server import JobQueueServer
        from akaribot.core.scheduler import SchedulerLifecycle

        # 先等待队列处理器处理完既有任务，再停止接收新任务并取消运行中的任务。新上下文
        # 构建期间不访问旧连接，准备就绪后才激活新上下文并关闭旧上下文。
        async with JobQueueServer.maintenance_window(exclusive=True), SchedulerLifecycle.maintenance_window():
            prepared = await prepare_db_reload(db_models)
            if prepared is None:
                return False
            activate_db_reload(prepared)
            close_task = asyncio.create_task(
                close_previous_db_context(prepared),
                name="database-reload-close-previous",
            )
            try:
                await asyncio.shield(close_task)
            except asyncio.CancelledError:
                await close_task
                raise
            return True


async def close_db():
    try:
        await Tortoise.close_connections()
    except Exception:
        pass
    finally:
        # close_connections 仅关闭连接，会保留 Tortoise 的全局回退上下文。
        # 清理任务级与全局上下文，允许后续 init_db() 真正重新初始化。
        from tortoise import context as tortoise_context

        tortoise_context._global_context = None
        tortoise_context._current_context.set(None)
