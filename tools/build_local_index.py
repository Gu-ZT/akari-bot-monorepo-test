"""根据本机产物目录生成 PEP 503 静态索引，用于不依赖外部仓库的全量安装验证。

TestPyPI 对新项目设有时间窗口配额，当前仓库的全部包无法在 1 天内创建完成。

该工具根据 `dist/` 生成静态 `/simple/` 索引，配合 `python -m http.server` 供 uv 与 pip 通过索引地址安装。

安装过程可验证与真实仓库相同的解析、下载与元数据读取流程，同时避免消耗外部配额。

用法：

    python tools/build_local_index.py --dist-dir dist --output local-index
    python tools/build_local_index.py --dist-dir dist --output local-index --serve 8123

指定 `--serve` 时，构建进程自身会启动 `http.server`，并以生成的索引目录作为服务根目录。

CI 中直接将其作为后台服务运行，避免另外启动 `python -m http.server --directory` 时因工作目录变动引发相对路径偏差。
"""

from __future__ import annotations

import argparse
import hashlib
import html
import shutil
import sys
from pathlib import Path

from packaging.utils import canonicalize_name, parse_sdist_filename, parse_wheel_filename


def _ensure_utf8_stdout() -> None:
    # Windows 控制台编码取决于系统区域设置，中文输出可能抛出 UnicodeEncodeError。
    if sys.stdout.encoding and sys.stdout.encoding.lower().replace("-", "") in ("utf8", "utf_8"):
        return
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def file_identity(path: Path) -> tuple[str, str]:
    """返回产物的规范化包名与版本。

    :param path: wheel 或源码包（sdist）路径。
    :return: 由规范化包名与版本组成的二元组。
    """
    if path.name.endswith(".whl"):
        name, version, _, _ = parse_wheel_filename(path.name)
    else:
        name, version = parse_sdist_filename(path.name)
    return canonicalize_name(name), str(version)


def build(dist_dir: Path, output: Path) -> dict[str, list[Path]]:
    """根据产物目录生成 `simple/` 与 `files/` 结构。

    :param dist_dir: 产物目录。
    :param output: 索引输出目录。
    :return: 规范化包名到产物路径列表的映射。
    """
    if output.exists():
        shutil.rmtree(output)
    files_dir = output / "files"
    files_dir.mkdir(parents=True)
    projects: dict[str, list[Path]] = {}
    for path in sorted(dist_dir.iterdir()):
        if path.suffix != ".whl" and not path.name.endswith(".tar.gz"):
            continue
        name, _ = file_identity(path)
        target = files_dir / path.name
        shutil.copy2(path, target)
        projects.setdefault(name, []).append(target)

    simple = output / "simple"
    simple.mkdir()
    rows = []
    for name, paths in sorted(projects.items()):
        project_dir = simple / name
        project_dir.mkdir()
        links = []
        for path in paths:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            links.append(
                f'<a href="../../files/{html.escape(path.name)}#sha256={digest}">{html.escape(path.name)}</a><br>'
            )
        (project_dir / "index.html").write_text(
            "<!DOCTYPE html><html><body>\n" + "\n".join(links) + "\n</body></html>\n", encoding="utf-8"
        )
        rows.append(f'<a href="{html.escape(name)}/">{html.escape(name)}</a><br>')
    (simple / "index.html").write_text(
        "<!DOCTYPE html><html><body>\n" + "\n".join(rows) + "\n</body></html>\n", encoding="utf-8"
    )
    return projects


def main(argv: list[str] | None = None) -> int:
    """命令行主入口。

    :param argv: 命令行参数，默认读取 `sys.argv[1:]`。
    :return: 进程退出码。
    """
    _ensure_utf8_stdout()
    parser = argparse.ArgumentParser(description="根据本机产物目录生成 PEP 503 静态索引")
    parser.add_argument("--dist-dir", type=Path, default=Path("dist"), help="产物目录")
    parser.add_argument("--output", type=Path, default=Path("local-index"), help="索引输出目录")
    parser.add_argument("--serve", type=int, default=0, help="生成后在指定端口启动 http.server（前台运行）")
    args = parser.parse_args(argv)

    if not args.dist_dir.is_dir():
        print(f"产物目录不存在：{args.dist_dir}", file=sys.stderr)
        return 1
    output = args.output.resolve()
    projects = build(args.dist_dir.resolve(), output)
    total = sum(len(paths) for paths in projects.values())
    on_disk = sum(1 for _ in (output / "files").iterdir())
    print(f"静态索引已生成：{output}（共 {len(projects)} 个包、{total} 个文件，files/ 实际写入 {on_disk} 个）")
    if on_disk != total:
        print(f"索引文件数与产物数不一致：预期 {total} 个，实际 {on_disk} 个", file=sys.stderr)
        return 1
    print(f"索引地址：http://127.0.0.1:{args.serve or 8000}/simple/")
    if args.serve:
        from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

        class QuietHandler(SimpleHTTPRequestHandler):
            def log_message(self, format, *args) -> None:  # noqa: A002 - 覆盖父类签名。
                pass

        # 服务根目录固定为构建时的绝对路径，防止工作目录变动后指向其他目录。
        handler = lambda *a, **kw: QuietHandler(*a, directory=str(output), **kw)  # noqa: E731
        with ThreadingHTTPServer(("127.0.0.1", args.serve), handler) as server:
            print(f"正在提供静态索引：http://127.0.0.1:{args.serve}/simple/（按 Ctrl+C 停止）")
            server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
