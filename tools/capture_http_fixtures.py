"""HTTP Fixture 捕获工具，运行各成员包测试并将真实响应写入所属包的 fixtures/http/ 目录。"""

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

from akaribot.testing.mock.database import close_db, init_db
from akaribot.testing.mock.fixtures import list_fixtures, save_fixture
from akaribot.testing.mock.http import digest_request_body
from akaribot.testing.mock.loader import load_modules
from akaribot.testing.mock.random import Random

REPO_ROOT = Path(__file__).resolve().parents[1]
PACKAGE_TEST_PATTERNS = ("packages/*/tests", "packages/*/*/tests")

# 以 `(fixture_dir, URL, method, 请求体摘要)` 为键去重，不同包或不同请求体各自保存独立 Fixture。
_captured: dict[tuple, dict] = {}
_failures: list[tuple[str, str]] = []


def _discover_test_files() -> list[Path]:
    files: list[Path] = []
    for pattern in PACKAGE_TEST_PATTERNS:
        for root in sorted(REPO_ROOT.glob(pattern)):
            if not root.is_dir():
                continue
            for path in sorted(root.rglob("*.py")):
                if path.name.startswith(("_", ".")):
                    continue
                if "helpers" in path.relative_to(root).parts[:-1]:
                    continue
                files.append(path)
    return sorted({path.resolve() for path in files})


def _resolve_package_dir(file_path: Path) -> Path | None:
    resolved = file_path.resolve()
    for parent in resolved.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
        if parent == REPO_ROOT:
            break
    return None


def _module_key(path: Path) -> str:
    relative = path.resolve().relative_to(REPO_ROOT)
    return "capture_" + "_".join(part.replace("-", "_") for part in relative.with_suffix("").parts)


def _normalize(result):
    if isinstance(result, bytes):
        # 参数为 `fmt="read"` 或 `fmt="content"` 的下载类请求返回二进制数据，无法直接写入 JSON。
        return "", None, result
    if isinstance(result, str):
        return result, None, b""
    try:
        return json.dumps(result, ensure_ascii=False), result, b""
    except (TypeError, ValueError):
        return str(result), None, b""


async def _run_test_files(names: list[str], set_fixture_dir):
    from akaribot.testing.tester import Tester

    for path in _discover_test_files():
        if names and not any(n in str(path.relative_to(REPO_ROOT)) for n in names):
            continue
        pkg_dir = _resolve_package_dir(path)
        if pkg_dir is None:
            continue
        fixture_dir = pkg_dir / "tests" / "fixtures" / "http"
        set_fixture_dir(fixture_dir)

        relative = path.relative_to(REPO_ROOT).as_posix()
        print(f"\n>> {relative}")
        spec = importlib.util.spec_from_file_location(_module_key(path), path)
        if spec is None or spec.loader is None:
            print("   module load error: unable to resolve module spec")
            continue
        mod = importlib.util.module_from_spec(spec)
        try:
            sys.modules[spec.name] = mod
            spec.loader.exec_module(mod)
        except Exception as e:
            print(f"   module load error: {type(e).__name__}: {e}")
            continue

        for attr_name in dir(mod):
            attr = getattr(mod, attr_name)
            if callable(attr) and getattr(attr, "_func_case", False):
                print(f"   running {attr_name}")
                try:
                    await attr(Tester(attr_name))
                except Exception as e:
                    print(f"   {attr_name} raised {type(e).__name__}: {e}")


async def main():
    """运行选中的成员包测试并保存录制的 HTTP Fixture。"""
    names = sys.argv[1:]

    print("=" * 60)
    print("HTTP Fixture Capture Tool")
    print("=" * 60)

    await init_db()
    # 录制阶段必须关闭 Fixture 回放，否则会重复录制上一轮的模拟响应。
    await load_modules(show_logs=False, monkey_patches={"Random": Random()}, load_fixtures=False)

    import akaribot.core.utils.http as http_module

    original_request_url = http_module.request_url
    active_fixture_dir: list[Path | None] = [None]

    def _set_fixture_dir(fixture_dir: Path | None) -> None:
        active_fixture_dir[0] = fixture_dir

    async def capturing_request_url(url, method="GET", **kwargs):
        try:
            result = await original_request_url(url, method=method, **kwargs)
        except Exception as e:
            _failures.append((f"[{method}] {url}", f"{type(e).__name__}: {e}"))
            print(f"  ERROR    [{method}] {url[:80]} -> {type(e).__name__}")
            raise

        fixture_dir = active_fixture_dir[0]
        if fixture_dir is None:
            return result

        body = kwargs.get("data")
        text, json_data, content = _normalize(result)
        key = (fixture_dir.resolve(), url, method.upper(), digest_request_body(body))
        _captured[key] = {
            "fixture_dir": fixture_dir,
            "url": url,
            "method": method,
            "status_code": kwargs.get("status_code") or 200,
            "text": text,
            "json_data": json_data,
            "content": content,
            "request_body": body,
        }
        size = len(content) if content else len(text)
        print(f"  CAPTURED [{method}] {url[:80]} ({size} bytes)")
        return result

    http_module.request_url = capturing_request_url
    try:
        print("\n--- Running package tests ---")
        await _run_test_files(names, _set_fixture_dir)
    finally:
        http_module.request_url = original_request_url

    print(f"\n{'=' * 60}")
    print(f"Captured {len(_captured)} unique responses, {len(_failures)} request failures")

    saved = 0
    for item in _captured.values():
        try:
            save_fixture(
                url=item["url"],
                status_code=item["status_code"],
                text=item["text"],
                content=item["content"],
                json_data=item["json_data"],
                method=item["method"],
                request_body=item["request_body"],
                fixture_dir=item["fixture_dir"],
            )
            saved += 1
        except Exception as e:
            print(f"  save error for {item['url'][:60]}: {type(e).__name__}: {e}")
    print(f"Saved {saved} fixtures across owning packages.")

    if _failures:
        print("\nRequests that failed (not recorded):")
        for target, reason in _failures:
            print(f"  {target[:90]} -> {reason[:60]}")

    print(f"\nTotal fixtures on disk: {len(list_fixtures())}")
    await close_db()
    print("Done!")


if __name__ == "__main__":
    asyncio.run(main())
