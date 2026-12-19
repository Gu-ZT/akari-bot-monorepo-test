"""Satori 适配器导入隔离单元测试。"""

import subprocess
import sys

from akaribot.testing import Tester, func_case

_FORBIDDEN_CHAT_ADAPTER_MODULES = (
    "akaribot.core.utils.web_render",
    "akaribot.core.queue.server",
    "playwright",
    "tortoise",
    "asyncmy",
)


def _run_isolated_import_guard(script: str, forbidden: tuple[str, ...]) -> bool:
    check_script = (
        "import sys\n"
        f"{script}\n"
        f"forbidden = {forbidden!r}\n"
        "loaded = [\n"
        "    prefix for prefix in forbidden\n"
        "    if any(name == prefix or name.startswith(prefix + '.') for name in sys.modules)\n"
        "]\n"
        "assert not loaded, f'unexpected modules loaded: {loaded}'\n"
    )
    probe = subprocess.run(
        [sys.executable, "-c", check_script],
        capture_output=True,
        timeout=30,
        check=False,
    )
    return probe.returncode == 0


def _test_satori_imports_skip_orm_modules() -> bool:
    script = (
        "from unittest.mock import patch\n"
        "from akaribot.adapters.satori.config import SatoriConfig\n"
        "with patch.object(SatoriConfig, 'enable', False, create=True):\n"
        "    import akaribot.adapters.satori.bot\n"
    )
    return _run_isolated_import_guard(script, _FORBIDDEN_CHAT_ADAPTER_MODULES)


@func_case
async def test_satori_platform(tester: Tester):
    """Satori 适配器导入隔离测试。"""
    await tester.test(_test_satori_imports_skip_orm_modules, "Satori 适配器导入隔离 ORM 与重型模块")
    return tester
