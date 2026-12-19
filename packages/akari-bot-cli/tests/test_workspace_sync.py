"""工作区位置同步与可编辑安装指针改写测试。

克隆目录移动后，实例记录的工作区根目录与 venv 内的 pth、direct_url.json、RECORD 均指向旧路径。
用例在临时目录构造 2 个工作区与 1 个最小 venv，验证写入内容与试运行的只读行为。
"""

import base64
import hashlib
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from typer.testing import CliRunner

from akaribot.cli.commands import workspace as workspace_command
from akaribot.cli.instance import Instance, InstanceMeta
from akaribot.cli.workspace import scan_links, set_workspace, site_packages, workspace_status
from akaribot.testing import Tester, func_case

PACKAGE = "akari-bot-demo"


def _make_workspace(root: Path) -> Path:
    package = root / "packages" / PACKAGE
    package.mkdir(parents=True)
    (package / "pyproject.toml").write_text(
        f'[project]\nname = "{PACKAGE}"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    return package


def _record_row(path: Path, base: Path) -> str:
    data = path.read_bytes()
    digest = hashlib.sha256(data).digest()
    encoded = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return f"{path.relative_to(base).as_posix()},sha256={encoded},{len(data)}"


def _build_fixture(temp: str) -> tuple[Instance, Path, Path]:
    base = Path(temp).resolve()
    old_package = _make_workspace(base / "old-workspace")
    new_package = _make_workspace(base / "new-workspace")
    # 实例位于新工作区内，使自动检测可从实例目录向上定位该工作区。
    root = new_package.parents[1] / "instance"
    root.mkdir()
    meta = InstanceMeta.create(root, mode="workspace", workspace_root=str(old_package.parents[1]))
    meta.save()
    instance = Instance(root, meta=meta)
    site = instance.venv_dir / "lib" / f"python3.{sys.version_info.minor}" / "site-packages"
    site.mkdir(parents=True)
    assert site_packages(instance) == site
    pth = site / f"_editable_impl_{PACKAGE.replace('-', '_')}.pth"
    pth.write_text(f"{old_package}\n", encoding="utf-8")
    dist_info = site / f"{PACKAGE.replace('-', '_')}-0.1.0.dist-info"
    dist_info.mkdir()
    metadata = dist_info / "METADATA"
    metadata.write_text(f"Metadata-Version: 2.1\nName: {PACKAGE}\nVersion: 0.1.0\n", encoding="utf-8")
    direct_url = dist_info / "direct_url.json"
    direct_url.write_text(json.dumps({"url": old_package.as_uri(), "dir_info": {"editable": True}}), encoding="utf-8")
    record = dist_info / "RECORD"
    record.write_text(
        "\n".join([_record_row(pth, site), _record_row(direct_url, site), _record_row(metadata, site)]) + "\n"
    )
    shutil.rmtree(old_package.parents[1])
    return instance, old_package, new_package


def _test_scan_reports_moved_pointer():
    with TemporaryDirectory() as temp:
        instance, old_package, new_package = _build_fixture(temp)
        scan = scan_links(instance, new_package.parents[1])
        status = workspace_status(instance)
        return (
            len(scan.plans) == 1
            and [plan.kind for plan in scan.plans] == ["moved"]
            and len(scan.stale) == 1
            and len(status.scan.stale) == 1
            and status.root == old_package.parents[1]
            and status.exists is False
            and status.detected == new_package.parents[1]
        )


def _test_set_workspace_rewrites_pointers():
    with TemporaryDirectory() as temp:
        instance, old_package, new_package = _build_fixture(temp)
        result = set_workspace(instance, str(new_package.parents[1]))
        site = site_packages(instance)
        assert site is not None
        pth = site / f"_editable_impl_{PACKAGE.replace('-', '_')}.pth"
        dist_info = site / f"{PACKAGE.replace('-', '_')}-0.1.0.dist-info"
        direct_url = json.loads((dist_info / "direct_url.json").read_text(encoding="utf-8"))
        rows = [line.split(",") for line in (dist_info / "RECORD").read_text(encoding="utf-8").splitlines() if line]
        hashes_ok = all(
            row[1] == _record_row(site / row[0], site).split(",")[1]
            for row in rows
            if len(row) > 1 and row[1].startswith("sha256=")
        )
        return (
            result.saved is True
            and result.changed is True
            and len(result.rewritten) == 1
            and Path(InstanceMeta.load(instance.root).workspace_root) == new_package.parents[1]
            and pth.read_text(encoding="utf-8") == f"{new_package}\n"
            and direct_url["url"] == new_package.as_uri()
            and hashes_ok
            and str(old_package) not in pth.read_text(encoding="utf-8")
        )


def _test_dry_run_leaves_pointer_intact():
    with TemporaryDirectory() as temp:
        instance, old_package, new_package = _build_fixture(temp)
        site = site_packages(instance)
        assert site is not None
        pth = site / f"_editable_impl_{PACKAGE.replace('-', '_')}.pth"
        before = pth.read_text(encoding="utf-8")
        result = set_workspace(instance, str(new_package.parents[1]), dry_run=True)
        return (
            result.saved is False
            and result.changed is True
            and result.rewritten == ()
            and pth.read_text(encoding="utf-8") == before
            and InstanceMeta.load(instance.root).workspace_root == str(old_package.parents[1])
        )


def _test_unknown_pointer_is_reported():
    with TemporaryDirectory() as temp:
        instance, _old_package, new_package = _build_fixture(temp)
        site = site_packages(instance)
        assert site is not None
        ghost = site / "_editable_impl_akari_bot_ghost.pth"
        ghost.write_text(f"{Path(temp) / 'gone' / 'packages' / 'akari-bot-ghost'}\n", encoding="utf-8")
        scan = scan_links(instance, new_package.parents[1])
        ghost_plans = [plan for plan in scan.plans if plan.dist.startswith("akari-bot-ghost")]
        return (
            len(ghost_plans) == 1
            and ghost_plans[0].kind == "unknown"
            and ghost_plans[0].wanted is None
            and ghost.read_text(encoding="utf-8").startswith(str(Path(temp) / "gone"))
        )


def _invoke(instance, argv: list[str]):
    with patch.object(workspace_command, "require_instance", return_value=instance):
        return CliRunner().invoke(workspace_command.app, argv)


def _test_cli_show_reports_links():
    with TemporaryDirectory() as temp:
        instance, old_package, new_package = _build_fixture(temp)
        result = _invoke(instance, ["show", "--json", "--links"])
        payload = json.loads(result.stdout)
        return (
            result.exit_code == 0
            and payload["root"] == str(old_package.parents[1])
            and payload["exists"] is False
            and payload["detected"] == str(new_package.parents[1])
            and payload["links"]["stale"] == 1
            and payload["links"]["items"][0]["state"] == "moved"
        )


def _test_cli_set_dry_run_then_apply():
    with TemporaryDirectory() as temp:
        instance, _old_package, new_package = _build_fixture(temp)
        root = str(new_package.parents[1])
        dry = json.loads(_invoke(instance, ["set", root, "--dry-run", "--json"]).stdout)
        applied = json.loads(_invoke(instance, ["set", root, "--json"]).stdout)
        return (
            dry["saved"] is False
            and dry["relinked"] == 0
            and dry["pending"] == 1
            and applied["saved"] is True
            and applied["relinked"] == 1
            and applied["root"] == root
        )


@func_case
async def test_workspace_sync(tester: Tester):
    """cli.workspace 的指针扫描、改写与试运行行为测试"""
    await tester.test(_test_scan_reports_moved_pointer, "扫描将旧目标不存在的指针判定为 moved")
    await tester.test(_test_set_workspace_rewrites_pointers, "写入工作区根目录并改写 pth、direct_url 与 RECORD")
    await tester.test(_test_dry_run_leaves_pointer_intact, "试运行保持原有指针文件不变")
    await tester.test(_test_unknown_pointer_is_reported, "工作区外的旧目标判定为 unknown 状态")
    await tester.test(_test_cli_show_reports_links, "show --json 返回工作区状态与逐条指针信息")
    await tester.test(_test_cli_set_dry_run_then_apply, "命令行 set 支持试运行与实际写入")
    return tester
