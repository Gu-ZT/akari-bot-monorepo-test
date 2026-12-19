"""assets / data 布局迁移脚本。

该脚本用于将运行时产物、部署者提供的内容以及模块下载资源迁移至 ``data`` 目录。
模块包的可写数据挂载至实例目录，位置由 ``PackageRegistry.package_data()`` 确定。

升级既有部署时，从仓库根目录执行一次：

    python -m akaribot.core.scripts.migrate_assets_to_data [--dry-run]

实例内迁移要求 ``AKARI_INSTANCE_DIR`` 指向实例根目录，未设置时使用当前目录。

脚本仅移动文件并保留目标位置已有文件，具备幂等性。已经迁移过的条目会被跳过。
"""

import os
import shutil
import sys
from pathlib import Path

from akaribot.core.i18n import t_core

# 每个元素为 `(旧路径, 新路径)` 二元组，均相对仓库根目录解析。
MOVES = [
    ("assets/i18n_cache", "data/i18n_cache"),
    ("assets/private", "data/private"),
    ("assets/union_merge_logs", "data/union_merge_logs"),
    ("assets/bad_words", "data/filter_words"),
    ("assets/retired", "data/retired"),
    ("assets/url_audit/allowlist/user.txt", "data/url_audit/allowlist/user.txt"),
    ("assets/url_audit/blocklist/user.txt", "data/url_audit/blocklist/user.txt"),
    ("modules/ai/assets/instructions.txt", "modules/ai/data/instructions.txt"),
    ("modules/ai/assets/llm_api_list.yaml", "modules/ai/data/llm_api_list.yaml"),
    ("modules/ai/assets/llm_api_list.yml", "modules/ai/data/llm_api_list.yml"),
    ("modules/phigros/assets/song_info.json", "modules/phigros/data/song_info.json"),
    ("modules/phigros/assets/resource_version.txt", "modules/phigros/data/resource_version.txt"),
    ("modules/phigros/assets/illustration", "modules/phigros/data/illustration"),
    ("modules/mkey/data", "modules/mkey/assets/data"),
    ("modules/threedsdb/data", "modules/threedsdb/assets/data"),
]

# 每个元素为 `(仓库内旧路径, 实例内新路径)` 二元组。仅收录部署者提供的文件，下载产物可重新获取并跳过迁移。
INSTANCE_MOVES = [
    ("modules/ai/data/llm_api_list.yaml", "data/module/ai/llm_api_list.yaml"),
    ("modules/ai/data/llm_api_list.yml", "data/module/ai/llm_api_list.yml"),
]


def instance_root() -> Path:
    """实例根目录，取值标准与 :class:`akaribot.core.paths.Paths` 一致。

    :return: ``AKARI_INSTANCE_DIR`` 指向的目录。未设置时为当前目录。
    """
    return Path(os.environ.get("AKARI_INSTANCE_DIR") or ".").expanduser().resolve()


def migrate(root: Path, dry_run: bool = False) -> int:
    """按 :data:`MOVES` 与 :data:`INSTANCE_MOVES` 逐条迁移。

    :param root: 仓库根目录。
    :param dry_run: 为 ``True`` 时仅输出迁移计划，跳过实际文件修改。
    :return: 实际处理（或试运行模式下预计处理）的条目数量。
    """
    instance = instance_root()
    pairs = [(root / source, root / target, source, target) for source, target in MOVES]
    pairs += [(root / source, instance / target, source, target) for source, target in INSTANCE_MOVES]
    moved = 0
    for src, dst, source, target in pairs:
        if not src.exists():
            print(t_core("script.migrate_assets.skip_missing", source=source))
            continue
        if dst.exists():
            print(t_core("script.migrate_assets.skip_exists", source=source, target=target))
            continue
        key = "script.migrate_assets.would_move" if dry_run else "script.migrate_assets.move"
        print(t_core(key, source=source, target=target))
        moved += 1
        if dry_run:
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
    return moved


if __name__ == "__main__":
    dry_run = "--dry-run" in sys.argv[1:]
    count = migrate(Path("."), dry_run=dry_run)
    summary_key = "script.migrate_assets.summary_dry_run" if dry_run else "script.migrate_assets.summary_moved"
    print(t_core(summary_key, count=count))
