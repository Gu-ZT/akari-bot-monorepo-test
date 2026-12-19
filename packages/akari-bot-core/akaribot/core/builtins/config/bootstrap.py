"""配置初始化入口。

配置的加载与迁移仅在明确调用时执行。
"""

from akaribot.core.builtins.config.interface import get_source
from akaribot.core.builtins.config.manager import CFGManager

# 已补充过缺失键的模板。同一模板在进程内仅处理一次，避免重复扫描全部字段。
_ensured: set[type] = set()


def bootstrap_config() -> None:
    """加载配置文件。非只读进程先执行版本迁移。

    必须在导入任何配置模板之前调用，重复调用无副作用。
    """
    if CFGManager.is_loaded():
        return
    if not CFGManager.readonly:
        import akaribot.core.builtins.config.update  # noqa: F401  迁移在导入阶段执行。
    CFGManager.load()


def ensure_fields(cls: type) -> None:
    """为模板类补充配置文件中缺失的键。

    :param cls: 由配置装饰器处理过的模板类。
    """
    source = get_source()
    if source.readonly:
        return
    if cls in _ensured:
        return
    # 模板类在导入阶段即补充缺失键，导入方未必已完成初始化（例如单独导入某个包的 config 模块）。
    bootstrap_config()
    for field in cls.__config_fields__.values():
        if source.has(field["q"], field["secret"], field["table_name"]):
            continue
        default = field["default"]
        source.get(
            field["q"],
            default if default != "" else None,
            field["cfg_type"],
            field["secret"],
            field["table_name"],
            _generate=True,
            standalone_comment_keys=field["standalone_comment_keys"],
        )
        # 逐个字段写入磁盘，因为写入过程会触发 watch() 热重载，整批结束再保存会丢失中途重载前的改动。
        source.save()
    _ensured.add(cls)


__all__ = ["bootstrap_config", "ensure_fields"]
