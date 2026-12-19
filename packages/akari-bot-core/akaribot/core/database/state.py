"""数据库连接初始化状态模块。"""

import sys

_db_initialized: bool = False


def is_db_initialized() -> bool:
    """返回当前进程是否已完成数据库初始化。"""
    if _db_initialized:
        return True
    # 测试环境或其他入口可能绕过 akaribot.core.database.init_db 直接初始化 Tortoise。
    # 仅在 tortoise 已加载时检查全局初始化标志，避免触发额外导入。
    tortoise_module = sys.modules.get("tortoise")
    if tortoise_module is None:
        return False
    tortoise_cls = getattr(tortoise_module, "Tortoise", None)
    return bool(getattr(tortoise_cls, "_inited", False))


def set_db_initialized(value: bool) -> None:
    """更新当前进程的数据库初始化状态。"""
    global _db_initialized
    _db_initialized = bool(value)


__all__ = ["is_db_initialized", "set_db_initialized"]
