"""实例工作区位置与可编辑安装指针同步。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

import typer
from rich.table import Table

from akaribot.cli import i18n
from akaribot.cli import workspace as engine
from akaribot.cli.instance import (
    Instance,
    InstancePathOption,
    console,
    fail,
    ok,
    require_instance,
    warn,
)
from akaribot.cli.venv import find_workspace_root

app = typer.Typer(help=i18n.t("cli.workspace.help"))

JsonOption = Annotated[bool, typer.Option("--json", help=i18n.t("cli.common.json_option"))]
DryRunOption = Annotated[bool, typer.Option("--dry-run", help=i18n.t("cli.workspace.option.dry_run"))]
NoRelinkOption = Annotated[bool, typer.Option("--no-relink", help=i18n.t("cli.workspace.option.no_relink"))]
LinksOption = Annotated[bool, typer.Option("--links", help=i18n.t("cli.workspace.option.links"))]


def _scan_state(scan: engine.LinkScan) -> str:
    if scan.reason:
        return i18n.t(f"cli.workspace.links.{scan.reason}")
    if not scan.plans:
        return i18n.t("cli.workspace.links.none")
    return i18n.t(
        "cli.workspace.show.links_value",
        total=len(scan.plans),
        stale=len(scan.stale),
        unknown=len(scan.unknown),
    )


def _links_payload(scan: engine.LinkScan, *, items: bool) -> dict[str, object]:
    payload: dict[str, object] = {
        "site_packages": str(scan.site_packages) if scan.site_packages is not None else None,
        "reason": scan.reason,
        "total": len(scan.plans),
        "stale": len(scan.stale),
        "unknown": len(scan.unknown),
    }
    if items:
        payload["items"] = [
            {
                "dist": plan.dist,
                "from": str(plan.target) if plan.target is not None else None,
                "to": str(plan.wanted) if plan.wanted is not None else None,
                "state": plan.kind,
            }
            for plan in scan.plans
        ]
    return payload


@app.command("show", help=i18n.t("cli.workspace.show.help"))
def show(
    instance: InstancePathOption = None,
    as_json: JsonOption = False,
    links: LinksOption = False,
) -> None:
    """显示工作区根目录、目录是否存在，以及可编辑安装指针的同步状态。"""
    target = require_instance(instance)
    status = engine.workspace_status(target)
    if as_json:
        typer.echo(
            json.dumps(
                {
                    "instance": str(target.root),
                    "root": str(status.root) if status.root is not None else None,
                    "exists": status.exists,
                    "detected": str(status.detected) if status.detected is not None else None,
                    "links": _links_payload(status.scan, items=links),
                },
                ensure_ascii=False,
            )
        )
        return
    root = str(status.root) if status.root is not None else i18n.t("cli.workspace.show.unset")
    if status.root is not None and not status.exists:
        root = f"{root} {i18n.t('cli.workspace.show.missing')}"
    detected = str(status.detected) if status.detected is not None else i18n.t("cli.workspace.show.unset")
    table = Table(title=i18n.t("cli.workspace.show.title"), show_header=False, padding=(0, 2))
    table.add_row(i18n.t("cli.workspace.show.instance"), str(target.root))
    table.add_row(i18n.t("cli.workspace.show.root"), root)
    table.add_row(i18n.t("cli.workspace.show.detected"), detected)
    table.add_row(i18n.t("cli.workspace.show.links"), _scan_state(status.scan))
    console.print(table)
    if links:
        _print_links(status.scan)


def _print_links(scan: engine.LinkScan) -> None:
    if scan.site_packages is None:
        return
    table = Table(show_header=True, padding=(0, 2))
    table.add_column(i18n.t("cli.workspace.column_dist"), no_wrap=True)
    table.add_column(i18n.t("cli.workspace.column_state"), no_wrap=True)
    table.add_column(i18n.t("cli.workspace.column_from"))
    table.add_column(i18n.t("cli.workspace.column_to"))
    for plan in scan.plans:
        table.add_row(
            plan.dist,
            i18n.t(f"cli.workspace.links.state_{plan.kind}"),
            str(plan.target) if plan.target is not None else "",
            str(plan.wanted) if plan.wanted is not None else "",
        )
    if not scan.plans:
        table.add_row(i18n.t("cli.workspace.links.none"), "", "", "")
    console.print(table)


def _resolve_root(target: Instance, path: Path | None) -> tuple[Path, bool]:
    if path is not None:
        candidate = path.expanduser().resolve()
        if not candidate.is_dir():
            fail(i18n.t("cli.workspace.error.not_found", path=candidate))
        root = find_workspace_root(candidate)
        if root is None or root.resolve() != candidate:
            fail(i18n.t("cli.workspace.error.not_workspace", path=candidate))
        return root, False
    detected = engine.detect_workspace(target)
    if detected is None:
        fail(i18n.t("cli.workspace.error.detect_missing"))
    return detected, True


@app.command("set", help=i18n.t("cli.workspace.set.help"))
def set_workspace(
    instance: InstancePathOption = None,
    path: Annotated[Path | None, typer.Argument(help=i18n.t("cli.workspace.option.path"))] = None,
    dry_run: DryRunOption = False,
    no_relink: NoRelinkOption = False,
    as_json: JsonOption = False,
) -> None:
    """写入工作区根并同步 venv 中的可编辑安装指针。省略路径时从实例目录向上检测。"""
    target = require_instance(instance)
    root, detected = _resolve_root(target, path)
    try:
        result = engine.set_workspace(target, root, relink=not no_relink, dry_run=dry_run)
    except OSError as error:
        fail(i18n.t("cli.workspace.error.write_failed", error=error))
    if as_json:
        typer.echo(
            json.dumps(
                {
                    "instance": str(target.root),
                    "root": str(result.root),
                    "previous": str(result.previous) if result.previous is not None else None,
                    "detected": detected,
                    "changed": result.changed,
                    "saved": result.saved,
                    "dry_run": result.dry_run,
                    "relinked": len(result.rewritten),
                    "pending": len(result.scan.stale),
                    "links": _links_payload(result.scan, items=True),
                },
                ensure_ascii=False,
            )
        )
        return
    _report(result, detected=detected, no_relink=no_relink)


def _report(result: engine.SyncResult, *, detected: bool, no_relink: bool) -> None:
    if detected:
        console.print(i18n.t("cli.workspace.set.detected", root=result.root))
    if result.saved:
        ok(i18n.t("cli.workspace.set.updated", root=result.root))
    elif not result.changed:
        console.print(i18n.t("cli.workspace.set.unchanged", root=result.root))
    if result.dry_run:
        console.print(i18n.t("cli.workspace.set.dry_run"))
    if no_relink:
        warn(i18n.t("cli.workspace.set.skipped"))
        return
    if result.scan.reason:
        warn(_scan_state(result.scan))
    elif result.rewritten:
        ok(i18n.t("cli.workspace.set.relinked", count=len(result.rewritten)))
    elif result.scan.stale:
        ok(i18n.t("cli.workspace.set.pending", count=len(result.scan.stale)))
    else:
        ok(i18n.t("cli.workspace.set.nothing"))
    for plan in result.scan.unknown:
        warn(i18n.t("cli.workspace.set.unknown", dist=plan.dist, target=plan.target))
