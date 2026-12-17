"""配置表之外的顶层基础配置及既有导入路径兼容实现。"""

from akaribot.core.builtins.config.decorator import on_base_config
from akaribot.core.constants.default import default_locale as default_locale_default
from akaribot.core.constants.version import config_version as config_version_default


# 以下为位于 config.toml 中配置表之外的顶层键值对。它们在首次运行时由 bot.py 写入初始结构，
# 并由版本迁移逻辑维护，声明在此仅为提供带类型的读取入口。
@on_base_config()
class BaseConfig:
    """配置模板的基类。"""

    default_locale: str = default_locale_default
    config_version: int = config_version_default


# 保留既有导入路径。
from akaribot.core.config.core import CoreConfig, CoreSecretConfig
from akaribot.core.config.jobqueue import JobQueueConfig, JobQueueSecretConfig
from akaribot.core.config.s3 import S3Config, S3SecretConfig
from akaribot.core.config.smtp import SMTPConfig, SMTPSecretConfig
from akaribot.core.config.webrender import WebRenderConfig

__all__ = [
    "BaseConfig",
    "CoreConfig",
    "CoreSecretConfig",
    "JobQueueConfig",
    "JobQueueSecretConfig",
    "S3Config",
    "S3SecretConfig",
    "SMTPConfig",
    "SMTPSecretConfig",
    "WebRenderConfig",
]
