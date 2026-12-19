"""组装二进制发布包的源码目录。

源路径采用 monorepo 布局（`packages/adapters`、`packages/modules` 与 core 包内的 `locales`），输出目录采用兼容的根目录结构。

`data/` 与 `config/` 属于实例可写数据，成员包的可写数据位于实例目录的 `data/<种类>/<名称>/` 下，均排除在打包范围之外。
此处仅确保输出目录存在，配置在首次启动写入初始结构后补全。
"""

import shutil
from pathlib import Path

if __name__ == "__main__":
    output_dir = Path("output")
    output_dir.mkdir(exist_ok=True)

    shutil.copytree("assets", output_dir / "assets")
    (output_dir / "data").mkdir(exist_ok=True)
    shutil.copytree("packages/adapters", output_dir / "bots")
    shutil.copytree("packages/akari-bot-core/akaribot/core/locales", output_dir / "core" / "locales")
    # 整个 packages/modules 一并复制，除模块源码外还包含各成员包的 pyproject.toml 与 assets/。
    # 可写数据存放在实例目录而非包目录中，因此此处无需区分运行时产物。
    shutil.copytree("packages/modules", output_dir / "modules")

    build_paths = [Path("wrapper-build")]
    for build_path in build_paths:
        if build_path.exists():
            for file in build_path.iterdir():
                if file.suffix in [".exe", ".bin", ".app"]:
                    shutil.copyfile(file, output_dir / file.name)

    (output_dir / "database").mkdir(exist_ok=True)
