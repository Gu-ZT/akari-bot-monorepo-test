"""文档站点命令，提供目录查询、构建、预览、部署与清理功能。

业务实现均位于 :mod:`akaribot.cli.docs_engine`，该模块仅负责参数解析、确认、输出与退出码。
指定 ``--json`` 时，stdout 仅输出结果 JSON，提示与警告一律输出至 stderr。
"""

from __future__ import annotations

import contextlib
import shutil
import sys
import webbrowser
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer
from rich.markup import escape
from rich.table import Table

from akaribot.cli import i18n
from akaribot.cli.docs_engine.builder import build
from akaribot.cli.docs_engine.catalog import load_catalog
from akaribot.cli.docs_engine.config import CONFIG_FILENAME, DocsConfig, load_config
from akaribot.cli.docs_engine.deploy import DocsDeployError, get_provider
from akaribot.cli.docs_engine.dev import (
    DEBOUNCE_SECONDS,
    DEFAULT_DEV_PORT,
    LOCK_FILENAME,
    DevSession,
    lock_active,
    read_lock,
    read_lock_at,
)
from akaribot.cli.docs_engine.model import BuildResult, DocPackage, DocsError, ToolchainInfo
from akaribot.cli.docs_engine.server import StaticServer
from akaribot.cli.docs_engine.state import load_state, record_deploy
from akaribot.cli.docs_engine.theme import resolve_theme
from akaribot.cli.docs_engine.theme_sync import sync_theme_submodule
from akaribot.cli.docs_engine.toolchain import detect, ensure_toolchain
from akaribot.cli.instance import split_names
from akaribot.cli.ui import InstancePathOption, console, emit_json, err_console, fail, ok, require_instance, warn

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 4173
PROVIDER_NAMES = ("vercel", "s3")
DEFAULT_PROVIDER = "vercel"

JsonOption = Annotated[bool, typer.Option("--json", help=i18n.t("cli.docs.option_json"))]
YesOption = Annotated[bool, typer.Option("--yes", "-y", help=i18n.t("cli.common.yes_option"))]

app = typer.Typer(help=i18n.t("cli.docs.help"))


def _render_error(error: DocsError) -> str:
    # `i18n.t` 的形参名称为 `key`。引擎的 unknown_key 以 `key=` 传入参数，直接展开会与形参重名。
    params = dict(error.params)
    if "key" in params:
        params["name"] = params.pop("key")
    return i18n.t(error.key, **params)


def _fail(error: DocsError) -> NoReturn:
    fail(escape(_render_error(error)))


def _config_path(instance_root: Path) -> Path | None:
    path = Path(instance_root) / CONFIG_FILENAME
    return path if path.is_file() else None


def _config_payload(config: DocsConfig) -> dict[str, Any]:
    return {
        "path": str(path) if (path := _config_path(config.root)) else None,
        "site": {
            "title": config.site.title,
            "lang": config.site.lang,
            "base": config.base,
            "logo": config.site.logo,
            "avatar": config.site.avatar,
            "favicon": config.site.favicon,
            "command_prefix": config.site.command_prefix,
        },
        "locales": [{"tag": locale.tag, "label": locale.label, "title": locale.title} for locale in config.locales],
        "labels": dict(config.labels),
        "group_titles": dict(config.group_titles),
        "icons": dict(config.icons),
        "category_icons": dict(config.category_icons),
        "assets": dict(config.assets),
        "out_dir": str(config.out_dir),
        "theme": {"source": config.theme.source, "color": config.theme.color},
    }


def _toolchain_payload(info: ToolchainInfo) -> dict[str, Any]:
    return {
        "node": info.node,
        "npm": info.npm,
        "node_version": info.node_version,
        "npm_version": info.npm_version,
        "ready": info.ready,
        "detail": info.detail,
    }


def _package_payload(package: DocPackage) -> dict[str, Any]:
    return {
        "key": package.key,
        "group": package.group,
        "dist": package.dist,
        "name": package.name,
        "version": package.version,
        "title": package.title,
        "summary": package.summary,
        "order": package.order,
        "category": package.category,
        "category_order": package.category_order,
        "doc_path": str(package.doc_path),
        "logo": package.logo,
        "avatar": package.avatar,
        "editable": package.editable,
        "pages": [
            {
                "path": page.path,
                "title": page.title,
                "order": page.order,
                "description": page.description,
            }
            for page in package.pages
        ],
    }


def _build_payload(result: BuildResult) -> dict[str, Any]:
    return {
        "out_dir": str(result.out_dir),
        "packages": list(result.packages),
        "fingerprint": result.fingerprint,
        "reused": result.reused,
        "duration_ms": result.duration_ms,
        "log": result.log,
    }


def _build_detail(build_state: Mapping[str, Any] | None) -> str:
    if not build_state:
        return i18n.t("cli.docs.status.none")
    packages = build_state.get("packages")
    return i18n.t(
        "cli.docs.status.build_detail",
        at=build_state.get("generated_at") or i18n.t("cli.docs.status.none"),
        count=len(packages) if isinstance(packages, list) else 0,
        fingerprint=str(build_state.get("fingerprint") or "-")[:12],
    )


def _deploy_detail(deploy: Mapping[str, Any] | None) -> str:
    if not deploy:
        return i18n.t("cli.docs.status.none")
    return i18n.t(
        "cli.docs.status.deploy_detail",
        at=deploy.get("at") or i18n.t("cli.docs.status.none"),
        target=deploy.get("target") or "-",
        status=deploy.get("status") or "-",
    )


def _dev_detail(lock: Any, running: bool) -> str:
    if not running or lock is None:
        return i18n.t("cli.docs.status.dev_idle")
    return i18n.t(
        "cli.docs.status.dev_running",
        pid=lock.pid,
        url=f"http://{lock.host}:{lock.port}{lock.base}",
    )


def _state_parts(instance: Any) -> tuple[Mapping[str, Any] | None, list[Any]]:
    state = load_state(instance)
    build_state = state.get("build")
    deploys = state.get("deploys")
    return (
        build_state if isinstance(build_state, Mapping) else None,
        deploys if isinstance(deploys, list) else [],
    )


def _emit_json(payload: Mapping[str, Any], *, flush: bool = False) -> None:
    emit_json(payload, flush=flush)


_STAGE_KEYS = {
    "toolchain": "cli.docs.build.stage_toolchain",
    "generate": "cli.docs.build.stage_generate",
    "build": "cli.docs.build.stage_build",
    "server": "cli.docs.dev.stage_server",
}


def _write_stderr(line: str) -> None:
    sys.stderr.write(f"{line}\n")
    sys.stderr.flush()


def _print_stage(stage: str, *, as_json: bool) -> None:
    key = _STAGE_KEYS.get(stage)
    if key is None:
        return
    text = i18n.t(key)
    if as_json:
        _write_stderr(text)
        return
    console.print(escape(text), style="bold")


def _print_log_line(line: str, *, as_json: bool) -> None:
    if as_json:
        _write_stderr(line)
        return
    console.print(line, markup=False, highlight=False, soft_wrap=True)


def _render_event_error(payload: Any) -> str:
    if not isinstance(payload, Mapping):
        return i18n.t("cli.docs.error.dev_failed", reason="-")
    params = dict(payload.get("params") or {})
    return _render_error(DocsError(str(payload.get("key") or "cli.docs.error.dev_failed"), **params))


def _emit_dev_event(event: Mapping[str, Any], *, as_json: bool) -> None:
    if as_json:
        _emit_json(event, flush=True)
        return
    name = event.get("event")
    if name == "stage":
        _print_stage(str(event.get("stage")), as_json=False)
        return
    if name == "ready":
        console.print(escape(i18n.t("cli.docs.dev.ready", url=event.get("url"))))
        console.print(i18n.t("cli.docs.dev.watching"))
        return
    if name == "sync":
        written = int(event.get("written") or 0)
        removed = int(event.get("removed") or 0)
        if written or removed:
            console.print(
                escape(
                    i18n.t(
                        "cli.docs.dev.sync",
                        written=written,
                        removed=removed,
                        duration=int(event.get("duration_ms") or 0),
                    )
                )
            )
        return
    if name == "warn":
        _write_stderr(escape(i18n.t(f"cli.docs.dev.warn.{event.get('code')}", path=event.get("path", "-"))))
        return
    if name == "error":
        _write_stderr(escape(i18n.t("cli.docs.dev.warn.sync_failed", detail=_render_event_error(event.get("error")))))
        return
    if name == "stopped":
        console.print(i18n.t("cli.docs.dev.stopped"))


def _build_site(
    target: Any,
    *,
    as_json: bool,
    keys: list[str] | None = None,
    force: bool = False,
    offline: bool = False,
) -> BuildResult:
    return build(
        target,
        keys=keys,
        force=force,
        offline=offline,
        reporter=lambda stage: _print_stage(stage, as_json=as_json),
        log=lambda line: _print_log_line(line, as_json=as_json),
    )


def _confirm(text: str, *, as_json: bool) -> None:
    # click 会将交互确认的输入回显至 stdout，JSON 模式下将其重定向至 stderr，避免干扰结果 JSON 输出。
    if as_json:
        with contextlib.redirect_stdout(sys.stderr):
            typer.confirm(text, abort=True)
        return
    typer.confirm(text, abort=True)


def _filter_packages(packages: tuple[DocPackage, ...], query: str | None, kind: str | None) -> list[DocPackage]:
    needle = (query or "").strip().casefold()
    selected = [
        package
        for package in packages
        if (kind is None or package.group == kind)
        and (not needle or needle in f"{package.key}\n{package.title}\n{package.summary}".casefold())
    ]
    return selected


def _print_package_table(packages: list[DocPackage]) -> None:
    if not packages:
        console.print(i18n.t("cli.docs.list.empty"))
        return
    table = Table(title=i18n.t("cli.docs.list.header", count=len(packages)))
    table.add_column(i18n.t("cli.docs.list.column_key"))
    table.add_column(i18n.t("cli.docs.list.column_group"))
    table.add_column(i18n.t("cli.docs.list.column_category"))
    table.add_column(i18n.t("cli.docs.list.column_title"))
    table.add_column(i18n.t("cli.docs.list.column_version"))
    table.add_column(i18n.t("cli.docs.list.column_pages"))
    for package in packages:
        table.add_row(
            escape(package.key),
            escape(package.group),
            escape(package.category or "-"),
            escape(package.title),
            escape(package.version or "-"),
            str(len(package.pages)),
        )
    console.print(table)
    console.print(
        i18n.t(
            "cli.docs.list.summary",
            count=len(packages),
            pages=sum(len(package.pages) for package in packages),
        )
    )


@app.command("list", help=i18n.t("cli.docs.list.help"))
def list_docs(
    query: Annotated[str | None, typer.Option("--query", help=i18n.t("cli.docs.option_query"))] = None,
    kind: Annotated[str | None, typer.Option("--kind", help=i18n.t("cli.docs.option_kind"))] = None,
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """列出参与构建的包与页面，指定 ``--json`` 时同时输出配置、工具链与最新状态。"""
    target = require_instance(instance)
    try:
        config = load_config(target)
        theme = resolve_theme(config)
        catalog = load_catalog(
            target, labels=config.labels, locales=[locale.tag for locale in config.locales], summary=True
        )
        toolchain = detect(theme.node_major)
    except DocsError as error:
        _fail(error)
    selected = _filter_packages(catalog.packages, query, kind)
    build_state, deploys = _state_parts(target)
    warnings = list(catalog.warnings)
    if as_json:
        _emit_json(
            {
                "instance": str(target.root),
                "config": _config_payload(config),
                "toolchain": _toolchain_payload(toolchain),
                "packages": [_package_payload(package) for package in selected],
                "warnings": warnings,
                "build": dict(build_state) if build_state else None,
                "deploys": deploys,
                "instance_warnings": warnings,
            }
        )
        return
    _print_package_table(selected)
    for message in warnings:
        warn(escape(message))


@app.command("build", help=i18n.t("cli.docs.build.help"))
def build_docs(
    package: Annotated[list[str] | None, typer.Option("--package", help=i18n.t("cli.docs.option_package"))] = None,
    all_packages: Annotated[bool, typer.Option("--all", help=i18n.t("cli.docs.option_all"))] = False,
    force: Annotated[bool, typer.Option("--force", help=i18n.t("cli.docs.option_force"))] = False,
    offline: Annotated[bool, typer.Option("--offline", help=i18n.t("cli.docs.option_offline"))] = False,
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """生成站点源码并调用 VitePress 构建。

    默认构建全部参与构建的包，``--package`` 可多次指定或以逗号分隔以限定目标包。未指定 ``--json`` 时实时输出
    构建阶段与子进程日志。指定 ``--json`` 时，stdout 仅输出单行结果 JSON，构建日志保存在 ``log`` 字段并同步写入 stderr。
    """
    target = require_instance(instance)
    keys = None if all_packages else (split_names(package) or None)
    try:
        result = _build_site(target, as_json=as_json, keys=keys, force=force, offline=offline)
    except DocsError as error:
        _fail(error)
    if as_json:
        _emit_json({"ok": True, **_build_payload(result)})
        return
    if result.reused:
        ok(i18n.t("cli.docs.build.reused", count=len(result.packages)))
    else:
        ok(i18n.t("cli.docs.build.done", count=len(result.packages)))
    console.print(escape(i18n.t("cli.docs.build.summary", out_dir=result.out_dir, duration=result.duration_ms)))


@app.command("sync-theme", help=i18n.t("cli.docs.sync_theme.help"))
def sync_theme_docs(
    repo: Annotated[str | None, typer.Option("--repo", help=i18n.t("cli.docs.option_repo"))] = None,
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """将主题模板子模块（submodule）同步至远程最新提交。"""
    target = require_instance(instance)
    try:
        result = sync_theme_submodule(
            target.root,
            explicit_repo=repo,
            log=lambda line: _print_log_line(line, as_json=as_json),
        )
    except DocsError as error:
        _fail(error)
    if as_json:
        _emit_json(
            {
                "ok": True,
                "repo": str(result.repo),
                "path": str(result.path),
                "before": result.before,
                "after": result.after,
                "changed": result.changed,
                "log": result.log,
            }
        )
        return
    console.print(escape(i18n.t("cli.docs.sync_theme.repo", path=result.repo)))
    before = result.before[:12] if result.before else i18n.t("cli.docs.sync_theme.uninitialized")
    console.print(escape(i18n.t("cli.docs.sync_theme.before", commit=before)))
    console.print(escape(i18n.t("cli.docs.sync_theme.after", commit=result.after[:12] or "-")))
    key = "cli.docs.sync_theme.updated" if result.changed else "cli.docs.sync_theme.current"
    ok(i18n.t(key))


@app.command("install-deps", help=i18n.t("cli.docs.install_deps.help"))
def install_deps_docs(
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """仅安装主题所需的 Node 依赖，跳过站点生成。"""
    target = require_instance(instance)
    try:
        config = load_config(target)
        lock = read_lock(config)
        if lock_active(lock):
            raise DocsError("cli.docs.error.dev_locked", pid=lock.pid, port=lock.port)
        theme = resolve_theme(config)
        toolchain = detect(theme.node_major)
        if not toolchain.ready:
            raise DocsError("cli.docs.error.toolchain_missing", detail=toolchain.detail)
        docs_dir = ensure_toolchain(
            Path(target.root) / "cache",
            offline=False,
            theme=theme,
            log=lambda line: _print_log_line(line, as_json=as_json),
        )
    except DocsError as error:
        _fail(error)
    payload = {
        "ok": True,
        "theme": theme.name,
        "vitepress": theme.vitepress_version,
        "path": str(docs_dir),
        "toolchain": toolchain.detail,
    }
    if as_json:
        _emit_json(payload)
        return
    ok(i18n.t("cli.docs.install_deps.done", version=theme.vitepress_version))
    console.print(escape(i18n.t("cli.docs.install_deps.summary", path=docs_dir)))


@app.command("serve", help=i18n.t("cli.docs.serve.help"))
def serve_docs(
    host: Annotated[str, typer.Option("--host", help=i18n.t("cli.docs.option_host"))] = DEFAULT_HOST,
    port: Annotated[int, typer.Option("--port", help=i18n.t("cli.docs.option_port"))] = DEFAULT_PORT,
    open_browser: Annotated[bool, typer.Option("--open", help=i18n.t("cli.docs.option_open"))] = False,
    no_build: Annotated[bool, typer.Option("--no-build", help=i18n.t("cli.docs.option_no_build"))] = False,
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """构建站点并启动静态预览服务，持续运行直至按 Ctrl+C 终止。"""
    target = require_instance(instance)
    try:
        config = load_config(target)
    except DocsError as error:
        _fail(error)
    if not no_build:
        try:
            _build_site(target, as_json=as_json)
        except DocsError as error:
            _fail(error)
    site_dir = config.out_dir
    if not (site_dir / "index.html").is_file():
        fail(escape(i18n.t("cli.docs.error.not_built", path=site_dir)))
    server = StaticServer(site_dir, host=host, port=port)
    try:
        url = server.start()
    except OSError as error:
        fail(escape(i18n.t("cli.docs.error.serve_failed", detail=error)))
    if open_browser:
        webbrowser.open(url)
    if as_json:
        _emit_json({"event": "ready", "url": url, "mode": "static"}, flush=True)
    else:
        console.print(escape(i18n.t("cli.docs.serve.ready", url=url)))
        console.print(i18n.t("cli.docs.serve.summary"))
    try:
        server.wait()
    except KeyboardInterrupt:
        pass
    finally:
        server.stop()
    if as_json:
        _emit_json({"event": "stopped"})
    else:
        console.print(i18n.t("cli.docs.serve.stopped"))


@app.command("dev", help=i18n.t("cli.docs.dev.help"))
def dev_docs(
    host: Annotated[str, typer.Option("--host", help=i18n.t("cli.docs.option_host"))] = DEFAULT_HOST,
    port: Annotated[int, typer.Option("--port", help=i18n.t("cli.docs.option_port"))] = DEFAULT_DEV_PORT,
    open_browser: Annotated[bool, typer.Option("--open", help=i18n.t("cli.docs.option_open"))] = False,
    offline: Annotated[bool, typer.Option("--offline", help=i18n.t("cli.docs.option_offline"))] = False,
    interval: Annotated[float, typer.Option("--interval", help=i18n.t("cli.docs.option_interval"))] = DEBOUNCE_SECONDS,
    package: Annotated[list[str] | None, typer.Option("--package", help=i18n.t("cli.docs.option_package"))] = None,
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """监听文档与主题文件变更，在临时目录中运行 VitePress dev 服务，直至按 Ctrl+C 终止。

    指定 ``--package`` 时仅监听列出的包。指定端口被占用时自动改用系统分配的端口。指定 ``--json`` 时按行输出事件
    （``stage``、``sync``、``ready``、``warn``、``error``、``stopped``），子进程日志写入 stderr。
    """
    target = require_instance(instance)
    keys = split_names(package) or None
    session = DevSession(
        target,
        host=host,
        port=port,
        open_browser=open_browser,
        offline=offline,
        keys=keys,
        debounce=interval,
        emit=lambda event: _emit_dev_event(event, as_json=as_json),
        log=lambda line: _print_log_line(line, as_json=as_json),
    )
    try:
        session.run()
    except DocsError as error:
        _fail(error)


def _provider_name(config: DocsConfig) -> str:
    declared = config.deploy.get("provider")
    if isinstance(declared, str) and declared.strip():
        return declared.strip().lower()
    for name in PROVIDER_NAMES:
        if name in config.deploy:
            return name
    return DEFAULT_PROVIDER


def _provider_config(config: DocsConfig, name: str) -> Mapping[str, Any]:
    value = config.deploy.get(name, {})
    return value if isinstance(value, Mapping) else {}


@app.command("deploy", help=i18n.t("cli.docs.deploy.help"))
def deploy_docs(
    provider: Annotated[str | None, typer.Option("--provider", help=i18n.t("cli.docs.option_provider"))] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=i18n.t("cli.docs.option_dry_run"))] = False,
    delete: Annotated[bool, typer.Option("--delete", help=i18n.t("cli.docs.option_delete"))] = False,
    yes: YesOption = False,
    no_build: Annotated[bool, typer.Option("--no-build", help=i18n.t("cli.docs.option_no_build"))] = False,
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """将构建产物部署至 Vercel 或 S3。"""
    target = require_instance(instance)
    try:
        config = load_config(target)
    except DocsError as error:
        _fail(error)
    name = (provider or "").strip().lower() or _provider_name(config)
    if not no_build:
        try:
            _build_site(target, as_json=as_json)
        except DocsError as error:
            _fail(error)
    site_dir = config.out_dir
    if not (site_dir / "index.html").is_file():
        fail(escape(i18n.t("cli.docs.error.not_built", path=site_dir)))
    try:
        deploy_provider = get_provider(name, _provider_config(config, name), instance_root=target.root)
        plan = deploy_provider.plan(site_dir)
    except DocsDeployError as error:
        _fail(error)
    except DocsError as error:
        _fail(error)
    target_line = escape(i18n.t("cli.docs.deploy.target", label=plan.label, detail=plan.detail))
    if as_json:
        err_console.print(target_line)
    else:
        console.print(target_line)
    if not yes:
        confirm_key = "cli.docs.deploy.confirm_delete" if delete else "cli.docs.deploy.confirm"
        _confirm(
            i18n.t(confirm_key, label=plan.label, detail=plan.detail),
            as_json=as_json,
        )
    try:
        result = deploy_provider.deploy(site_dir, dry_run=dry_run, delete=delete)
    except DocsDeployError as error:
        _fail(error)
    except DocsError as error:
        _fail(error)
    if result.ok and not dry_run and not result.dry_run:
        record_deploy(target, plan.detail or plan.label, status="ok", detail=result.url or result.detail)
    payload = {
        "ok": result.ok,
        "provider": result.provider,
        "url": result.url,
        "detail": result.detail,
        "uploaded": result.uploaded,
        "deleted": result.deleted,
        "skipped": result.skipped,
        "dry_run": dry_run or result.dry_run,
    }
    if as_json:
        _emit_json(payload)
        return
    if dry_run or result.dry_run:
        console.print(
            i18n.t(
                "cli.docs.deploy.dry_run",
                uploaded=result.uploaded,
                deleted=result.deleted,
                skipped=result.skipped,
            )
        )
        return
    ok(escape(i18n.t("cli.docs.deploy.done", provider=result.provider, url=result.url or result.detail or "-")))
    console.print(
        i18n.t(
            "cli.docs.deploy.summary",
            uploaded=result.uploaded,
            deleted=result.deleted,
            skipped=result.skipped,
        )
    )


@app.command("status", help=i18n.t("cli.docs.status.help"))
def status_docs(
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """展示工具链、配置、参与构建的包以及最近的构建与部署记录。"""
    target = require_instance(instance)
    try:
        config = load_config(target)
        theme = resolve_theme(config)
        catalog = load_catalog(
            target, labels=config.labels, locales=[locale.tag for locale in config.locales], summary=True
        )
        toolchain = detect(theme.node_major)
    except DocsError as error:
        _fail(error)
    build_state, deploys = _state_parts(target)
    dev_lock = read_lock(config)
    dev_running = lock_active(dev_lock)
    keys = list(catalog.keys())
    if as_json:
        _emit_json(
            {
                "instance": str(target.root),
                "config": _config_payload(config),
                "theme": {
                    "source": theme.source,
                    "name": theme.name,
                    "version": theme.version,
                    "root": str(theme.root),
                    "digest": theme.digest,
                },
                "toolchain": _toolchain_payload(toolchain),
                "packages": {"count": len(keys), "keys": keys},
                "build": dict(build_state) if build_state else None,
                "deploys": deploys,
                "dev": {
                    "running": dev_running,
                    "pid": dev_lock.pid if dev_lock else None,
                    "port": dev_lock.port if dev_lock else None,
                    "base": dev_lock.base if dev_lock else None,
                },
            }
        )
        return
    console.print(i18n.t("cli.docs.status.title"))
    console.print(escape(i18n.t("cli.docs.status.instance", path=target.root)))
    console.print(escape(i18n.t("cli.docs.status.toolchain", detail=toolchain.detail or "-")))
    config_path = _config_path(target.root)
    console.print(escape(i18n.t("cli.docs.status.config", path=config_path or i18n.t("cli.docs.status.none"))))
    console.print(escape(i18n.t("cli.docs.status.site", title=config.site.title, lang=config.site.lang)))
    console.print(escape(i18n.t("cli.docs.status.theme", source=config.theme.source)))
    console.print(
        escape(
            i18n.t(
                "cli.docs.status.theme_resolved",
                name=theme.name,
                version=theme.version or "-",
                path=theme.root,
                digest=theme.digest[:12],
            )
        )
    )
    console.print(escape(i18n.t("cli.docs.status.base", base=config.base)))
    console.print(escape(i18n.t("cli.docs.status.out_dir", path=config.out_dir)))
    console.print(escape(i18n.t("cli.docs.status.dev", detail=_dev_detail(dev_lock, dev_running))))
    console.print(i18n.t("cli.docs.status.packages", count=len(keys)))
    console.print(escape(i18n.t("cli.docs.status.build", detail=_build_detail(build_state))))
    latest = deploys[-1] if deploys and isinstance(deploys[-1], Mapping) else None
    console.print(escape(i18n.t("cli.docs.status.deploy", detail=_deploy_detail(latest))))


@app.command("clean", help=i18n.t("cli.docs.clean.help"))
def clean_docs(
    yes: YesOption = False,
    as_json: JsonOption = False,
    instance: InstancePathOption = None,
) -> None:
    """删除实例的文档缓存目录 ``cache/docs``。"""
    target = require_instance(instance)
    path = target.root / "cache" / "docs"
    lock = read_lock_at(path / LOCK_FILENAME)
    if lock_active(lock):
        fail(escape(i18n.t("cli.docs.error.dev_locked", pid=lock.pid, port=lock.port)))
    if not path.exists():
        if as_json:
            _emit_json({"ok": True, "removed": False, "path": str(path)})
        else:
            ok(escape(i18n.t("cli.docs.clean.done", path=path)))
        return
    if not yes:
        _confirm(i18n.t("cli.docs.clean.confirm", path=path), as_json=as_json)
    shutil.rmtree(path)
    if as_json:
        _emit_json({"ok": True, "removed": True, "path": str(path)})
        return
    ok(escape(i18n.t("cli.docs.clean.done", path=path)))
