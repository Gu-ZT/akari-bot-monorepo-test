"""core.api 延迟加载与公开导出完整性测试。"""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

from akaribot.testing import Tester, func_case


def _test_all_matches_lazy_modules_and_dir():
    from akaribot.core import api
    from akaribot.core.api import adapters, base

    assert set(base.__all__) == set(base._LAZY_INDEX)
    assert set(adapters.__all__) == set(adapters._LAZY_INDEX)
    assert set(api.__all__) == {"__api_version__", *base.__all__}
    assert dir(api) == sorted(api.__all__)
    assert dir(base) == sorted(base.__all__)
    assert dir(adapters) == sorted(adapters.__all__)

    for module in (api, base, adapters):
        try:
            getattr(module, "_nonexistent_public_symbol_")
        except AttributeError:
            pass
        else:
            return False
    return True


def _test_all_public_symbols_resolve_and_cache():
    from akaribot.core import api
    from akaribot.core.api import adapters, base

    assert isinstance(api.__api_version__, int)
    assert "__api_version__" in vars(api)

    for name in base.__all__:
        value = getattr(api, name)
        assert value is getattr(base, name)
        assert name in vars(api)
        assert name in vars(base)

    optional_s3 = {"S3Storage", "S3StorageAPI"}
    for name in adapters.__all__:
        try:
            value = getattr(adapters, name)
        except ImportError:
            if name not in optional_s3:
                return False
            continue
        assert value is vars(adapters)[name]
    return True


def _test_lazy_import_skips_heavy_subsystems():
    forbidden_api = [
        "akaribot.core.utils.web_render",
        "playwright",
        "tortoise",
        "asyncmy",
        "apscheduler",
        "PIL",
        "akaribot.core.queue.server",
        "akaribot.core.loader",
        "akaribot.core.registry",
    ]
    forbidden_adapters = [
        "akaribot.core.utils.web_render",
        "playwright",
        "tortoise",
        "akaribot.core.queue.server",
        "boto3",
    ]
    code_api = (
        "import json, sys\n"
        "from akaribot.core.api import Info\n"
        f"loaded = [m for m in {forbidden_api!r} if m in sys.modules]\n"
        "print(json.dumps({'has_info': Info is not None, 'loaded': loaded}))\n"
    )
    code_adapters = (
        "import json, sys\n"
        "from akaribot.core.api.adapters import Features\n"
        f"loaded = [m for m in {forbidden_adapters!r} if m in sys.modules]\n"
        "print(json.dumps({'has_features': Features is not None, 'loaded': loaded}))\n"
    )
    with tempfile.TemporaryDirectory(prefix="akari_api_lazy_") as raw:
        root = Path(raw)
        code_bare_version = (
            "import json, os\n"
            f"os.environ['AKARI_INSTANCE_DIR'] = {str(root)!r}\n"
            f"os.environ['AKARI_CONFIG_PATH'] = {str(root / 'config')!r}\n"
            "from akaribot.core.api import __api_version__, adapters\n"
            "print(json.dumps({'version': __api_version__, 'has_adapters': hasattr(adapters, '__all__')}))\n"
        )
        for script, expected in (
            (code_api, {"has_info": True, "loaded": []}),
            (code_adapters, {"has_features": True, "loaded": []}),
            (code_bare_version, {"version": 1, "has_adapters": True}),
        ):
            result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                raise AssertionError(result.stderr or result.stdout)
            if json.loads(result.stdout) != expected:
                return False
    return True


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


def _test_core_api_imports_skip_heavy_modules() -> bool:
    info_ok = _run_isolated_import_guard(
        "from akaribot.core.api import Info",
        _FORBIDDEN_CHAT_ADAPTER_MODULES,
    )
    adapters_ok = _run_isolated_import_guard(
        "from akaribot.core.api.adapters import Features",
        _FORBIDDEN_CHAT_ADAPTER_MODULES,
    )
    return info_ok and adapters_ok


@func_case
async def test_api_lazy(tester: Tester):
    """core.api 延迟加载测试"""
    await tester.test(_test_all_matches_lazy_modules_and_dir, "导出清单与延迟索引及 dir() 保持一致")
    await tester.test(_test_all_public_symbols_resolve_and_cache, "公开导出按需解析并缓存至模块命名空间")
    await tester.test(_test_lazy_import_skips_heavy_subsystems, "按需导入轻量符号不加载重型子系统")
    await tester.test(_test_core_api_imports_skip_heavy_modules, "core.api 按需导入隔离重型模块")
    return tester
