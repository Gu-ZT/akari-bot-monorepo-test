"""路径常量。

取值一律由 :class:`core.paths.Paths` 提供 —— 那里是“实例目录在哪里”的唯一答案。
本模块保留模块级常量名，是为了让既有的 ``from core.constants.path import ...`` 无需改动。
新增代码应直接使用 :class:`core.paths.Paths`。

取值在导入阶段完成，因此 ``AKARI_INSTANCE_DIR``、``AKARI_CONFIG_PATH`` 与
``AKARI_UNION_MERGE_LOGS_PATH`` 必须在任何 ``core.*`` 导入之前设置，否则取值会固定为默认值且无提示。
引导代码仅能以字面量重复这些名称，``tester.py``、``tests/run_one.py`` 与 ``conftest.py`` 均如此。
"""

import os
from pathlib import Path

from akaribot.core.paths import CONFIG_PATH_ENV, INSTANCE_DIR_ENV, Paths  # noqa: F401

# 配置只读模式的环境变量名，由守护进程在创建子进程前设置，pre-init 进程清除。
# 该常量必须位于不依赖 core.config 的模块，以免提前触发导入阶段版本迁移。
CONFIG_READONLY_ENV = "AKARI_CONFIG_READONLY"

# union 合并日志目录的环境变量名，测试引导据此写入临时目录。
# 取值发生在导入阶段，引导代码必须以字面量重复该名称。
UNION_MERGE_LOGS_PATH_ENV = "AKARI_UNION_MERGE_LOGS_PATH"

# 基本路径。
assets_path = Paths.assets
bots_path = Paths.instance / "bots"
cache_path = Paths.cache
config_path = Paths.config
data_path = Paths.data
database_path = Paths.database
base_locales_path = Paths.instance / "core" / "locales"
logs_path = Paths.logs
modules_path = Paths.instance / "modules"
tests_path = Paths.tests

# assets 仅存放随仓库分发的只读内容，运行时与部署者产生的内容一律写入 data。此处不创建
# 目录，否则仅读取版本号的调用也会在当前目录产生副作用。使用方通过 Paths.ensure() 创建。

# assets 子路径（只读）。
fonts_path = assets_path / "fonts"
# 模板随 core wheel 分发（akaribot/core/assets/templates）。实例的 assets/templates 存在时优先，
# 便于部署者覆盖。打包形态下 __file__ 与包内资源都可用，因此直接由包位置推导。
_PACKAGE_TEMPLATES_PATH = Path(__file__).resolve().parents[1] / "assets" / "templates"
templates_path = assets_path / "templates" if (assets_path / "templates").is_dir() else _PACKAGE_TEMPLATES_PATH

# data 子路径（可写）。
filter_words_path = data_path / "filter_words"
retired_path = data_path / "retired"
union_merge_logs_path = Path(os.environ.get(UNION_MERGE_LOGS_PATH_ENV) or data_path / "union_merge_logs").resolve()
url_audit_data_path = data_path / "url_audit"

# 字体文件路径的三个常量已弃用，字体随 akari-bot-assets-fonts 分发，路径不再固定，取值一律使用
# akaribot.core.api.find_font()。下方映射仅为兼容既有导入保留，调用时才查找，未找到时抛出异常。
_DEPRECATED_FONT_CONSTANTS = {
    "noto_sans_bold_path": "Noto Sans CJK Bold.otf",
    "noto_sans_demilight_path": "Noto Sans CJK DemiLight.otf",
    "noto_sans_symbol_path": "Noto Sans Symbols2 Regular.ttf",
}


def __getattr__(name: str) -> Path:
    """
    已弃用字体常量的兼容访问入口，替代品为 ``akaribot.core.api.find_font``。

        按需导入避免导入阶段额外引入一层依赖，因为字体查找要用 importlib.resources 与 matplotlib，而本模块
        在引导阶段就被读入。

        :param name: 常量名。
        :return: 字体文件路径。
        :raises AttributeError: 名称不在已弃用清单内。
    """
    # 按需导入避免导入阶段额外引入一层依赖，因为字体查找要用 importlib.resources 与 matplotlib，而本模块
    # 在引导阶段就被读入。
    font_name = _DEPRECATED_FONT_CONSTANTS.get(name)
    if font_name is None:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from akaribot.core.utils.font import find_font

    return find_font(font_name)


class PrivateData:
    """客户端私有资源目录，存放需要跨重启保留的运行时文件。

    ``path`` 是普通类属性，首次使用前必须调用 :meth:`ensure`。不设访问器属性是为了让
    检测工具能从 ``path`` 的赋值处看到它是目录。使用方包括 ``bot.py`` 的
    ``pre_init()``（启动时创建）与 :meth:`set`。
    """

    path = data_path / "private" / "default"

    @classmethod
    def ensure(cls) -> Path:
        """创建私有目录并返回其路径。"""
        cls.path.mkdir(parents=True, exist_ok=True)
        return cls.path

    @classmethod
    def set(cls, path: str | Path):
        path_ = Path(path).resolve()
        path_.mkdir(parents=True, exist_ok=True)
        cls.path = path_


def module_data_path(module_dir: str | Path) -> Path:
    """取模块的可写数据目录，不创建它。

    已弃用。模块包的可写数据一律通过 :meth:`core.registry.PackageRegistry.package_data` 获取实例的
    ``data`` 目录。包内 ``data`` 在只读部署与 wheel 安装下均不可写，该函数仅为兼容既有调用保留。

    此处不创建目录。调用方常在导入阶段获取路径，若在导入阶段创建目录会导致只读安装（``chmod a-w`` 或
    wheel）下的导入过程抛出 ``PermissionError``。目录由写入方在使用时创建。

    :param module_dir: 模块根目录，例如 ``Path(__file__).parent``。
    :return: 数据目录路径，可能尚不存在。
    """
    return Path(module_dir).resolve() / "data"
