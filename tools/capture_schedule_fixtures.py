"""定时任务 Fixture 捕获工具，按任务所属成员包保存 HTTP 与 WebRender 录制数据。"""

import asyncio
import inspect
import json
import sys
from pathlib import Path

from akaribot.testing.mock.database import close_db, init_db
from akaribot.testing.mock.fixtures import save_fixture
from akaribot.testing.mock.http import digest_request_body
from akaribot.testing.mock.loader import load_modules
from akaribot.testing.mock.random import Random
from akaribot.testing.mock.scheduler import get_scheduled_tasks
from akaribot.testing.mock.webrender import save_webrender_fixture

REPO_ROOT = Path(__file__).resolve().parents[1]

# 此类模块的定时任务无法在录制环境中生成有效 Fixture，跳过以避免超时等待。
SKIPPED = {
    "weekly-rss": "抓取页数多且需要图片渲染，耗时过长",
    # 该模块在 ip_country 未配置时会直接退出。
    "mcbv-rss": "依赖 Google Play 网页抓取，测试环境中直接退出",
    "wiki-bot": "需要真实 Wiki 机器人账号的登录信息",
}

_http: dict[tuple, dict] = {}
_render: dict[tuple[Path, str], str] = {}


def _normalize(result):
    if isinstance(result, bytes):
        return "", None, result
    if isinstance(result, str):
        return result, None, b""
    try:
        return json.dumps(result, ensure_ascii=False), result, b""
    except (TypeError, ValueError):
        return str(result), None, b""


def _resolve_task_package_dir(task: dict) -> Path | None:
    func = inspect.unwrap(task["function"])
    try:
        file_path = Path(inspect.getfile(func)).resolve()
    except (OSError, TypeError):
        return None
    for parent in file_path.parents:
        if (parent / "pyproject.toml").is_file():
            return parent
        if parent == REPO_ROOT:
            break
    return None


async def main():
    """运行选中的定时任务并保存录制的 HTTP 与 WebRender Fixture。"""
    wanted = sys.argv[1:]

    print("=" * 60)
    print("Schedule Fixture Capture Tool")
    print("=" * 60)

    await init_db()
    await load_modules(show_logs=False, monkey_patches={"Random": Random()}, load_fixtures=False)

    import akaribot.core.utils.http as http_module
    from akaribot.core.utils.web_render import web_render

    original_request = http_module.request_url
    original_source = web_render.source
    active_pkg_dir: list[Path | None] = [None]

    async def capturing_request(url, method="GET", **kwargs):
        result = await original_request(url, method=method, **kwargs)
        pkg_dir = active_pkg_dir[0]
        if pkg_dir is None:
            return result
        body = kwargs.get("data")
        text, json_data, content = _normalize(result)
        key = (pkg_dir.resolve(), url, method.upper(), digest_request_body(body))
        _http[key] = {
            "fixture_dir": pkg_dir / "tests" / "fixtures" / "http",
            "url": url,
            "method": method,
            "status_code": kwargs.get("status_code") or 200,
            "text": text,
            "json_data": json_data,
            "content": content,
            "request_body": body,
        }
        print(f"    http   [{method}] {url[:90]} ({len(content) or len(text)} bytes)")
        return result

    async def capturing_source(options, *args, **kwargs):
        url = getattr(options, "url", None)
        pkg_dir = active_pkg_dir[0]
        if not url or pkg_dir is None:
            return None
        try:
            text = await original_request(url, method="GET", timeout=30, attempt=1, logging_err_resp=False)
        except Exception as e:
            print(f"    render FAIL {url[:80]} -> {type(e).__name__}")
            return None
        if isinstance(text, bytes):
            text = text.decode("utf-8", errors="replace")
        _render[(pkg_dir.resolve(), url)] = text
        print(f"    render {url[:90]} ({len(text)} chars)")
        return text

    http_module.request_url = capturing_request
    web_render.source = capturing_source

    try:
        for task in get_scheduled_tasks():
            name = task["module_name"]
            if wanted and name not in wanted:
                continue
            if name in SKIPPED:
                print(f"\n>> {name}: SKIPPED ({SKIPPED[name]})")
                continue
            pkg_dir = _resolve_task_package_dir(task)
            if pkg_dir is None:
                print(f"\n>> {name}: SKIPPED (无法定位所属成员包)")
                continue
            active_pkg_dir[0] = pkg_dir
            print(f"\n>> {name} ({pkg_dir.relative_to(REPO_ROOT)})")
            try:
                await asyncio.wait_for(task["function"](), timeout=120)
            except asyncio.TimeoutError:
                print("    task timed out")
            except Exception as e:
                print(f"    task raised {type(e).__name__}: {str(e)[:70]}")
    finally:
        http_module.request_url = original_request
        web_render.source = original_source

    print(f"\n{'=' * 60}")
    for item in _http.values():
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
    for (pkg_dir, url), text in _render.items():
        save_webrender_fixture(url, text, fixture_dir=pkg_dir / "tests" / "fixtures" / "webrender")

    print(f"Saved {len(_http)} HTTP fixtures and {len(_render)} WebRender fixtures across owning packages.")
    await close_db()


if __name__ == "__main__":
    asyncio.run(main())
