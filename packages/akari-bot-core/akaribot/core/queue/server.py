"""服务端 RPC 实现。调用签名与编码由共享接口定义统一管理。"""

import asyncio
import re
import time
from hashlib import sha256
from typing import TYPE_CHECKING, Any, Literal

from packaging.utils import canonicalize_name

from akaribot.core.alive import Alive
from akaribot.core.builtins.bot.accessor import get_bot
from akaribot.core.builtins.filter import reload_filter_words as reload_badword_rules
from akaribot.core.builtins.message.chain import MessageChain, MessageNodes
from akaribot.core.builtins.message.internal import I18NContext
from akaribot.core.builtins.parser.command import CommandParser
from akaribot.core.builtins.parser.message import parser
from akaribot.core.builtins.session.info import EventInfo, SessionInfo
from akaribot.core.builtins.session.lock import ExecutionLockList
from akaribot.core.builtins.session.tasks import SessionTaskManager
from akaribot.core.builtins.utils import command_prefix
from akaribot.core.constants import Info
from akaribot.core.constants.path import assets_path
from akaribot.core.config.base import CoreConfig
from akaribot.core.i18n import Locale
from akaribot.core.loader import ModulesManager
from akaribot.core.logger import Logger
from akaribot.core.registry import PackageEntry, PackageRegistry
from akaribot.core.smtp import send_report
from akaribot.core.utils.bash import run_sys_command
from akaribot.core.utils.web_render import (
    ElementScreenshotOptions,
    PageScreenshotOptions,
    SourceOptions,
    StatusOptions,
    check_web_render_status,
    close_web_render,
    enable_web_render,
    init_web_render,
    web_render,
)
from .base import JobQueueBase
from .contracts import PlatformAPI, ProcessAPI, ServerAPI
from .diagnostics import collect_self_usage, gather_process_usage, usage_payload
from .errors import RpcUnavailableError
from .reporting import report_rpc_error

if TYPE_CHECKING:
    from .peer import ServiceRoute


class JobQueueServer(JobQueueBase):
    """服务端 RPC 处理方及其生命周期。"""

    @classmethod
    async def ensure_target_available(cls, target: str, route: "ServiceRoute | None" = None) -> None:
        """以节点注册表为准判断客户端或实例是否仍可接收新任务。"""
        if target in ("Server", cls.name):
            return
        from .peer import PeerSelector

        # ServiceRoute 已在入队前从节点注册表选中了 ready 实例，直接复用该结果，避免重复查询。
        if route is not None and target != route.service:
            return
        resolve_cached = getattr(cls.registry, "resolve_cached", None)
        if route is not None:
            selector = PeerSelector(
                roles=(route.role,) if route.role else (),
                services=(route.service,),
            )
            records = resolve_cached(selector) if resolve_cached is not None else None
            if records is None:
                records = await cls.registry.resolve(selector)
        else:
            peer_selector = PeerSelector.peer(target)
            service_selector = PeerSelector.service(target)
            records = resolve_cached(peer_selector) if resolve_cached is not None else None
            if records is None and resolve_cached is not None:
                records = resolve_cached(service_selector)
            if records is None:
                records = await cls.registry.resolve(peer_selector)
                if not records:
                    records = await cls.registry.resolve(service_selector)
        if records:
            for record in records:
                cls._update_peer_cache(record.snapshot())
            return
        raise RpcUnavailableError(f"Client or peer {target} is offline.", target=target)

    @classmethod
    async def report_error(cls, method: str, details: str) -> None:
        await report_rpc_error(cls, method, details)


_recent_reports: dict[str, float] = {}


@ServerAPI.report_error.bind(JobQueueServer)
async def report_error(method: str, details: str) -> None:
    # Reporting itself may fail at the platform. Deduplicate before submitting
    # another send, so identical SDK failures cannot create a reporting loop.
    now = time.monotonic()
    expired = [key for key, timestamp in _recent_reports.items() if now - timestamp > 60]
    for key in expired:
        del _recent_reports[key]
    fingerprint = sha256(f"{method}\n{details}".encode()).hexdigest()
    if fingerprint in _recent_reports:
        return
    if len(_recent_reports) >= 128:
        del _recent_reports[next(iter(_recent_reports))]
    _recent_reports[fingerprint] = now

    async def send_to_report_target(session, _report) -> None:
        details_chain = await get_bot().Hook.trigger(
            "parser_errors.format_error_detail",
            session_info=session,
            args={"text": details.strip()},
        )
        await ServerAPI.direct_message.submit(
            session,
            MessageChain.assign(I18NContext("error.message.report", command=method, disable_joke=True)) + details_chain,
            disable_secret_check=True,
        )

    await send_report(
        [],
        subject=str(I18NContext("smtp.report.subject.error.rpc", method=method)),
        body=f"{str(I18NContext('error.message.report', command=method))}\n{details.strip()}",
        direct_sender=send_to_report_target,
        targets=CoreConfig.report_targets,
    )


@ServerAPI.post_next_hop.bind(JobQueueServer)
async def post_next_hop(next_hops: list[str], message: MessageChain | MessageNodes, module_name: str = "") -> bool:
    """解析备用会话并传递给对应平台。每次转发后候选项减少一项。"""
    bot = get_bot()
    remaining = list(next_hops)
    while remaining:
        target_id = remaining.pop(0)
        session_info = await bot.fetch_target(target_id)
        if not session_info:
            Logger.warning(f"Failed to fetch next hop {target_id}, skipping to the one after it.")
            continue
        if not Alive.is_alive(session_info.client_name):
            Logger.warning(f"Client {session_info.client_name} is offline, skipping next hop {target_id}.")
            continue
        session_info.next_hops = remaining
        Logger.info(f"Post message failed, falling back to next hop {target_id}.")
        try:
            await PlatformAPI.post_message.submit(session_info, message, module_name)
        except RpcUnavailableError:
            continue
        return True
    Logger.warning("Post message failed on every hop of the channel.")
    return False


@ServerAPI.receive_message.bind(JobQueueServer)
async def receive_message(session_info: SessionInfo) -> None:
    await parser(await get_bot().MessageSession.from_session_info(session_info))


@ServerAPI.receive_event.bind(JobQueueServer)
async def receive_event(event_info: EventInfo) -> None:
    await event_info.refresh_info()
    await ModulesManager.dispatch_event(event_info)


@ServerAPI.trigger_hook.bind(JobQueueServer)
async def trigger_hook(module_or_hook_name: str, session_info: SessionInfo | None = None, **kwargs: Any) -> Any:
    if session_info is not None:
        await session_info.refresh_info()
    result = await get_bot().Hook.trigger(module_or_hook_name, session_info=session_info, args=kwargs)
    Logger.trace(f"Trigger hook {module_or_hook_name} with args {kwargs}, result: {result}, type: {type(result)}")
    return result


@ServerAPI.direct_message.bind(JobQueueServer)
async def direct_message(
    session_info: SessionInfo, message: MessageChain | MessageNodes, disable_secret_check: bool = True
) -> None:
    await session_info.refresh_info()
    await get_bot().send_direct_message(session_info, message, disable_secret_check=disable_secret_check)


@ServerAPI.get_bot_version.bind(JobQueueServer)
async def get_bot_version() -> str | None:
    version_path = assets_path / ".version"
    if version_path.exists():
        return version_path.read_text()
    returncode, commit_hash, _ = await run_sys_command(["git", "rev-parse", "HEAD"])
    return f"git:{commit_hash}" if returncode == 0 else None


@ServerAPI.get_web_render_status.bind(JobQueueServer)
async def get_web_render_status() -> bool:
    return await check_web_render_status()


# 渲染测试的单次响应上限（截图按张数、源码按字符数截断），避免响应体超出 WebUI 处理能力。
# 超限时仅截断返回内容，仍按正常响应处理。
WEB_RENDER_TEST_MAX_IMAGES = 16
WEB_RENDER_TEST_MAX_SOURCE_CHARS = 200_000
# 渲染测试允许直接传递的字段。未列出的键一律忽略，避免任意参数进入依赖库的选项模型。
WEB_RENDER_TEST_SCREENSHOT_KEYS = (
    "url",
    "content",
    "css",
    "width",
    "height",
    "locale",
    "output_type",
    "output_quality",
    "counttime",
    "stealth",
    "wait_until",
    "wait_after_load",
    "dark_mode",
)
WEB_RENDER_TEST_SOURCE_KEYS = ("url", "locale", "stealth", "wait_until", "wait_after_load", "raw_text")


def _web_render_status_payload(status: dict | None) -> dict | None:
    # `contexts_open_sorted` 以 BrowserContext 对象为键，无法序列化，采用按出现顺序编号的列表。
    if not isinstance(status, dict):
        return None
    contexts = []
    raw_contexts = status.get("contexts_open_sorted")
    if isinstance(raw_contexts, dict):
        for index, pages in enumerate(raw_contexts.values()):
            contexts.append({"index": index, "pages": [str(page) for page in pages] if isinstance(pages, list) else []})
    return {
        "available": bool(status.get("browser_initialized") or status.get("remote_configured")),
        "browser_initialized": bool(status.get("browser_initialized")),
        "browser_mode": status.get("browser_mode"),
        "headless": bool(status.get("headless")),
        "keep_pages_open": bool(status.get("keep_pages_open")),
        "debug_mode": bool(status.get("debug_mode")),
        "remote_only": bool(status.get("remote_only")),
        "remote_configured": bool(status.get("remote_configured")),
        "remote_timeout": status.get("remote_timeout"),
        "export_logs": bool(status.get("export_logs")),
        "logs_path": status.get("logs_path"),
        "name": status.get("name"),
        "contexts": contexts,
        "contexts_total": status.get("contexts_total"),
        "leaked": bool(status.get("leaked")),
    }


async def _web_render_status_detail() -> dict | None:
    try:
        status = await web_render.status(StatusOptions())
    except asyncio.CancelledError:
        raise
    except Exception:
        Logger.exception("Failed to read WebRender status for WebUI.")
        return None
    # 本机浏览器未就绪且未配置远端时，依赖库会返回 None。此时仍返回未就绪状态，
    # 便于前端区分无法读取状态与浏览器未启动。
    return _web_render_status_payload(status if status is not None else {"browser_initialized": False})


@ServerAPI.get_runtime_stats.bind(JobQueueServer)
async def get_runtime_stats() -> dict:
    backend_name = getattr(JobQueueServer.backend, "name", None)
    return {
        "jobqueue_backend": backend_name if isinstance(backend_name, str) and backend_name else None,
        "command_parsed": int(Info.command_parsed or 0),
        "message_parsed": int(Info.message_parsed or 0),
    }


@ServerAPI.get_active_session_count.bind(JobQueueServer)
async def get_active_session_count() -> int:
    return ExecutionLockList.count() + SessionTaskManager.active_count()


@ServerAPI.request_restart.bind(JobQueueServer)
async def request_server_restart() -> bool:
    from akaribot.core.server.terminate import RESTART_TRIGGER_DELAY_SECONDS, request_restart

    return request_restart(delay=RESTART_TRIGGER_DELAY_SECONDS)


@ServerAPI.get_process_usage.bind(JobQueueServer)
async def get_process_usage() -> dict:
    try:
        usages, failures = await gather_process_usage()
    except asyncio.CancelledError:
        raise
    except Exception as exc:
        Logger.exception("Failed to gather process usage for WebUI.")
        return {"items": [], "failures": [], "error": type(exc).__name__}
    payload = usage_payload(usages, failures)
    payload["error"] = None
    return payload


@ServerAPI.get_web_render_status_detail.bind(JobQueueServer)
async def get_web_render_status_detail() -> dict | None:
    return await _web_render_status_detail()


@ServerAPI.control_web_render.bind(JobQueueServer)
async def control_web_render(action: Literal["start", "stop", "restart"]) -> dict:
    if action not in ("start", "stop", "restart"):
        return {"ok": False, "error": "invalid_action", "status": None}
    try:
        if action in ("stop", "restart"):
            await close_web_render()
        # stop 仅需确认浏览器已按请求关闭。start 与 restart 则以依赖库的初始化结果为准。
        ok = True
        if action in ("start", "restart"):
            ok = bool(await init_web_render())
        Info.web_render_status = await check_web_render_status()
    except asyncio.CancelledError:
        raise
    except Exception:
        Logger.exception(f"Failed to {action} WebRender for WebUI.")
        Info.web_render_status = False
        return {"ok": False, "error": "control_failed", "status": None}
    return {
        "ok": ok,
        "error": None if ok else "init_failed",
        "status": await _web_render_status_detail(),
    }


def _web_render_test_failure(mode: str | None, error: str, started: float) -> dict:
    return {
        "ok": False,
        "mode": mode,
        "elapsed": round(time.monotonic() - started, 3),
        "status": None,
        "source": None,
        "source_truncated": False,
        "images": [],
        "output_type": None,
        "error": error,
    }


@ServerAPI.test_web_render.bind(JobQueueServer)
async def test_web_render(options: dict) -> dict:
    started = time.monotonic()

    def elapsed() -> float:
        return round(time.monotonic() - started, 3)

    if not isinstance(options, dict):
        return _web_render_test_failure(None, "invalid_options", started)
    mode = options.get("mode") or "status"
    if mode not in ("status", "source", "screenshot"):
        return _web_render_test_failure(mode if isinstance(mode, str) else None, "invalid_mode", started)
    if not enable_web_render:
        return _web_render_test_failure(mode, "web_render_disabled", started)

    status = await _web_render_status_detail()
    if mode == "status":
        # 仅检测可用性并跳过页面渲染，供前端的“测试连接”按钮使用。
        ok = bool(status and status.get("available"))
        return {
            "ok": ok,
            "mode": mode,
            "elapsed": elapsed(),
            "status": status,
            "source": None,
            "source_truncated": False,
            "images": [],
            "output_type": None,
            "error": None if ok else "browser_unavailable",
        }

    if mode == "source":
        source_args = {key: options[key] for key in WEB_RENDER_TEST_SOURCE_KEYS if options.get(key) is not None}
        if not source_args.get("url"):
            return _web_render_test_failure(mode, "missing_target", started)
        try:
            source = await web_render.source(SourceOptions(**source_args))
        except ValueError:
            return _web_render_test_failure(mode, "invalid_options", started)
        except asyncio.CancelledError:
            raise
        except Exception:
            Logger.exception("WebRender source test failed.")
            return _web_render_test_failure(mode, "render_failed", started)
        if not isinstance(source, str):
            return _web_render_test_failure(mode, "render_failed", started)
        return {
            "ok": True,
            "mode": mode,
            "elapsed": elapsed(),
            "status": status,
            "source": source[:WEB_RENDER_TEST_MAX_SOURCE_CHARS],
            "source_truncated": len(source) > WEB_RENDER_TEST_MAX_SOURCE_CHARS,
            "images": [],
            "output_type": None,
            "error": None,
        }

    screenshot_args = {key: options[key] for key in WEB_RENDER_TEST_SCREENSHOT_KEYS if options.get(key) is not None}
    if not screenshot_args.get("url") and not screenshot_args.get("content"):
        return _web_render_test_failure(mode, "missing_target", started)
    element = options.get("element")
    try:
        if element:
            images = await web_render.element_screenshot(ElementScreenshotOptions(element=element, **screenshot_args))
        else:
            images = await web_render.page_screenshot(PageScreenshotOptions(**screenshot_args))
    except ValueError:
        return _web_render_test_failure(mode, "invalid_options", started)
    except asyncio.CancelledError:
        raise
    except Exception:
        Logger.exception("WebRender screenshot test failed.")
        return _web_render_test_failure(mode, "render_failed", started)
    rendered = [image for image in images if isinstance(image, str)] if isinstance(images, list) else []
    if not rendered:
        return _web_render_test_failure(mode, "render_failed", started)
    return {
        "ok": True,
        "mode": mode,
        "elapsed": elapsed(),
        "status": status,
        # 与依赖库一致，images 为纯 base64，data URL 前缀由前端自行拼接。
        "images": rendered[:WEB_RENDER_TEST_MAX_IMAGES],
        "source": None,
        "source_truncated": False,
        "output_type": screenshot_args.get("output_type", "jpeg"),
        "error": None,
    }


@ServerAPI.reload_filter_words.bind(JobQueueServer)
async def reload_filter_words() -> bool:
    try:
        reload_badword_rules()
    except Exception:
        # 词库文件可能正被手动编辑。失败时保留原有词库并直接返回，确保服务端继续运行。
        Logger.exception("Failed to reload filter words: ")
        return False
    return True


@ServerAPI.get_modules_list.bind(JobQueueServer)
async def get_modules_list() -> list[str]:
    modules = (module.to_dict() for module in ModulesManager.return_modules_list(use_cache=False).values())
    return [module["module_name"] for module in modules if module.get("load", True) and not module.get("base", False)]


@ServerAPI.get_modules_info.bind(JobQueueServer)
async def get_modules_info(locale: str = "zh_cn") -> dict:
    modules = {key: module.to_dict() for key, module in ModulesManager.return_modules_list(use_cache=False).items()}
    modules = {key: module for key, module in modules.items() if module.get("load", True)}
    for module in modules.values():
        if module.get("desc"):
            module["desc"] = Locale(locale).t_str(module["desc"])
    return modules


@ServerAPI.get_module_helpdoc.bind(JobQueueServer)
async def get_module_helpdoc(module: str, locale: str = "zh_cn") -> dict:
    module_obj = ModulesManager.modules.get(module)
    if module_obj is None:
        return {}
    help_doc = {"module_name": module_obj.module_name}
    module_info = module_obj.to_dict()
    if module_info.get("desc"):
        help_doc["desc"] = Locale(locale).t_str(module_info["desc"])
    command_parser = CommandParser(
        module_obj, module_name=module_obj.module_name, command_prefixes=[command_prefix[0]], is_superuser=True
    )
    help_doc["commands"] = command_parser.return_json_help_doc(locale)
    regex_help = []
    for regex in module_obj.regex_list.get(show_required_superuser=True) or []:
        pattern = regex.pattern if isinstance(regex.pattern, str) else None
        if isinstance(regex.pattern, re.Pattern):
            pattern = regex.pattern.pattern
        if pattern:
            desc = Locale(locale).t_str(regex.desc) if regex.desc else regex.desc
            regex_help.append({"pattern": pattern, "desc": desc})
    help_doc["regexp"] = regex_help
    return help_doc


@ServerAPI.get_module_related.bind(JobQueueServer)
async def get_module_related(module: str) -> list[str]:
    return ModulesManager.search_related_module(module, include_self=False)


@ServerAPI.post_module_action.bind(JobQueueServer)
async def post_module_action(module: str, action: Literal["load", "unload", "reload"]) -> bool:
    match action:
        case "reload":
            status, _ = await ModulesManager.reload_module(module)
        case "load":
            status = await ModulesManager.load_module(module)
        case "unload":
            status = await ModulesManager.unload_module(module)
        case _:
            status = False
    return status


def _module_package(dist: str) -> PackageEntry | None:
    PackageRegistry.discover(force=True)
    wanted = canonicalize_name(dist)
    for entry in PackageRegistry.modules().values():
        name = entry.dist_name or f"akari-bot-{entry.kind}-{entry.name}"
        if canonicalize_name(name) == wanted:
            return entry
    return None


def _explain_missing_package(dist: str) -> str:
    return PackageRegistry.incompatible().get(canonicalize_name(dist), "the package registry did not register it")


@ServerAPI.post_package_install.bind(JobQueueServer)
async def post_package_install(dist: str) -> bool:
    """热加载新安装的模块包。未安装或被发现层拒绝时返回 False。"""
    entry = _module_package(dist)
    if entry is None:
        Logger.warning(f"Cannot hot install {dist}: {_explain_missing_package(dist)}.")
        return False
    return await ModulesManager.install_package(entry)


@ServerAPI.post_package_remove.bind(JobQueueServer)
async def post_package_remove(dist: str) -> bool:
    """在执行 uv pip uninstall 之前，从运行中的服务端热卸载该模块包。"""
    entry = _module_package(dist)
    if entry is None:
        Logger.warning(f"Cannot hot remove {dist}: {_explain_missing_package(dist)}.")
        return False
    return await ModulesManager.remove_package(entry)


async def _none_result() -> None:
    return None


def _db_models():
    from akaribot.core.database import models as db_models

    return db_models


@ServerAPI.resolve_session_unions.bind(JobQueueServer)
async def resolve_session_unions(
    target_id: str | None = None,
    sender_id: str | None = None,
    create: bool = True,
) -> dict:
    from akaribot.core.builtins.session.union_snapshot import SenderUnionSnapshot, TargetUnionSnapshot

    models = _db_models()
    target_union_info, sender_union_info = await asyncio.gather(
        models.TargetUnionInfo.get_by_target_id(target_id, create) if target_id else _none_result(),
        models.SenderUnionInfo.get_by_sender_id(sender_id, create) if sender_id else _none_result(),
    )
    return {
        "target": TargetUnionSnapshot.from_orm(target_union_info).to_dict() if target_union_info else None,
        "sender": SenderUnionSnapshot.from_orm(sender_union_info).to_dict() if sender_union_info else None,
    }


@ServerAPI.query_union_policy.bind(JobQueueServer)
async def query_union_policy(
    target_id: str | None = None,
    sender_id: str | None = None,
    create_target: bool = True,
    create_sender: bool = True,
) -> dict:
    models = _db_models()
    target_union_info, sender_union_info = await asyncio.gather(
        models.TargetUnionInfo.get_by_target_id(target_id, create_target) if target_id else _none_result(),
        models.SenderUnionInfo.get_by_sender_id(sender_id, create_sender) if sender_id else _none_result(),
    )
    return {
        "target_blocked": bool(target_union_info.blocked) if target_union_info else False,
        "sender_blocked": bool(sender_union_info.blocked) if sender_union_info else False,
        "sender_superuser": bool(sender_union_info.superuser) if sender_union_info else False,
        "sender_trusted": bool(sender_union_info.trusted) if sender_union_info else False,
    }


@ServerAPI.record_unfriendly_action.bind(JobQueueServer)
async def record_unfriendly_action(
    sender_id: str,
    action: str,
    target_id: str | None = None,
    target_prefix: str | None = None,
    reason: str | None = None,
    check_mute: bool = False,
    block_target: bool = False,
    untrust_sender: bool = False,
) -> dict:
    models = _db_models()

    target_ids: list[str] = []
    if target_id:
        target_ids.append(target_id)
    if target_prefix:
        binds = await models.TargetUnionBind.filter(target_id__startswith=target_prefix)
        for bind in binds:
            if bind.target_id not in target_ids:
                target_ids.append(bind.target_id)

    if not target_ids:
        return {
            "triggered": False,
            "muted": False,
            "sender_superuser": False,
            "recorded_count": 0,
            "target_ids": [],
        }

    sender_union_info = await models.SenderUnionInfo.get_by_sender_id(sender_id)
    detail = reason or ""
    target_unions = []
    for resolved_target_id in target_ids:
        target_union_info = await models.TargetUnionInfo.get_by_target_id(resolved_target_id)
        await models.UnfriendlyActionRecords.create(
            target_id=resolved_target_id,
            sender_id=sender_id,
            target_union_id=target_union_info.union_id,
            sender_union_id=sender_union_info.union_id,
            action=action,
            detail=detail,
        )
        target_unions.append(target_union_info)

    recorded_count = len(target_unions)
    muted = False
    if check_mute:
        for resolved_target_id in target_ids:
            if await models.UnfriendlyActionRecords.check_mute(target_id=resolved_target_id):
                muted = True
                break

    sender_superuser = bool(sender_union_info.superuser)
    triggered = (
        bool(muted and not sender_superuser) if check_mute else bool(recorded_count > 0 and not sender_superuser)
    )
    if triggered:
        if block_target:
            blocked_unions: set[str] = set()
            for target_union_info in target_unions:
                if target_union_info.union_id not in blocked_unions:
                    await target_union_info.edit_attr("blocked", True)
                    blocked_unions.add(target_union_info.union_id)
        if untrust_sender:
            await sender_union_info.switch_identity(trust=False)

    return {
        "triggered": triggered,
        "muted": muted,
        "sender_superuser": sender_superuser,
        "recorded_count": recorded_count,
        "target_ids": target_ids,
    }


@ProcessAPI.resource_usage.bind(JobQueueServer)
async def resource_usage() -> dict[str, int]:
    return collect_self_usage()
