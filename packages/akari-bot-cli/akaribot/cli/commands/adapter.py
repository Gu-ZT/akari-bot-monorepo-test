"""适配器与实例管理命令。

提供 ``akaribot adapter list``、``akaribot adapter peers`` 与 ``akaribot adapter instance add|remove``。
领域扫描与模板渲染位于 :mod:`akaribot.cli.adapter_store`。
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any, NoReturn

import tomlkit
import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table

from akaribot.cli import i18n
from akaribot.cli.adapter_store import (
    BOT_TABLE_PREFIX,
    CONFIG_ENV,
    EXIT_FAILURE,
    RENAME_NOTE,
    SECRET_TABLE_SUFFIX,
    AdapterInstanceConfig,
    AdapterRegistry,
    AdapterScan,
    CoreCall,
    CoreCallError,
    InstalledAdapter,
    base_config_path,
    base_header_lines,
    client_name_for,
    config_root,
    fetch_adapters,
    fetch_peers,
    fetch_schema,
    listen_endpoints,
    remove_instance_config,
    render_instance_config,
    resolve_client_name,
    scan_adapter_instances,
    spawn_core,
)
from akaribot.cli.instance import INSTANCE_ID_PATTERN
from akaribot.cli.ui import emit_json, open_adapter_instance

__all__ = [
    "CONFIG_ENV",
    "AdapterRegistry",
    "CoreCall",
    "CoreCallError",
    "InstalledAdapter",
    "app",
    "fetch_adapters",
    "fetch_peers",
    "instance_add",
    "instance_app",
    "instance_remove",
    "list_instances",
    "list_peers",
    "open_instance",
    "remove_instance_config",
    "spawn_core",
]

open_instance = open_adapter_instance


def fail(message: str, *, hint: str | None = None, code: int = EXIT_FAILURE) -> NoReturn:
    """打印错误信息并以非零码退出。

    :param message: 错误描述。
    :param hint: 可选的可执行提示。
    :param code: 进程退出码。
    """
    typer.secho(i18n.t("cli.adapter.fail_prefix", message=message), fg=typer.colors.RED, err=True)
    if hint:
        typer.secho(hint, fg=typer.colors.YELLOW, err=True)
    raise typer.Exit(code)


def warn(message: str) -> None:
    """打印警告信息。

    :param message: 警告描述。
    """
    typer.secho(i18n.t("cli.adapter.warn_prefix", message=message), fg=typer.colors.YELLOW, err=True)


def _client_name_summary(config: AdapterInstanceConfig, registry: AdapterRegistry) -> str:
    client_name, _ = client_name_for(config, registry)
    return i18n.t(
        "cli.adapter.instance.summary",
        platform=config.platform,
        instance=config.instance_id or i18n.t("cli.adapter.instance.default_id"),
        client_name=client_name,
        enabled=str(config.enabled).lower(),
    )


app = typer.Typer(help=i18n.t("cli.adapter.help"), no_args_is_help=True)
instance_app = typer.Typer(
    help=i18n.t("cli.adapter.instance.help", rename_note=RENAME_NOTE),
    no_args_is_help=True,
)


def _print_registry_note(registry: AdapterRegistry) -> None:
    if not registry.available:
        warn(i18n.t("cli.adapter.registry_unavailable", note=registry.note))
        warn(i18n.t("cli.adapter.registry_inferred"))


def _instance_rows(scan: AdapterScan, registry: AdapterRegistry) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for config in scan.instances:
        adapter = registry.adapters.get(config.platform)
        client_name, inferred = client_name_for(config, registry)
        endpoints = listen_endpoints(config.values, adapter.listen_fields if adapter is not None else ())
        rows.append(
            {
                "platform": config.platform,
                "instance_id": config.instance_id,
                "table": config.table,
                "secret_table": config.secret_table,
                "client_name": client_name,
                "client_name_inferred": inferred,
                "enable": config.enable,
                "enabled": config.enabled,
                "installed": adapter is not None if registry.available else None,
                "platform_name": adapter.platform_name if adapter is not None else "",
                "dist": adapter.dist if adapter is not None else "",
                "listen": [endpoint.display() for endpoint in endpoints],
                "path": str(config.path),
                "legacy": config.legacy_layout,
                "orphan": registry.available and adapter is None,
            }
        )
    return rows


def _issue_labels(row: Mapping[str, Any], registry: AdapterRegistry) -> list[str]:
    labels: list[str] = []
    if row["legacy"]:
        labels.append(i18n.t("cli.adapter.list.issue_legacy"))
    if registry.available and row["orphan"]:
        labels.append(i18n.t("cli.adapter.list.issue_orphan"))
    if row["enable"] is None:
        labels.append(i18n.t("cli.adapter.list.issue_enable_missing"))
    return labels


@app.command("list", help=i18n.t("cli.adapter.list.help"))
def list_instances(
    json_output: bool = typer.Option(False, "--json", help=i18n.t("cli.adapter.list.option_json")),
) -> None:
    """按平台分组列出全部适配器实例。"""
    instance = open_instance()
    scan = scan_adapter_instances(instance)
    registry = fetch_adapters(instance)
    rows = _instance_rows(scan, registry)
    if json_output:
        payload = {
            "instance_root": str(instance.root),
            "config_root": str(config_root(instance)),
            "registry_available": registry.available,
            "registry_note": registry.note,
            # 已安装但尚无实例配置的平台不出现在 instances 中，新增实例时需要完整的已安装清单。
            "installed_platforms": sorted(registry.adapters),
            "platform_name_missing": any(row["installed"] and row["client_name_inferred"] for row in rows),
            "legacy_layout": scan.legacy_layout,
            "instances": rows,
            "errors": list(scan.errors),
        }
        emit_json(payload)
        return

    console = Console()
    # 路径、平台名称与注释中可能出现方括号（IPv6 地址、TOML 表名），因此先转义再进入标记解析。
    console.print(i18n.t("cli.adapter.list.instance_root", path=escape(str(instance.root))))
    for error in scan.errors:
        console.print(f"[red]{escape(error)}[/red]")
    if not scan.instances:
        console.print(i18n.t("cli.adapter.list.empty"))
        console.print(i18n.t("cli.adapter.list.empty_hint"))
        _print_registry_note(registry)
        return

    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for row in rows:
        grouped[row["platform"]].append(row)
    inferred_any = any(row["installed"] and row["client_name_inferred"] for row in rows)
    for platform in sorted(grouped):
        adapter = registry.adapters.get(platform)
        if adapter is not None:
            suffix = i18n.t("cli.adapter.list.platform_suffix", name=adapter.display_name)
        else:
            suffix = (
                i18n.t("cli.adapter.list.not_installed")
                if registry.available
                else i18n.t("cli.adapter.list.registry_unavailable")
            )
        title = escape(f"{platform}{suffix}")
        table = Table(title=title, title_justify="left", box=None, pad_edge=False)
        for column in (
            i18n.t("cli.adapter.list.column_instance_id"),
            "client_name",
            "enable",
            i18n.t("cli.adapter.list.column_listen"),
            i18n.t("cli.adapter.list.column_notes"),
        ):
            table.add_column(column, overflow="fold")
        for row in grouped[platform]:
            if row["enable"] is None:
                enable_text = i18n.t("cli.adapter.list.enable_missing")
            elif row["enabled"]:
                enable_text = "[green]true[/green]"
            else:
                enable_text = "false"
            table.add_row(
                escape(row["instance_id"] or i18n.t("cli.adapter.instance.default_id")),
                escape(row["client_name"]),
                enable_text,
                escape(i18n.t("cli.common.list_separator").join(row["listen"]) or "—"),
                escape(i18n.t("cli.common.clause_separator").join(_issue_labels(row, registry))),
            )
        console.print(table)
    if scan.legacy_layout:
        console.print(i18n.t("cli.adapter.list.legacy_note"))
    if inferred_any:
        console.print(i18n.t("cli.adapter.list.inferred_note"))
    _print_registry_note(registry)


@app.command("peers", help=i18n.t("cli.adapter.peers.help"))
def list_peers(
    json_output: bool = typer.Option(False, "--json", help=i18n.t("cli.adapter.peers.option_json")),
) -> None:
    """查看 JobQueue 节点连接状态快照。"""
    instance = open_instance()
    payload = fetch_peers(instance, spawn=spawn_core)
    if json_output:
        emit_json(payload)
        return
    console = Console()
    if not payload.get("available"):
        note = str(payload.get("note") or "")
        console.print(escape(i18n.t("cli.adapter.peers.unavailable", note=note)))
        return
    peers = payload.get("peers")
    if not isinstance(peers, Sequence) or isinstance(peers, (str, bytes)) or not peers:
        console.print(i18n.t("cli.adapter.peers.empty"))
        return
    table = Table(title=i18n.t("cli.adapter.peers.table_title", count=len(peers)))
    table.add_column(i18n.t("cli.adapter.peers.column_peer"))
    table.add_column(i18n.t("cli.adapter.peers.column_service"))
    table.add_column(i18n.t("cli.adapter.peers.column_role"))
    table.add_column(i18n.t("cli.adapter.peers.column_state"))
    table.add_column(i18n.t("cli.adapter.peers.column_status"))
    for entry in peers:
        if not isinstance(entry, Mapping):
            continue
        online = bool(entry.get("online"))
        status_text = i18n.t("cli.adapter.peers.online" if online else "cli.adapter.peers.offline")
        table.add_row(
            escape(str(entry.get("peer_id") or "")),
            escape(str(entry.get("service") or "-")),
            escape(str(entry.get("role") or "-")),
            escape(str(entry.get("state") or "-")),
            status_text,
        )
    console.print(table)


@instance_app.command("add", help=i18n.t("cli.adapter.instance.add.help"))
def instance_add(
    platform: str = typer.Argument(..., help=i18n.t("cli.adapter.instance.arg_platform")),
    instance_id: str | None = typer.Argument(None, help=i18n.t("cli.adapter.instance.add.arg_instance_id")),
) -> None:
    """新建适配器实例配置。"""
    instance = open_instance()
    platform = platform.strip().lower()
    instance_id = (instance_id or "").strip()
    if instance_id and not INSTANCE_ID_PATTERN.fullmatch(instance_id):
        fail(
            i18n.t("cli.adapter.instance.add.invalid_id", instance_id=repr(instance_id)),
            hint=i18n.t("cli.adapter.instance.add.invalid_id_hint"),
        )

    registry = fetch_adapters(instance)
    if not registry.available:
        fail(i18n.t("cli.adapter.instance.registry_unavailable", note=registry.note))
    adapter = registry.adapters.get(platform)
    if adapter is None:
        installed = i18n.t("cli.common.list_separator").join(sorted(registry.adapters))
        installed = installed or i18n.t("cli.adapter.instance.none")
        fail(
            i18n.t("cli.adapter.instance.add.not_installed", platform=platform),
            hint=i18n.t("cli.adapter.instance.add.not_installed_hint", installed=installed),
        )

    base_table = adapter.base_table
    if not base_table.startswith(BOT_TABLE_PREFIX):
        fail(i18n.t("cli.adapter.instance.add.bad_table", platform=platform, table=base_table))
    table = base_table if not instance_id else f"{base_table}-{instance_id}"
    target = base_config_path(instance, table)
    client_name = resolve_client_name(adapter.display_name, instance_id)

    scan = scan_adapter_instances(instance)
    for existing in scan.instances:
        if existing.platform == platform and existing.instance_id == instance_id:
            fail(
                i18n.t("cli.adapter.instance.add.exists", table=existing.table, path=existing.path),
                hint=i18n.t("cli.adapter.instance.add.exists_hint"),
            )
    if target.exists():
        fail(
            i18n.t("cli.adapter.instance.add.target_exists", target=target),
            hint=i18n.t("cli.adapter.instance.add.target_exists_hint"),
        )

    try:
        fields = fetch_schema(instance, base_table)
    except CoreCallError as error:
        fail(i18n.t("cli.adapter.instance.add.template_unavailable", table=base_table, error=error))
    if not fields:
        fail(
            i18n.t("cli.adapter.instance.add.template_empty", platform=platform),
            hint=i18n.t("cli.adapter.instance.add.template_empty_hint"),
        )

    content = render_instance_config(
        fields, table, f"{table}{SECRET_TABLE_SUFFIX}", base_header_lines(instance, base_table)
    )
    try:
        tomlkit.parse(content)
    except ValueError as error:
        fail(i18n.t("cli.adapter.instance.add.invalid_toml", error=error))
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        target.write_text(content, encoding="utf-8")
    except OSError as error:
        fail(i18n.t("cli.adapter.instance.add.write_failed", target=target, error=error))

    console = Console()
    secret_table = f"{table}{SECRET_TABLE_SUFFIX}"
    console.print(i18n.t("cli.adapter.instance.add.created", target=escape(str(target))))
    console.print(escape(i18n.t("cli.adapter.instance.add.table_line", table=table, secret_table=secret_table)))
    console.print(escape(i18n.t("cli.adapter.instance.add.client_name_line", client_name=client_name)))
    console.print(i18n.t("cli.adapter.instance.add.enable_line"))
    if adapter.inferred_platform_name:
        console.print(i18n.t("cli.adapter.instance.add.inferred_note"))

    pending = [item for item in fields if item.needs_filling()]
    if pending:
        checklist = Table(
            title=i18n.t("cli.adapter.instance.add.checklist_title"), title_justify="left", box=None, pad_edge=False
        )
        for column in (
            i18n.t("cli.adapter.instance.add.column_table"),
            i18n.t("cli.adapter.instance.add.column_key"),
            i18n.t("cli.adapter.instance.add.column_type"),
            i18n.t("cli.adapter.instance.add.column_comment"),
        ):
            checklist.add_column(column, overflow="fold")
        for item in pending:
            section = secret_table if item.secret else table
            checklist.add_row(
                escape(section), escape(item.key), escape(item.type_name or "?"), escape(item.comment or "—")
            )
        console.print(checklist)
        console.print(i18n.t("cli.adapter.instance.add.next_steps"))
        for item in pending:
            console.print(escape(i18n.t("cli.adapter.instance.add.set_hint", field=item.key, table=table)))
        console.print(escape(i18n.t("cli.adapter.instance.add.enable_hint", table=table)))
    else:
        console.print(i18n.t("cli.adapter.instance.add.no_pending"))
        console.print(escape(f"  akaribot config set enable true --table {table}"))
    console.print(i18n.t("cli.adapter.instance.add.doctor_note"))


@instance_app.command("remove", help=i18n.t("cli.adapter.instance.remove.help"))
def instance_remove(
    platform: str = typer.Argument(..., help=i18n.t("cli.adapter.instance.arg_platform")),
    instance_id: str | None = typer.Argument(None, help=i18n.t("cli.adapter.instance.remove.arg_instance_id")),
    dry_run: bool = typer.Option(False, "--dry-run", help=i18n.t("cli.adapter.instance.remove.option_dry_run")),
) -> None:
    """移除适配器实例配置，保留场景与用户数据。"""
    instance = open_instance()
    platform = platform.strip().lower()
    instance_id = (instance_id or "").strip()
    scan = scan_adapter_instances(instance)
    registry = fetch_adapters(instance)
    match = next(
        (item for item in scan.instances if item.platform == platform and item.instance_id == instance_id), None
    )
    if match is None:
        available = i18n.t("cli.common.list_separator").join(
            _client_name_summary(item, registry) for item in scan.instances
        )
        available = available or i18n.t("cli.adapter.instance.none")
        target_name = instance_id or i18n.t("cli.adapter.instance.default_id")
        fail(
            i18n.t("cli.adapter.instance.remove.not_found", platform=platform, instance=target_name),
            hint=i18n.t("cli.adapter.instance.remove.not_found_hint", available=available),
        )

    client_name, _ = client_name_for(match, registry)
    console = Console()
    console.print(escape(i18n.t("cli.adapter.instance.remove.target", summary=_client_name_summary(match, registry))))
    console.print(escape(i18n.t("cli.adapter.instance.remove.config_file", path=match.path)))
    if match.enabled:
        warn(i18n.t("cli.adapter.instance.remove.enabled_warning"))

    if dry_run:
        console.print(i18n.t("cli.adapter.instance.remove.dry_run"))
        return

    try:
        removed_file = remove_instance_config(match)
    except (OSError, ValueError) as error:
        fail(i18n.t("cli.adapter.instance.remove.failed", path=match.path, error=error))
    if removed_file:
        console.print(escape(i18n.t("cli.adapter.instance.remove.file_removed", path=match.path)))
    else:
        console.print(escape(i18n.t("cli.adapter.instance.remove.table_removed", path=match.path, table=match.table)))

    console.print(escape(i18n.t("cli.adapter.instance.remove.keep_hint", client_name=client_name)))
    console.print(i18n.t("cli.adapter.instance.remove.recheck"))


app.add_typer(instance_app, name="instance")
