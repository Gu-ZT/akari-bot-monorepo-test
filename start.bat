chcp 65001
setlocal enabledelayedexpansion
set PYTHONIOENCODING=utf-8
rem 将仓库根目录及 packages\*、packages\*\* 下存在的 src 目录加入 PYTHONPATH。已按 workspace 安装时无副作用。
set "PYTHONPATH=%~dp0"
for /d %%d in ("%~dp0packages\*") do (
    if exist "%%d\src" set "PYTHONPATH=!PYTHONPATH!;%%d\src"
    for /d %%e in ("%%d\*") do if exist "%%e\src" set "PYTHONPATH=!PYTHONPATH!;%%e\src"
)

uv run python -m akaribot.core.entrypoints.run
