"""模块与适配器的 7 步安装流程及兼容性检查。

供 ``akaribot module add`` 与 ``akaribot migrate legacy`` 共用。
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence

from packaging.requirements import InvalidRequirement, Requirement
from packaging.specifiers import InvalidSpecifier, SpecifierSet
from rich.markup import escape

from akaribot.cli import i18n
from akaribot.cli import venv as engine
from akaribot.cli.instance import CliError, Instance
from akaribot.cli.ui import console, fail, ok, step, warn


def _join_list(items: Iterable[str]) -> str:
    return i18n.t("cli.common.list_separator").join(items)


def _report_placeholders(instance: Instance, snapshot: engine.ConfigSnapshot) -> int:
    changed = snapshot.changed_paths(instance)
    if changed:
        paths = _join_list(str(path.relative_to(instance.root)) for path in changed[:10])
        console.print(i18n.t("cli.module.install.config_changed", paths=paths))
    count = engine.count_placeholders(changed)
    if count:
        console.print(i18n.t("cli.module.install.placeholders_left", count=count))
    else:
        ok(i18n.t("cli.module.install.no_placeholders"))
    return count


def _rollback(instance: Instance, dist: str, snapshot: engine.ConfigSnapshot, runner: engine.CommandRunner) -> None:
    # 数据库迁移具备幂等性与向前兼容特性，回滚仅恢复配置与已安装包，并提示数据表已创建。
    warn(i18n.t("cli.module.install.rollback_start"))
    restored = snapshot.restore(instance)
    if restored:
        paths = _join_list(str(path.relative_to(instance.root)) for path in restored[:10])
        console.print(i18n.t("cli.module.install.config_restored", paths=paths))
    try:
        what = i18n.t("cli.venv_engine.what_uninstall_dist", dist=dist)
        runner.run_checked(
            engine.uninstall_argv(instance.python, [dist]),
            what=what,
            stream=True,
            env=engine.uv_environment(instance),
        )
    except CliError as exc:
        warn(str(exc))
    instance.invalidate()
    warn(i18n.t("cli.module.install.rollback_migration_kept"))


def _unmet_text(target: engine.InstallTarget, requirement: Requirement, info: engine.InstalledDist) -> str:
    return i18n.t(
        "cli.venv_engine.conflict_candidate_needs",
        dist=target.dist,
        requirement=requirement.name,
        specifier=requirement.specifier,
        version=info.version,
    )


def _plan_conflicts(
    instance: Instance,
    target: engine.InstallTarget,
    unmet: Sequence[tuple[Requirement, engine.InstalledDist]],
) -> list[str]:
    # 安装会同步升级或降级依赖（包含间接依赖），uv 求解时未纳入其他已安装包的约束，因此按安装计划逐条核对。
    try:
        completed = engine.CommandRunner().run(
            engine.dry_run_confirm_argv(instance.python, target.specs),
            env=engine.uv_environment(instance),
        )
    except CliError as exc:
        fail(str(exc))
    if completed.returncode != 0:
        reason = engine.summarize_uv_error(completed.stderr or completed.stdout or "")
        return [*(_unmet_text(target, requirement, info) for requirement, info in unmet), reason]
    changes = engine.planned_versions(f"{completed.stdout or ''}\n{completed.stderr or ''}")
    # 已安装包对待安装包的依赖要求由 dependency_conflicts 报告，此处跳过目标包自身。
    changes.pop(engine.canonical(target.dist), None)
    try:
        everything = engine.probe_environment(instance.python, all_distributions=True)
    except CliError as exc:
        fail(str(exc))
    broken = engine.requirements_broken_by(changes, everything)
    if broken:
        return [*(_unmet_text(target, requirement, info) for requirement, info in unmet), *broken]
    for requirement, info in unmet:
        console.print(
            "  ~ "
            + escape(
                i18n.t(
                    "cli.module.precheck.adjust",
                    dist=target.dist,
                    requirement=requirement.name,
                    specifier=requirement.specifier,
                    current=info.version,
                    version=changes.get(engine.canonical(requirement.name), "?"),
                )
            )
        )
    return []


def precheck(instance: Instance, target: engine.InstallTarget, *, force: bool) -> None:
    """检查待安装包与当前实例环境的 core API 及依赖兼容性。

    :param instance: 目标实例。
    :param target: 解析后的安装目标。
    :param force: 是否在存在冲突时仅告警并继续。
    """
    extra_names: list[str] = []
    for text in target.dependencies:
        try:
            extra_names.append(Requirement(text).name)
        except InvalidRequirement:
            continue
    try:
        installed_env = engine.probe_environment(instance.python, names=extra_names)
    except CliError as exc:
        fail(str(exc))

    problems: list[str] = []
    api_version = instance.api_version()
    if api_version is None:
        api_version = engine.probe_api_version(instance.python)
    if target.requires_core_api and api_version is not None:
        try:
            specifier = SpecifierSet(target.requires_core_api)
        except InvalidSpecifier:
            warn(i18n.t("cli.module.precheck.unparsable_api", dist=target.dist, spec=target.requires_core_api))
        else:
            if not specifier.contains(str(api_version)):
                problems.append(
                    i18n.t(
                        "cli.module.precheck.api_mismatch",
                        dist=target.dist,
                        spec=target.requires_core_api,
                        current=api_version,
                    )
                )
    elif target.requires_core_api and api_version is None:
        warn(i18n.t("cli.module.precheck.api_unknown"))

    problems.extend(engine.dependency_conflicts(target, installed_env))
    problems.extend(_plan_conflicts(instance, target, engine.unmet_dependencies(target, installed_env)))
    if problems:
        for problem in problems:
            console.print(f"[red]  × {escape(str(problem))}[/red]")
        related = engine.installed_api_requirements(target, installed_env)
        if related:
            items = i18n.t("cli.common.clause_separator").join(related)
            console.print(i18n.t("cli.module.precheck.installed_requirements", items=items))
        if not force:
            fail(i18n.t("cli.module.precheck.conflict"))
        warn(i18n.t("cli.module.precheck.force"))
    else:
        ok(i18n.t("cli.module.precheck.ok"))


def _installed_dists(instance: Instance) -> set[str]:
    # git 直接引用无法预先获知包名，通过对比安装前后的包列表识别新安装的包。
    try:
        return {engine.canonical(dist) for dist in instance.installed(refresh=True)}
    except CliError as exc:
        fail(str(exc))


def _dist_from_git_install(instance: Instance, before: set[str], *, requested: str) -> str:
    try:
        packages = instance.installed(refresh=True)
    except CliError as exc:
        fail(str(exc))
    added = sorted(dist for dist in packages if engine.canonical(dist) not in before)
    if requested:
        for dist in packages.values():
            if engine.canonical(dist.dist) == engine.canonical(requested):
                return dist.dist
    if len(added) == 1:
        return packages[added[0]].dist
    if not added:
        raise CliError(i18n.t("cli.module.git.nothing_added", dist=requested or "-"))
    raise CliError(i18n.t("cli.module.git.ambiguous", names=_join_list(added)))


def _check_git_api(instance: Instance, dist: str, *, runner: engine.CommandRunner) -> None:
    # git 来源在安装前无 manifest，安装后校验 core API 并在不兼容时回滚。
    package = instance.find_package(dist)
    if package is None or not package.requires_core_api:
        return
    api_version = instance.api_version() or engine.probe_api_version(instance.python)
    if api_version is None:
        warn(i18n.t("cli.module.precheck.api_unknown"))
        return
    try:
        specifier = SpecifierSet(package.requires_core_api)
    except InvalidSpecifier:
        warn(i18n.t("cli.module.precheck.unparsable_api", dist=package.dist, spec=package.requires_core_api))
        return
    if api_version in specifier:
        ok(i18n.t("cli.module.precheck.ok"))
        return
    console.print(
        f"[red]  × "
        f"{escape(i18n.t('cli.module.precheck.api_mismatch', dist=package.dist, spec=package.requires_core_api, current=api_version))}"
        f"[/red]"
    )
    try:
        runner.run_checked(
            engine.uninstall_argv(instance.python, [package.dist]),
            what=i18n.t("cli.venv_engine.what_uninstall_dist", dist=package.dist),
            stream=True,
        )
    except CliError as exc:
        warn(str(exc))
    instance.invalidate()
    fail(i18n.t("cli.module.git.rolled_back", dist=package.dist))


def install_package(
    instance: Instance,
    target: engine.InstallTarget,
    *,
    force: bool,
    dry_run: bool,
    verbose: bool,
    upgrade: bool = False,
) -> int:
    """执行 7 步包安装流程并返回新增配置中的占位符数量。

    :param instance: 目标实例。
    :param target: 解析后的安装目标。
    :param force: 是否忽略兼容性冲突继续安装。
    :param dry_run: 是否仅试运行。
    :param verbose: 是否原样传递 uv 详细输出。
    :param upgrade: 是否允许升级已有依赖。
    :return: 变更配置文件中的待填写占位符数量。
    """
    runner = engine.CommandRunner(dry_run=dry_run, verbose=verbose)
    step(1, 7, i18n.t("cli.module.install.step_resolve", dist=target.dist or target.specs[0], source=target.source))
    console.print(i18n.t("cli.module.install.specs_line", specs=" ".join(target.specs)))
    from_git = target.source == "git"
    step(2, 7, i18n.t("cli.module.install.step_precheck"))
    if dry_run:
        console.print(i18n.t("cli.module.dry_run_precheck"))
    elif from_git:
        console.print(i18n.t("cli.module.install.precheck_git"))
    else:
        precheck(instance, target, force=force)

    step(3, 7, i18n.t("cli.module.install.step_install", python=instance.python))
    before = _installed_dists(instance) if from_git and not dry_run else None
    try:
        runner.run_checked(
            engine.install_argv(instance.python, target.specs, upgrade=upgrade),
            what=i18n.t("cli.venv_engine.what_install_dist", dist=target.dist or target.specs[0]),
            env=engine.uv_environment(instance),
            stream=True,
        )
    except CliError as exc:
        fail(str(exc))
    if dry_run:
        console.print(i18n.t("cli.module.dry_run_skip_rest"))
        return 0
    instance.invalidate()
    dist = target.dist
    if before is not None:
        try:
            dist = _dist_from_git_install(instance, before, requested=target.dist)
        except CliError as exc:
            fail(str(exc))
        console.print(i18n.t("cli.module.git.resolved", dist=dist))
        if not force:
            _check_git_api(instance, dist, runner=runner)

    snapshot = engine.ConfigSnapshot.take(instance)
    step(4, 7, i18n.t("cli.module.install.step_config_sync"))
    try:
        engine.config_sync(instance, dist)
    except CliError as exc:
        warn(str(exc))
        _rollback(instance, dist, snapshot, runner)
        fail(i18n.t("cli.module.install.config_sync_failed", dist=dist))

    step(5, 7, i18n.t("cli.module.install.step_db_upgrade"))
    try:
        engine.db_upgrade(instance, dist)
    except CliError as exc:
        warn(str(exc))
        _rollback(instance, dist, snapshot, runner)
        fail(i18n.t("cli.module.install.db_upgrade_failed", dist=dist))

    step(6, 7, i18n.t("cli.module.install.step_notify"))
    notify = instance.notify_package_change("install", dist)
    if notify.attempted and not notify.delivered:
        warn(notify.detail)
        warn(i18n.t("cli.module.install.restart_needed"))
    else:
        console.print("  " + notify.detail)

    step(7, 7, i18n.t("cli.module.install.step_report"))
    return _report_placeholders(instance, snapshot)
