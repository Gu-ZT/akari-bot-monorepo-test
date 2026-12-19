# 为避免循环导入，此处仅定义无额外依赖的常量，供各模块直接导入。

import os

from .default import *
from .exceptions import *
from .info import *
from .path import *
from .version import *

ascii_art = r"""
           _              _   ____        _
     /\   | |            (_) |  _ \      | |
    /  \  | | ____ _ _ __ _  | |_) | ___ | |_
   / /\ \ | |/ / _` | '__| | |  _ < / _ \| __|
  / ____ \|   < (_| | |  | | | |_) | (_) | |_
 /_/    \_\_|\_\__,_|_|  |_| |____/ \___/ \__|
"""
config_filename = "config.toml"
dev_mode = str(os.getenv("DEV_MODE")).lower() == "true"
