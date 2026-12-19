"""WebRender Fixture 捕获工具，按目标成员包保存抓取结果。"""

import asyncio
from pathlib import Path
from urllib.parse import quote

from akaribot.core.utils.http import get_url
from akaribot.testing.mock.webrender import save_webrender_fixture

REPO_ROOT = Path(__file__).resolve().parents[1]
MODULES_ROOT = REPO_ROOT / "packages" / "modules"

TARGETS = [
    (
        "https://webapi.lowiro.com/webapi/serve/static/bin/arcaea/apk/",
        "arcaea download 版本信息",
        MODULES_ROOT / "akari-bot-module-arcaea" / "tests" / "fixtures" / "webrender",
    ),
    (
        f"https://search.mcmod.cn/s?key={quote('创建')}",
        "mcmod 搜索结果页",
        MODULES_ROOT / "akari-bot-module-mcmod" / "tests" / "fixtures" / "webrender",
    ),
]


async def main():
    """抓取目标页面并写入所属成员包的 WebRender Fixture 目录。"""
    print("=" * 60)
    print("WebRender Fixture Capture Tool")
    print("=" * 60)

    saved = 0
    for url, note, fixture_dir in TARGETS:
        try:
            text = await get_url(url, timeout=30, attempt=2, logging_err_resp=False)
        except Exception as e:
            print(f"  FAIL     {note}: {type(e).__name__}: {str(e)[:60]}")
            continue
        path = save_webrender_fixture(url, text, fixture_dir=fixture_dir)
        saved += 1
        print(f"  CAPTURED {note}: {len(text)} chars -> {path.relative_to(REPO_ROOT)}")

    print(f"\nSaved {saved}/{len(TARGETS)} fixtures.")


if __name__ == "__main__":
    asyncio.run(main())
