"""角色装饰停靠区、自适应分辨率计算与页面状态观测器。"""

from __future__ import annotations

import os
import time
from collections.abc import Callable, Mapping, Sequence
from typing import Any

from akaribot.cli import i18n
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui.slots import MascotSlotProvider
from akaribot.cli.tui.terminal_graphics import detect_graphics_protocol
from akaribot.cli.tui_prefs import (
    DEFAULT_FLOAT_HEIGHT,
    DEFAULT_FLOAT_WIDTH,
    MASCOT_PLACEMENT_MODES,
    MASCOT_RENDER_MODES,
    normalize_placement_mode,
    normalize_render_mode,
)

# 终端尺寸低于该下限时隐藏停靠区，为主内容区保留完整宽度。
MIN_TERM_WIDTH = 92
MIN_TERM_HEIGHT = 18
# 侧边栏与水平拖拽分隔条占用的终端列数。
NAV_WIDTH = 18
SPLITTER_WIDTH = 1
# 停靠区展开时主内容区必须保留的最少终端列数。
MIN_CONTENT_WIDTH = 44
# 停靠区终端列宽上下限，对应 25 px 至 100 px 画布与两侧留白。
MIN_DOCK_WIDTH = 27
MAX_DOCK_WIDTH = 104
# 像素舞台最少占用的终端行数，保证 25 px 形象与跳跃留白完整可见。
MIN_STAGE_HEIGHT = 14
# 独立自由浮层的最小与最大外框尺寸（包含边框与单行标题栏）。
MIN_FLOAT_WIDTH = MIN_DOCK_WIDTH + 2
MIN_FLOAT_HEIGHT = MIN_STAGE_HEIGHT + 2
MAX_FLOAT_WIDTH = MAX_DOCK_WIDTH + 2
MAX_FLOAT_HEIGHT = 56
# 动画定时器步进周期为 0.08 s（12.5 fps）。
TICK_INTERVAL_SECONDS = 0.08
# 页面状态轮询周期为 1.2 s，在动画定时器内复用执行。
CONTEXT_POLL_INTERVAL_SECONDS = 1.2

# 自动停靠模式下为宽表与多栏页面保留的主内容区最小列宽。
PAGE_AUTO_CONTENT_WIDTH: dict[str, int] = {
    "modules": 72,
    "docs": 94,
    "database": 100,
}

_LOG_ERROR_TOKENS = ("ERROR", "CRITICAL", "Traceback")
# 依赖字体光栅化块字符且行高大于字形框的终端优先使用纯背景双空格实色块。
_BLOCK_PREFERRED_TERMS = frozenset({"Apple_Terminal"})

__all__ = [
    "CONTEXT_POLL_INTERVAL_SECONDS",
    "DEFAULT_FLOAT_HEIGHT",
    "DEFAULT_FLOAT_WIDTH",
    "MASCOT_PLACEMENT_MODES",
    "MASCOT_RENDER_MODES",
    "MAX_DOCK_WIDTH",
    "MAX_FLOAT_HEIGHT",
    "MAX_FLOAT_WIDTH",
    "MIN_CONTENT_WIDTH",
    "MIN_DOCK_WIDTH",
    "MIN_FLOAT_HEIGHT",
    "MIN_FLOAT_WIDTH",
    "MIN_STAGE_HEIGHT",
    "MIN_TERM_HEIGHT",
    "MIN_TERM_WIDTH",
    "NAV_WIDTH",
    "PAGE_AUTO_CONTENT_WIDTH",
    "SPLITTER_WIDTH",
    "TICK_INTERVAL_SECONDS",
    "MascotDock",
    "auto_content_min_width",
    "clamp_float_geometry",
    "clamp_pet_geometry",
    "collect_page_context",
    "compute_dock_width",
    "compute_pixel_size",
    "detect_graphics_protocol",
    "mascot_split_ratio",
    "normalize_placement_mode",
    "pet_floor_y",
    "resolve_fallback_render_mode",
    "resolve_render_mode",
    "supports_block_mode",
    "terminal_prefers_block_mode",
    "width_for_pixel_size",
]


def supports_block_mode(canvas_width: int, canvas_height: int, min_size: int = 25) -> bool:
    """判断当前画布尺寸能否以双空格实色块完整显示最小分辨率形象。

    :param canvas_width: 画布内容区宽度，单位为终端列。
    :param canvas_height: 画布内容区高度，单位为终端行。
    :param min_size: 插槽允许的最小像素边长。
    :return: 画布宽度与高度是否均满足实色块最小尺寸要求。
    """
    low = max(1, int(min_size))
    return int(canvas_width) >= low * 2 and int(canvas_height) >= low


def terminal_prefers_block_mode(term_program: str | None = None) -> bool:
    """判断当前终端在自动模式下是否优先使用双空格实色块。

    :param term_program: 可选终端标识覆盖值，为 ``None`` 时读取 ``TERM_PROGRAM`` 环境变量。
    :return: 当前终端是否优先采用实色块绘制。
    """
    detected = os.environ.get("TERM_PROGRAM", "") if term_program is None else str(term_program)
    return detected.strip() in _BLOCK_PREFERRED_TERMS


def resolve_fallback_render_mode(
    canvas_width: int,
    canvas_height: int,
    *,
    min_size: int = 25,
    term_program: str | None = None,
) -> str:
    """解析原生图像协议不可用或受遮挡时的字符回退绘制方式。

    :param canvas_width: 画布内容区宽度，单位为终端列。
    :param canvas_height: 画布内容区高度，单位为终端行。
    :param min_size: 插槽允许的最小像素边长。
    :param term_program: 可选终端标识覆盖值。
    :return: 字符回退绘制方式（``block`` 或 ``half``）。
    """
    if terminal_prefers_block_mode(term_program) and supports_block_mode(canvas_width, canvas_height, min_size):
        return "block"
    return "half"


def resolve_render_mode(
    requested_mode: str,
    canvas_width: int,
    canvas_height: int,
    *,
    min_size: int = 25,
    term_program: str | None = None,
    graphics_protocol: str | None = None,
) -> str:
    """根据偏好渲染模式、画布尺寸与终端环境解析实际绘制方式。

    :param requested_mode: 偏好渲染模式，支持 ``auto``、``image``、``block`` 与 ``half``。
    :param canvas_width: 画布内容区宽度，单位为终端列。
    :param canvas_height: 画布内容区高度，单位为终端行。
    :param min_size: 插槽允许的最小像素边长。
    :param term_program: 可选终端标识覆盖值。
    :param graphics_protocol: 可选原生图像协议覆盖值，为 ``None`` 时自动探测环境变量。
    :return: 实际采用的绘制方式（``image``、``block`` 或 ``half``）。
    """
    mode = normalize_render_mode(requested_mode)
    if mode == "half":
        return "half"
    if mode == "block":
        return "block" if supports_block_mode(canvas_width, canvas_height, min_size) else "half"
    protocol = detect_graphics_protocol() if graphics_protocol is None else str(graphics_protocol or "")
    if protocol:
        return "image"
    return resolve_fallback_render_mode(canvas_width, canvas_height, min_size=min_size, term_program=term_program)


def auto_content_min_width(page_key: str) -> int:
    """返回自动停靠模式下指定页面需要保留的主内容区最小列宽。

    :param page_key: 页面标识。
    :return: 主内容区最小终端列宽。
    """
    return PAGE_AUTO_CONTENT_WIDTH.get(page_key, MIN_CONTENT_WIDTH)


def compute_pixel_size(
    canvas_width: int,
    canvas_height: int,
    min_size: int = 25,
    max_size: int = 100,
    *,
    render_mode: str = "half",
) -> int:
    """根据画布可用列数、行数与绘制方式计算像素边长。

    :param canvas_width: 画布内容区宽度，单位为终端列。
    :param canvas_height: 画布内容区高度，单位为终端行。
    :param min_size: 插槽允许的最小像素边长。
    :param max_size: 插槽允许的最大像素边长。
    :param render_mode: 实际绘制方式，``block`` 按 2 列 × 1 行换算，``image`` 与 ``half`` 按 1 列 × 半行换算。
    :return: 裁剪至允许范围内的目标像素边长。
    """
    low = max(1, int(min_size))
    high = max(low, int(max_size))
    if render_mode == "block":
        w_cap = max(1, int(canvas_width) // 2)
        h_cap = max(1, int(int(canvas_height) / 1.14))
        return max(low, min(high, w_cap, h_cap))
    w_cap = max(1, int(canvas_width))
    # 半块字符每行呈现 2 像素，额外预留 14% 顶部留白容纳跳跃与漂浮动画。
    h_cap = max(1, int((int(canvas_height) * 2) / 1.14))
    return max(low, min(high, w_cap, h_cap))


def compute_dock_width(
    shell_width: int,
    *,
    preferred_width: int = 0,
    min_width: int = MIN_DOCK_WIDTH,
    max_width: int = MAX_DOCK_WIDTH,
    min_content_width: int = MIN_CONTENT_WIDTH,
) -> int:
    """根据容器总宽度与偏好宽度计算停靠区列宽。

    :param shell_width: 主容器总宽度，单位为终端列。
    :param preferred_width: 手动指定列宽，取值 0 表示随窗口宽度自动计算。
    :param min_width: 允许的最小停靠区列宽。
    :param max_width: 允许的最大停靠区列宽。
    :param min_content_width: 为主内容区保留的最小终端列宽。
    :return: 满足主内容区最小宽度要求的停靠区终端列宽。
    """
    content_floor = max(MIN_CONTENT_WIDTH, int(min_content_width))
    available_max = max(
        min_width,
        min(max_width, int(shell_width) - NAV_WIDTH - SPLITTER_WIDTH - content_floor),
    )
    if preferred_width > 0:
        return max(min_width, min(available_max, int(preferred_width)))
    auto_width = round(int(shell_width) * 0.22)
    return max(min_width, min(available_max, auto_width))


def width_for_pixel_size(
    pixel_size: int,
    *,
    min_size: int = 25,
    max_size: int = 100,
    render_mode: str = "half",
) -> int:
    """将目标像素边长换算为包含水平留白的停靠区列宽。

    :param pixel_size: 目标像素边长。
    :param min_size: 插槽允许的最小像素边长。
    :param max_size: 插槽允许的最大像素边长。
    :param render_mode: 绘制方式，``block`` 模式按每像素 2 列计算。
    :return: 对应的停靠区终端列宽。
    """
    low = max(1, int(min_size))
    high = max(low, int(max_size))
    clamped = max(low, min(high, int(pixel_size)))
    if render_mode == "block":
        return max(MIN_DOCK_WIDTH, min(max(MAX_DOCK_WIDTH, high * 2 + 4), clamped * 2 + 2))
    return max(MIN_DOCK_WIDTH, min(MAX_DOCK_WIDTH, clamped + 2))


def mascot_split_ratio(
    target_width: int,
    target_height: int,
    zone: str,
    *,
    min_width: int = MIN_DOCK_WIDTH,
    min_height: int = MIN_STAGE_HEIGHT,
) -> float:
    """根据目标区域尺寸与停靠方位计算接近正方形的角色框初始分割比例。

    :param target_width: 目标内容框或工作区列宽。
    :param target_height: 目标内容框或工作区行数。
    :param zone: 停靠方位标识。
    :param min_width: 角色内容框最小列宽。
    :param min_height: 角色内容框最小行数。
    :return: 适用于新分割节点的首子区域占比。
    """
    width = max(1, int(target_width))
    height = max(1, int(target_height))
    if zone in ("left", "right"):
        # 单行高度约等于 2 列视觉宽度，水平分栏时优先计算接近正方形的列宽。
        desired = max(min_width, min(width // 2, height * 2))
        frac = max(0.22, min(0.50, desired / width))
        return round(frac if zone == "left" else 1.0 - frac, 4)
    if zone in ("top", "bottom"):
        desired = max(min_height, min(height // 2, (width + 1) // 2))
        frac = max(0.28, min(0.50, desired / height))
        return round(frac if zone == "top" else 1.0 - frac, 4)
    if zone in ("root_left", "root_right"):
        desired = max(min_width, min(round(width * 0.34), height * 2))
        frac = max(0.22, min(0.42, desired / width))
        return round(frac if zone == "root_left" else 1.0 - frac, 4)
    desired = max(min_height, round(height * 0.40))
    frac = max(0.30, min(0.45, desired / height))
    return round(frac if zone == "root_top" else 1.0 - frac, 4)


def clamp_float_geometry(
    screen_width: int,
    screen_height: int,
    x: int,
    y: int,
    width: int,
    height: int,
) -> tuple[int, int, int, int]:
    """将独立自由浮层的位置与尺寸裁剪至当前终端可视区域内。

    :param screen_width: 终端总列宽。
    :param screen_height: 终端总行数。
    :param x: 期望左上角横坐标，小于 0 时自动靠右下放置。
    :param y: 期望左上角纵坐标，小于 0 时自动靠右下放置。
    :param width: 期望浮层列宽。
    :param height: 期望浮层行数。
    :return: 有效的 ``(x, y, width, height)`` 几何四元组。
    """
    sw = max(1, int(screen_width))
    sh = max(1, int(screen_height))
    # 顶部标题栏占 1 行、底部快捷键栏占 1 行，优先将浮层约束在两者之间。
    min_y = 1 if sh > 3 else 0
    usable_h = max(1, sh - min_y - (1 if sh > 3 else 0))
    max_w = min(MAX_FLOAT_WIDTH, max(1, sw - 2 if sw > 4 else sw))
    max_h = min(MAX_FLOAT_HEIGHT, usable_h)
    w = max(min(MIN_FLOAT_WIDTH, max_w), min(max_w, int(width)))
    h = max(min(MIN_FLOAT_HEIGHT, max_h), min(max_h, int(height)))
    max_x = max(0, sw - w)
    max_y = max(min_y, min_y + usable_h - h)
    resolved_x = max(0, max_x - 2) if int(x) < 0 else max(0, min(max_x, int(x)))
    resolved_y = max(min_y, max_y - 1) if int(y) < 0 else max(min_y, min(max_y, int(y)))
    return resolved_x, resolved_y, w, h


def pet_floor_y(screen_height: int, height: int) -> int:
    """计算底部透明桌宠贴合页面底边（位于底栏上方）时的左上角纵坐标。

    :param screen_height: 终端总行数。
    :param height: 浮层行数。
    :return: 桌宠左上角纵坐标。
    """
    sh = max(1, int(screen_height))
    min_y = 1 if sh > 3 else 0
    usable_h = max(1, sh - min_y - (1 if sh > 3 else 0))
    return max(min_y, min_y + usable_h - max(1, int(height)))


def clamp_pet_geometry(
    screen_width: int,
    screen_height: int,
    x: int,
    width: int,
    height: int,
) -> tuple[int, int, int, int]:
    """将底部透明桌宠的尺寸与横坐标裁剪至可视区域内，并固定纵坐标贴合页面底部。

    :param screen_width: 终端总列宽。
    :param screen_height: 终端总行数。
    :param x: 期望左上角横坐标，小于 0 时默认居中偏右放置。
    :param width: 期望桌宠列宽。
    :param height: 期望桌宠行数。
    :return: 有效的 ``(x, y, width, height)`` 几何四元组。
    """
    sw = max(1, int(screen_width))
    sh = max(1, int(screen_height))
    min_y = 1 if sh > 3 else 0
    usable_h = max(1, sh - min_y - (1 if sh > 3 else 0))
    max_w = min(MAX_FLOAT_WIDTH, max(1, sw))
    max_h = min(MAX_FLOAT_HEIGHT, usable_h)
    w = max(min(MIN_DOCK_WIDTH, max_w), min(max_w, int(width)))
    h = max(min(MIN_STAGE_HEIGHT, max_h), min(max_h, int(height)))
    max_x = max(0, sw - w)
    resolved_x = max(0, max_x - 4) if int(x) < 0 else max(0, min(max_x, int(x)))
    resolved_y = pet_floor_y(sh, h)
    return resolved_x, resolved_y, w, h


def _safe_int(value: Any, default: int = 0) -> int:
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    return default


def _safe_dirty(page: Any) -> bool:
    probe = getattr(page, "dirty_note", None)
    if not callable(probe):
        return False
    try:
        return bool(str(probe() or "").strip())
    except Exception:  # noqa: BLE001 - 未保存更改状态读取失败时按未修改处理。
        return False


def _extract_log_lines(page: Any) -> tuple[str, ...]:
    buf = getattr(page, "_buffer", None)
    if buf is not None:
        raw_lines = getattr(buf, "lines", None)
        if raw_lines is not None:
            return tuple(raw_lines)
        if isinstance(buf, Sequence) and not isinstance(buf, (str, bytes)):
            return tuple(buf)
    fallback = getattr(page, "buffer_lines", None)
    if fallback is not None:
        return tuple(fallback)
    return ()


def _observe_dashboard(page: Any) -> dict[str, Any]:
    snapshot = getattr(page, "snapshot", None)
    setup = getattr(page, "_setup", None)
    if setup is None:
        setup = getattr(page, "setup_summary", None)
    running = getattr(snapshot, "running", None) if snapshot is not None else None
    error = bool(getattr(snapshot, "error", "")) if snapshot is not None else False
    doctor_errors = _safe_int(getattr(setup, "doctor_errors", 0))
    doctor_warnings = _safe_int(getattr(setup, "doctor_warnings", 0))
    raw_placeholders = getattr(setup, "pending_placeholders", None)
    if raw_placeholders is None:
        raw_placeholders = getattr(setup, "placeholders", 0)
    placeholders = _safe_int(raw_placeholders)
    raw_unconfigured = getattr(setup, "unconfigured_adapters", 0)
    if isinstance(raw_unconfigured, (list, tuple, set, frozenset)):
        unconfigured_adapters = len(raw_unconfigured)
    else:
        unconfigured_adapters = _safe_int(raw_unconfigured)
    return {
        "running": running,
        "error": error,
        "errors": doctor_errors + (1 if error else 0),
        "doctor_errors": doctor_errors,
        "doctor_warnings": doctor_warnings,
        "placeholders": placeholders,
        "unconfigured_adapters": unconfigured_adapters,
        "unconfigured": unconfigured_adapters > 0,
    }


def _observe_run(page: Any) -> dict[str, Any]:
    records = getattr(page, "_records", None) or ()
    raw_running = getattr(page, "running", None)
    if raw_running is None:
        raw_running = any(bool(getattr(record, "running", False)) for record in records)
    return {
        "running": bool(raw_running),
        "busy": bool(getattr(page, "_busy", False)),
        "process_count": len(records),
    }


def _observe_logs(page: Any) -> dict[str, Any]:
    paused = bool(getattr(page, "_paused", getattr(page, "paused", False)))
    lines = _extract_log_lines(page)
    tail = lines[-20:]
    has_error = any(token in str(line) for line in tail for token in _LOG_ERROR_TOKENS)
    following = bool(not paused and getattr(page, "_followed", None))
    return {
        "paused": paused,
        "line_count": len(lines),
        "has_error": has_error,
        "following": following,
    }


def _observe_doctor(page: Any) -> dict[str, Any]:
    snapshot = getattr(page, "snapshot", None)
    if snapshot is None:
        snapshot = getattr(page, "_snapshot", None)
    errors = _safe_int(getattr(snapshot, "error_count", 0))
    warnings = _safe_int(getattr(snapshot, "warning_count", 0))
    conflicts = getattr(snapshot, "conflicts", ()) if snapshot is not None else ()
    loaded = bool(getattr(page, "_loaded_at", 0) or errors or warnings or conflicts)
    return {
        "busy": bool(getattr(page, "_busy", False)),
        "loaded": loaded,
        "errors": errors,
        "warnings": warnings,
    }


def _observe_config(page: Any) -> dict[str, Any]:
    fields = getattr(page, "_fields", None)
    if fields is None:
        fields = getattr(page, "fields", ())
    placeholders = sum(1 for item in (fields or ()) if bool(getattr(item, "is_placeholder", False)))
    return {
        "dirty": _safe_dirty(page),
        "table": str(getattr(page, "_selected", None) or getattr(page, "selected_table", None) or ""),
        "placeholders": placeholders,
    }


def _observe_adapters(page: Any) -> dict[str, Any]:
    snapshot = getattr(page, "snapshot", None)
    if snapshot is None:
        snapshot = getattr(page, "_snapshot", None)
    instances = getattr(snapshot, "instances", ()) if snapshot is not None else ()
    enabled = sum(1 for item in instances if bool(getattr(item, "enabled", False)))
    missing = sum(1 for item in instances if not bool(getattr(item, "installed", True)))
    return {
        "enabled": enabled,
        "missing": missing,
        "busy": bool(getattr(page, "_busy", False)),
    }


def _observe_modules(page: Any) -> dict[str, Any]:
    records = getattr(page, "visible_records", ()) or ()
    installed = sum(1 for item in records if bool(getattr(item, "installed", False)))
    selected = getattr(page, "_selected", ()) or ()
    return {
        "busy": bool(getattr(page, "_busy", False)),
        "installed": installed,
        "selected": len(selected),
    }


def _observe_environment(page: Any) -> dict[str, Any]:
    packages = getattr(page, "_packages", ()) or ()
    missing = sum(1 for item in packages if not bool(getattr(item, "installed", True)))
    return {
        "busy": bool(getattr(page, "_busy", False)),
        "total": len(packages),
        "missing": missing,
    }


def _observe_database(page: Any) -> dict[str, Any]:
    return {
        "dirty": _safe_dirty(page),
        "table": str(getattr(page, "_selected", None) or getattr(page, "selected_table", None) or ""),
        "busy": bool(getattr(page, "_busy", False)),
    }


def _observe_dev(page: Any) -> dict[str, Any]:
    busy = bool(getattr(page, "_busy", False) or getattr(page, "_action_kind", ""))
    test_ok: bool | None = None
    if not busy:
        action_result = getattr(page, "_action_result", None)
        if action_result is not None and hasattr(action_result, "ok"):
            test_ok = bool(action_result.ok)
        elif str(getattr(page, "last_error", "") or "").strip():
            test_ok = False
    return {
        "busy": busy,
        "test_ok": test_ok,
    }


def _observe_docs(page: Any) -> dict[str, Any]:
    return {
        "busy": bool(getattr(page, "_busy", False)),
        "serving": bool(getattr(page, "_serving", getattr(page, "server_running", False))),
        "dev": bool(getattr(page, "_dev", getattr(page, "dev_running", False))),
    }


def _observe_misc(page: Any) -> dict[str, Any]:
    return {
        "busy": bool(getattr(page, "_busy", False)),
        "has_plan": bool(getattr(page, "_plan", None) or getattr(page, "_pending_project", "")),
    }


_PAGE_OBSERVERS: dict[str, Callable[[Any], dict[str, Any]]] = {
    "dashboard": _observe_dashboard,
    "run": _observe_run,
    "logs": _observe_logs,
    "doctor": _observe_doctor,
    "config": _observe_config,
    "adapters": _observe_adapters,
    "modules": _observe_modules,
    "environment": _observe_environment,
    "database": _observe_database,
    "dev": _observe_dev,
    "docs": _observe_docs,
    "misc": _observe_misc,
}


def collect_page_context(page_key: str, page: Any) -> dict[str, Any]:
    """以只读方式采集当前页面的状态摘要，供角色装饰插槽响应。

    :param page_key: 页面标识。
    :param page: 页面控件实例。
    :return: 包含 ``page`` 键的状态字典。
    """
    result: dict[str, Any] = {"page": page_key}
    if page is None:
        return result
    hook = getattr(page, "slot_context", None)
    if callable(hook):
        try:
            custom = hook()
        except Exception:  # noqa: BLE001 - 页面自定义观测异常不得中断主界面。
            custom = None
        if isinstance(custom, Mapping):
            result.update(custom)
            result["page"] = page_key
            return result
    observer = _PAGE_OBSERVERS.get(page_key)
    if observer is None:
        return result
    try:
        result.update(observer(page))
    except Exception:  # noqa: BLE001 - 页面尚未完成挂载或状态异常时不得中断观测。
        return {"page": page_key}
    result["page"] = page_key
    return result


class MascotDock(compat.Vertical):
    """角色装饰内容框主体，负责画布驱动、自适应分辨率同步与鼠标键盘互动。

    :param provider: 实现 :class:`MascotSlotProvider` 协议的插槽提供方。
    :param initial_size: 可选初始像素边长，未指定时使用提供方默认值。
    :param render_mode: 像素画布渲染模式偏好，支持 ``auto``、``image``、``block`` 与 ``half``。
    :param manual_layout: 所属内容框是否处于自定义布局状态。
    :param floating: 是否运行在独立自由浮层中。
    :param on_title_changed: 标题文本更新时的回调，用于同步外层内容框或浮层标题栏。
    :param on_open_render_menu: 右键点击画布或在画布聚焦时按 ``m`` 键打开渲染方式菜单的回调。
    :param on_open_placement_menu: 在画布聚焦时按 ``f`` 键打开显示位置菜单的回调。
    :param on_size_step: 滚轮或键盘步进缩放时的回调，传入 0 表示恢复默认尺寸或布局。
    :param on_escape: 画布聚焦时按 Esc 键后的回调。
    :param on_poll_page_context: 周期采集当前页面状态的回调。
    :param stage_id: 可选舞台容器控件 ID，默认 ``mascot-stage``。
    :param canvas_id: 可选像素画布控件 ID，默认 ``mascot-canvas``。
    :param id: 控件 ID。
    :param classes: 附加 CSS 类名。
    """

    # 停靠区容器禁止聚焦，画布仅在点击或按 Tab 键移入时获取焦点。
    can_focus = False

    def __init__(
        self,
        provider: MascotSlotProvider,
        *,
        initial_size: int | None = None,
        render_mode: str = "auto",
        manual_layout: bool = False,
        floating: bool = False,
        transparent_bg: bool = False,
        on_title_changed: Callable[[str], None] | None = None,
        on_open_render_menu: Callable[[], None] | None = None,
        on_open_placement_menu: Callable[[], None] | None = None,
        on_size_step: Callable[[int], None] | None = None,
        on_escape: Callable[[], None] | None = None,
        on_poll_page_context: Callable[[], Mapping[str, Any] | None] | None = None,
        on_tick_step: Callable[[float, str], None] | None = None,
        stage_id: str | None = "mascot-stage",
        canvas_id: str | None = "mascot-canvas",
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        merged_classes = f"mascot-dock {classes}".strip() if classes else "mascot-dock"
        super().__init__(id=id, classes=merged_classes)
        self._provider = provider
        self._stage_id = stage_id
        self._canvas_id = canvas_id
        descriptor = getattr(provider, "descriptor", None)
        self._title = str(
            getattr(descriptor, "title", "")
            or getattr(descriptor, "provider_id", "")
            or i18n.t("cli.tui.mascot.default_title")
        )
        self._min_size = max(1, _safe_int(getattr(descriptor, "min_size", 25), 25))
        self._max_size = max(self._min_size, _safe_int(getattr(descriptor, "max_size", 100), 100))
        default_size = _safe_int(getattr(descriptor, "default_size", self._min_size), self._min_size)
        seed_size = default_size if initial_size is None else int(initial_size)
        self._pixel_size = max(self._min_size, min(self._max_size, seed_size))
        self._render_mode = normalize_render_mode(render_mode)
        self._graphics_protocol = detect_graphics_protocol()
        self._fallback_render_mode = "half"
        self._effective_render_mode = "half"
        self._manual_layout = bool(manual_layout)
        self._floating = bool(floating)
        self._transparent_bg = bool(transparent_bg)
        self._on_title_changed = on_title_changed
        self._on_open_render_menu = on_open_render_menu
        self._on_open_placement_menu = on_open_placement_menu
        self._on_size_step = on_size_step
        self._on_escape = on_escape
        self._on_poll_page_context = on_poll_page_context
        self._on_tick_step = on_tick_step
        self._timer: Any = None
        self._animating = False
        self._last_tick_at = 0.0
        self._last_poll_at = 0.0
        self._backdrop_tick_count = 0
        self._mood = "idle"
        self._last_page_context: dict[str, Any] | None = None
        self._canvas: compat.PixelCanvas | None = None

    @property
    def pixel_size(self) -> int:
        """返回当前渲染像素边长。"""
        return self._pixel_size

    @property
    def min_size(self) -> int:
        """返回插槽允许的最小像素边长。"""
        return self._min_size

    @property
    def render_mode(self) -> str:
        """返回偏好渲染模式（``auto``、``image``、``block`` 或 ``half``）。"""
        return self._render_mode

    @property
    def effective_render_mode(self) -> str:
        """返回画布当前实际生效的绘制方式（``image``、``block`` 或 ``half``）。"""
        return self._effective_render_mode

    @property
    def graphics_protocol(self) -> str:
        """返回当前环境探测到的终端原生图像协议标识，终端不支持协议时为空字符串。"""
        return self._graphics_protocol

    @property
    def is_animating(self) -> bool:
        """返回动画定时器是否处于运行状态。"""
        return self._animating

    @property
    def mood(self) -> str:
        """返回最近渲染帧的情绪状态标识。"""
        return self._mood

    @property
    def provider(self) -> MascotSlotProvider:
        """返回当前绑定的插槽提供方实例。"""
        return self._provider

    @property
    def header_text(self) -> str:
        """返回用于内容框或浮层标题栏展示的当前标题与分辨率文本。"""
        if self._floating:
            key = "cli.tui.mascot.header_floating"
        elif self._manual_layout:
            key = "cli.tui.mascot.header_locked"
        else:
            key = "cli.tui.mascot.header"
        return i18n.t(key, title=self._title, size=self._pixel_size)

    def compose(self) -> compat.ComposeResult:
        """初始化自适应像素画布舞台。"""
        with compat.Vertical(id=self._stage_id, classes="mascot-stage"):
            yield compat.PixelCanvas(
                on_click=self._on_canvas_click,
                on_double_click=self._on_canvas_double_click,
                on_context_menu=self._on_canvas_context_menu,
                on_hover=self._on_canvas_hover,
                on_scroll=self._on_canvas_scroll,
                on_resize_stage=self._on_stage_resize,
                on_key_action=self._on_canvas_key,
                render_mode=self._effective_render_mode,
                fallback_render_mode=self._fallback_render_mode,
                graphics_protocol=self._graphics_protocol,
                transparent_bg=self._transparent_bg,
                id=self._canvas_id,
                classes="mascot-canvas",
            )

    def on_mount(self) -> None:
        """初始化动画定时器并渲染首帧。"""
        now = time.monotonic()
        self._last_tick_at = now
        self._last_poll_at = now
        # 使用 set_interval 驱动帧循环，避免向 app.workers 注册后台任务影响退出检查。
        self._timer = self.set_interval(TICK_INTERVAL_SECONDS, self._on_tick, pause=not self._animating)
        self._apply_transparent_classes()
        self._update_header()
        self._render_current()

    @property
    def transparent_bg(self) -> bool:
        """返回角色舞台当前是否启用透明背景。"""
        return self._transparent_bg

    def set_transparent_bg(self, enabled: bool) -> None:
        """切换角色舞台与画布的透明背景状态。

        :param enabled: 是否启用透明背景合成。
        """
        flag = bool(enabled)
        if flag == self._transparent_bg:
            return
        self._transparent_bg = flag
        self._apply_transparent_classes()

    def _canvas_widget(self) -> compat.PixelCanvas | None:
        if not compat.mounted(self):
            return None
        canvas = self._canvas
        if canvas is not None and compat.mounted(canvas):
            return canvas
        try:
            canvas = self.query_one(compat.PixelCanvas)
        except Exception:  # noqa: BLE001 - 画布尚未挂载时返回空值。
            return None
        self._canvas = canvas
        return canvas

    def _apply_transparent_classes(self) -> None:
        self.set_class(self._transparent_bg, "-transparent-bg")
        if not compat.mounted(self):
            return
        try:
            for stage in self.query(".mascot-stage"):
                stage.set_class(self._transparent_bg, "-transparent-bg")
            canvas = self._canvas_widget()
            if canvas is not None:
                canvas.set_transparent_bg(self._transparent_bg)
        except Exception:  # noqa: BLE001 - 舞台或画布尚未挂载时跳过透明样式同步。
            return

    def on_unmount(self) -> None:
        """卸载时停止动画定时器并清理原生图像与运行状态。"""
        self._animating = False
        if self._timer is not None:
            self._timer.stop()
            self._timer = None
        self._clear_canvas_native()
        self._canvas = None

    def set_active(self, visible: bool, *, play_entrance: bool = False, instance_name: str = "") -> None:
        """根据可见性启用或暂停动画循环，并按需播放登场演出。

        :param visible: 内容框是否可见。
        :param play_entrance: 启用时是否触发登场演出。
        :param instance_name: 传递给登场演出的当前实例名称。
        """
        if visible:
            now = time.monotonic()
            self._last_tick_at = now
            self._last_poll_at = now
            self._animating = True
            if self._timer is not None:
                self._timer.resume()
            if play_entrance:
                self._call_provider("play_entrance", {"instance": instance_name})
            self._sync_from_canvas()
            self._render_current()
            return
        self._animating = False
        if self._timer is not None:
            self._timer.pause()
        self._clear_canvas_native()

    def set_manual_layout(self, manual: bool) -> None:
        """更新自定义布局标记并同步标题栏显示。

        :param manual: 当前是否处于自定义尺寸或位置状态。
        """
        flag = bool(manual)
        if flag == self._manual_layout:
            return
        self._manual_layout = flag
        self._update_header()

    def set_render_mode(self, mode: str) -> str:
        """切换偏好渲染模式，重新计算画布分辨率并立即重绘。

        :param mode: 目标渲染模式，支持 ``auto``、``image``、``block`` 与 ``half``。
        :return: 当前画布实际生效的绘制方式（``image``、``block`` 或 ``half``）。
        """
        self._render_mode = normalize_render_mode(mode, self._render_mode)
        self._graphics_protocol = detect_graphics_protocol()
        width, height = self._canvas_dimensions()
        if width > 0 and height > 0:
            self.sync_resolution(width, height, announce=False)
        else:
            self._fallback_render_mode = "half"
            self._effective_render_mode = (
                "image" if self._render_mode in ("auto", "image") and self._graphics_protocol else "half"
            )
            self._apply_canvas_render_mode()
            self._render_current()
        return self._effective_render_mode

    def _clear_canvas_native(self) -> None:
        canvas = self._canvas_widget()
        if canvas is not None:
            canvas.clear_native_image()

    def _apply_canvas_render_mode(self) -> None:
        canvas = self._canvas_widget()
        if canvas is None:
            return
        canvas.set_render_mode(
            self._effective_render_mode,
            graphics_protocol=self._graphics_protocol,
            fallback_mode=self._fallback_render_mode,
        )

    def sync_resolution(self, canvas_w: int, canvas_h: int, *, announce: bool = False) -> int:
        """根据画布当前尺寸重新计算绘制方式与像素边长并立即重绘。

        :param canvas_w: 画布宽度，单位为终端列。
        :param canvas_h: 画布高度，单位为终端行。
        :param announce: 边长变化时是否向提供方派发 ``resize`` 事件。
        :return: 当前像素边长。
        """
        if canvas_w <= 0 or canvas_h <= 0:
            return self._pixel_size
        old_size = self._pixel_size
        old_mode = self._effective_render_mode
        self._graphics_protocol = detect_graphics_protocol()
        self._fallback_render_mode = resolve_fallback_render_mode(canvas_w, canvas_h, min_size=self._min_size)
        effective = resolve_render_mode(
            self._render_mode,
            canvas_w,
            canvas_h,
            min_size=self._min_size,
            graphics_protocol=self._graphics_protocol,
        )
        new_size = compute_pixel_size(canvas_w, canvas_h, self._min_size, self._max_size, render_mode=effective)
        self._effective_render_mode = effective
        self._apply_canvas_render_mode()
        if new_size != old_size or effective != old_mode:
            self._pixel_size = new_size
            self._update_header()
            if announce and new_size != old_size:
                self.handle_event("resize", {"size": new_size, "delta": new_size - old_size})
            else:
                self._render_current()
        return self._pixel_size

    def interact(self, action: str = "click", payload: Mapping[str, Any] | None = None) -> None:
        """向插槽提供方派发直接交互并立即刷新画面。

        :param action: 交互操作标识，例如 ``click``、``double_click`` 或 ``hover``。
        :param payload: 可选附加参数。
        """
        if payload is None:
            self._call_provider("interact", action)
        else:
            self._call_provider("interact", action, payload)
        self._render_current()

    def handle_event(self, kind: str, payload: Mapping[str, Any] | None = None) -> None:
        """向插槽提供方派发界面状态事件并立即刷新画面。

        :param kind: 事件类型标识。
        :param payload: 可选事件数据。
        """
        if kind == "page_changed":
            self._last_page_context = None
            if self._transparent_bg:
                canvas = self._canvas_widget()
                if canvas is not None:
                    canvas.invalidate_backdrop()
        elif kind == "page_state" and isinstance(payload, Mapping):
            self._last_page_context = dict(payload)
        self._call_provider("react", kind, payload)
        self._render_current()

    def refresh_canvas(self) -> None:
        """在主题切换后刷新画布，以同步新的背景色调。"""
        canvas = self._canvas_widget()
        if canvas is None:
            return
        canvas.invalidate_backdrop()
        canvas.refresh()

    def _update_header(self) -> None:
        if self._on_title_changed is not None:
            self._on_title_changed(self.header_text)

    def _canvas_dimensions(self) -> tuple[int, int]:
        canvas = self._canvas_widget()
        if canvas is None:
            return 0, 0
        width = int(canvas.content_size.width)
        height = int(canvas.content_size.height)
        if width <= 0 and int(self.size.width) > 2:
            width = int(self.size.width) - 2
        return width, height

    def _sync_from_canvas(self) -> None:
        width, height = self._canvas_dimensions()
        if width > 0 and height > 0:
            self.sync_resolution(width, height, announce=False)

    def _call_provider(self, method: str, *args: Any) -> Any:
        target = getattr(self._provider, method, None)
        if not callable(target):
            return None
        try:
            return target(*args)
        except Exception:  # noqa: BLE001 - 外部插槽调用异常不得中断主界面。
            return None

    def _render_current(self) -> None:
        canvas = self._canvas_widget()
        if canvas is None:
            return
        try:
            frame = self._provider.render(self._pixel_size)
        except Exception:  # noqa: BLE001 - 外部插槽渲染异常不得中断主界面。
            return
        canvas.set_frame(frame)
        self._mood = str(getattr(frame, "mood", "") or "idle")

    def _on_tick(self) -> None:
        if not self._animating or not compat.mounted(self) or not self.display:
            return
        now = time.monotonic()
        dt_ms = max(16, min(250, int((now - self._last_tick_at) * 1000.0)))
        self._last_tick_at = now
        self._call_provider("advance", dt_ms)
        if self._on_poll_page_context is not None and now - self._last_poll_at >= CONTEXT_POLL_INTERVAL_SECONDS:
            self._last_poll_at = now
            self._poll_page_context()
        self._render_current()
        if self._transparent_bg:
            self._backdrop_tick_count += 1
            if self._backdrop_tick_count >= 3:
                self._backdrop_tick_count = 0
                canvas = self._canvas_widget()
                if canvas is not None:
                    canvas.sync_transparent_backdrop()
        if self._on_tick_step is not None:
            self._on_tick_step(dt_ms / 1000.0, self._mood)

    def _poll_page_context(self) -> None:
        if self._on_poll_page_context is None:
            return
        try:
            snapshot = self._on_poll_page_context()
        except Exception:  # noqa: BLE001 - 页面轮询异常不得影响定时刷新。
            return
        if not isinstance(snapshot, Mapping):
            return
        current = dict(snapshot)
        if current == self._last_page_context:
            return
        self._last_page_context = current
        self._call_provider("react", "page_state", current)

    def _on_canvas_click(self) -> None:
        self.interact("click")

    def _on_canvas_double_click(self) -> None:
        self.interact("double_click")

    def _on_canvas_context_menu(self) -> None:
        if self._on_open_render_menu is not None:
            self._on_open_render_menu()

    def _on_canvas_hover(self) -> None:
        self.interact("hover")

    def _on_canvas_scroll(self, direction: int) -> None:
        if self._on_size_step is not None:
            self._on_size_step(4 if direction > 0 else -4)

    def _on_stage_resize(self, width: int, height: int) -> None:
        self.sync_resolution(width, height, announce=False)

    def _on_canvas_key(self, key: str) -> bool:
        if key in ("enter", "space"):
            self.interact("click")
            return True
        if key == "p":
            self.interact("double_click")
            return True
        if key == "f":
            if self._on_open_placement_menu is not None:
                self._on_open_placement_menu()
                return True
            return False
        if key == "m":
            if self._on_open_render_menu is not None:
                self._on_open_render_menu()
            else:
                index = MASCOT_RENDER_MODES.index(self._render_mode)
                self.set_render_mode(MASCOT_RENDER_MODES[(index + 1) % len(MASCOT_RENDER_MODES)])
            return True
        if key in ("plus", "equals_sign", "right"):
            if self._on_size_step is not None:
                self._on_size_step(4)
            return True
        if key in ("minus", "left"):
            if self._on_size_step is not None:
                self._on_size_step(-4)
            return True
        if key == "0":
            if self._on_size_step is not None:
                self._on_size_step(0)
            return True
        if key == "escape":
            if self._on_escape is not None:
                self._on_escape()
            return True
        return False
