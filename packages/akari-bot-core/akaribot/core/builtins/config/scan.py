"""配置模板扫描。"""

import importlib

from loguru import logger

from akaribot.core.builtins.config.bootstrap import bootstrap_config
from akaribot.core.builtins.config.manager import CFGManager
from akaribot.core.registry import PackageRegistry


def iter_config_template_modules() -> list[str]:
    """列出全部配置模板的模块名称。

    清单由 ``PackageRegistry.config_template_paths()`` 提供，仅通过检查文件是否存在识别模板，避免导入包。

    :return: 配置模板的模块名称列表，核心配置位于最前。
    """
    return PackageRegistry.config_template_paths()


def scan_config_templates() -> list[str]:
    """导入全部配置模板，补全配置文件中缺失的键。

    :return: 加载失败的配置模板模块名称列表，空列表表示全部成功。
    """
    bootstrap_config()
    failed = []
    for module_name in iter_config_template_modules():
        try:
            importlib.import_module(module_name)
        except Exception:
            failed.append(module_name)
            logger.exception(f"[Config] Failed to load config template {module_name}: ")
    repaired_comments = CFGManager.repair_i18n_comments()
    if repaired_comments:
        logger.info(f"[Config] Repaired {repaired_comments} unresolved i18n comments.")
    CFGManager.save()
    return failed
