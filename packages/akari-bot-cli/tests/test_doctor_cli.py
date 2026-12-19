"""``akaribot doctor`` 命令的本机检查、严格模式与 JSON 输出测试。"""

import io
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

from rich.console import Console
from typer.testing import CliRunner

from akaribot.cli import i18n
from akaribot.cli.adapter_store import CONFIG_ENV, AdapterRegistry, InstalledAdapter
from akaribot.cli.commands import doctor as doctor_command
from akaribot.testing import Tester, func_case


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


def _make_instance(root: Path, files: dict[str, str]):
    config_dir = root / "config"
    config_dir.mkdir(parents=True, exist_ok=True)
    (root / "akaribot.toml").write_text("", encoding="utf-8")
    for name, content in files.items():
        (config_dir / name).write_text(content, encoding="utf-8")
    return SimpleNamespace(root=root)


def _registry(*adapters: InstalledAdapter, available: bool = True) -> AdapterRegistry:
    return AdapterRegistry(adapters={item.name: item for item in adapters}, available=available)


def _invoke(instance, registry: AdapterRegistry, argv: list[str]):
    with (
        patch.dict(os.environ, {CONFIG_ENV: ""}),
        patch.object(doctor_command, "open_instance", return_value=instance),
        patch.object(doctor_command, "fetch_adapters", return_value=registry) as mocked_fetch,
    ):
        result = CliRunner().invoke(doctor_command.app, argv)
    return result, mocked_fetch.call_count


def _test_clean_instance_json_uses_local_implementation():
    registry = _registry(InstalledAdapter(name="telegram", credential_fields=("telegram_token",)))
    with TemporaryDirectory(prefix="akari-doctor-cli-") as raw:
        instance = _make_instance(
            Path(raw) / "instance",
            {
                "bot_telegram.toml": (
                    '[bot_telegram]\nenable = true\n[bot_telegram_secret]\ntelegram_token = "tok-a"\n'
                ),
            },
        )
        result, fetch_calls = _invoke(instance, registry, ["--json"])
    payload = json.loads(result.stdout)
    return (
        result.exit_code == 0
        and fetch_calls == 1
        and payload["implementation"] == i18n.t("cli.doctor.report.implementation_local")
        and payload["registry_available"] is True
        and payload["conflicts"] == []
        and payload["summary"] == {"error": 0, "warning": 0}
        and not hasattr(doctor_command, "fetch_core_conflicts")
    )


def _test_detects_port_credential_orphan_and_config_conflicts():
    registry = _registry(
        InstalledAdapter(name="telegram", credential_fields=("telegram_token",)),
        InstalledAdapter(name="web", listen_fields=("web_host", "web_port")),
    )
    with TemporaryDirectory(prefix="akari-doctor-cli-") as raw:
        instance = _make_instance(
            Path(raw) / "instance",
            {
                "bot_telegram.toml": (
                    '[bot_telegram]\nenable = true\n[bot_telegram_secret]\ntelegram_token = "same-token"\n'
                ),
                "bot_telegram-alt.toml": (
                    '[bot_telegram-alt]\nenable = true\n[bot_telegram-alt_secret]\ntelegram_token = "same-token"\n'
                ),
                "bot_web.toml": '[bot_web]\nenable = true\nweb_host = "127.0.0.1"\nweb_port = 6485\n',
                "bot_web-alt.toml": '[bot_web-alt]\nenable = true\nweb_host = "0.0.0.0"\nweb_port = 6485\n',
                "bot_kook.toml": "[bot_kook]\nenable = true\n",
                "bot_broken.toml": "[bot_broken\n",
            },
        )
        result, fetch_calls = _invoke(instance, registry, ["--json"])
    payload = json.loads(result.stdout)
    kinds = {item["kind"] for item in payload["conflicts"]}
    return (
        result.exit_code == 1
        and fetch_calls == 1
        and kinds == {"port", "credential", "orphan", "config"}
        and payload["summary"] == {"error": 3, "warning": 1}
    )


def _test_strict_treats_warnings_as_failure():
    registry = _registry(InstalledAdapter(name="telegram"))
    with TemporaryDirectory(prefix="akari-doctor-cli-") as raw:
        instance = _make_instance(
            Path(raw) / "instance",
            {"bot_kook.toml": "[bot_kook]\nenable = true\n"},
        )
        normal, _ = _invoke(instance, registry, ["--json"])
        strict, _ = _invoke(instance, registry, ["--json", "--strict"])
    payload = json.loads(normal.stdout)
    return normal.exit_code == 0 and strict.exit_code == 1 and payload["summary"] == {"error": 0, "warning": 1}


def _test_human_output_renders_summary():
    registry = _registry(InstalledAdapter(name="telegram"))
    buffer = io.StringIO()
    console = Console(file=buffer, width=400, force_terminal=False)
    with TemporaryDirectory(prefix="akari-doctor-cli-") as raw:
        instance = _make_instance(
            Path(raw) / "instance",
            {"bot_telegram.toml": "[bot_telegram]\nenable = true\n"},
        )
        with (
            patch.dict(os.environ, {CONFIG_ENV: ""}),
            patch.object(doctor_command, "open_instance", return_value=instance),
            patch.object(doctor_command, "fetch_adapters", return_value=registry),
            patch.object(doctor_command, "Console", lambda *args, **options: console),
        ):
            result = CliRunner().invoke(doctor_command.app, [])
    output = buffer.getvalue()
    return (
        result.exit_code == 0
        and i18n.t("cli.doctor.report.implementation_local") not in output
        and i18n.t("cli.doctor.report.summary", total=0, errors=0, warnings=0) in output
    )


@func_case
async def test_doctor_cli(tester: Tester):
    """cli.commands.doctor 多实例冲突检查测试"""
    _use_cli_locale()
    await tester.test(_test_clean_instance_json_uses_local_implementation, "正常实例仅使用 CLI 本机检查")
    await tester.test(
        _test_detects_port_credential_orphan_and_config_conflicts, "检测端口、登录信息、孤立与损坏配置冲突"
    )
    await tester.test(_test_strict_treats_warnings_as_failure, "指定 --strict 时警告触发非零退出码")
    await tester.test(_test_human_output_renders_summary, "常规文本输出包含摘要且不包含内部实现标识")
    return tester
