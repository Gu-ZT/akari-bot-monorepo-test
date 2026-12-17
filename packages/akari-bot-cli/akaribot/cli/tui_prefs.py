"""本机界面偏好设置，保存于 ``~/.akaribot/tui.toml``。"""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import tomlkit

from akaribot.cli import i18n
from akaribot.cli.instances import registry_home

PREFS_FILENAME = "tui.toml"
CRASH_LOG_FILENAME = "tui-crash.log"
# 角色装饰画布支持的渲染模式包括自动、原生图像、纯背景实色块（双空格）与半块字符。
MASCOT_RENDER_MODES: tuple[str, ...] = ("auto", "image", "block", "half")
# 角色组件支持的显示位置模式包括外层停靠、页内独立渲染与独立自由浮层。
MASCOT_PLACEMENT_MODES: tuple[str, ...] = ("shell", "page", "floating")
DEFAULT_FLOAT_WIDTH = 30
DEFAULT_FLOAT_HEIGHT = 16

__all__ = [
    "CRASH_LOG_FILENAME",
    "DEFAULT_FLOAT_HEIGHT",
    "DEFAULT_FLOAT_WIDTH",
    "MASCOT_PLACEMENT_MODES",
    "MASCOT_RENDER_MODES",
    "PREFS_FILENAME",
    "MascotPrefs",
    "TuiPrefs",
    "TuiPrefsStore",
    "crash_log_path",
    "normalize_placement_mode",
    "normalize_render_mode",
    "prefs_path",
]


def prefs_path() -> Path:
    """返回本机界面偏好设置文件路径。"""
    return registry_home() / PREFS_FILENAME


def crash_log_path() -> Path:
    """返回本机界面崩溃日志文件路径。"""
    return registry_home() / CRASH_LOG_FILENAME


def normalize_render_mode(raw: object, default: str = "auto") -> str:
    """将角色装饰渲染模式配置规范化为有效标识。

    :param raw: 原始模式值。
    :param default: 无效值时回退的默认模式。
    :return: ``auto``、``image``、``block`` 或 ``half``。
    """
    fallback = default if default in MASCOT_RENDER_MODES else "auto"
    if not isinstance(raw, str):
        return fallback
    candidate = raw.strip().lower()
    return candidate if candidate in MASCOT_RENDER_MODES else fallback


def normalize_placement_mode(raw: object, default: str = "shell") -> str:
    """将角色显示位置模式规范化为有效标识。

    :param raw: 原始位置模式值。
    :param default: 无效值时回退的默认模式。
    :return: ``shell``、``page`` 或 ``floating``。
    """
    fallback = default if default in MASCOT_PLACEMENT_MODES else "shell"
    if not isinstance(raw, str):
        return fallback
    candidate = raw.strip().lower()
    return candidate if candidate in MASCOT_PLACEMENT_MODES else fallback


@dataclass(frozen=True)
class MascotPrefs:
    """角色装饰插槽的本机偏好。

    :param enabled: 是否启用角色装饰插槽。
    :param width: 停靠区宽度，单位为终端列。取值 0 表示随窗口宽度自动计算。
    :param height: 舞台高度，单位为终端行。取值 0 表示占满可用高度。
    :param render_mode: 像素画布渲染模式，可选 ``auto``、``image``、``block`` 或 ``half``。
    :param placement: 角色显示位置模式，可选 ``shell``、``page`` 或 ``floating``。
    :param float_x: 自由浮层左上角横坐标，取值 -1 表示自动靠右下放置。
    :param float_y: 自由浮层左上角纵坐标，取值 -1 表示自动靠右下放置。
    :param float_width: 自由浮层宽度，单位为终端列。
    :param float_height: 自由浮层高度，单位为终端行。
    :param float_pet: 自由浮层是否处于底部透明桌宠模式。
    """

    enabled: bool = True
    width: int = 0
    height: int = 0
    render_mode: str = "auto"
    placement: str = "shell"
    float_x: int = -1
    float_y: int = -1
    float_width: int = DEFAULT_FLOAT_WIDTH
    float_height: int = DEFAULT_FLOAT_HEIGHT
    float_pet: bool = False


@dataclass(frozen=True)
class TuiPrefs:
    """本机界面偏好集合。

    :param mascot: 角色装饰插槽偏好。
    :param layouts: 各工作区与页面内容框的自定义布局字典映射。
    """

    mascot: MascotPrefs = MascotPrefs()
    layouts: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)


def _parse_bool(raw: object, default: bool) -> bool:
    return raw if isinstance(raw, bool) else default


def _parse_non_negative_int(raw: object, default: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        return default
    return max(0, raw)


def _parse_min_int(raw: object, default: int, *, minimum: int) -> int:
    if isinstance(raw, bool) or not isinstance(raw, int):
        return default
    return max(minimum, raw)


class TuiPrefsStore:
    """本机界面偏好文件读写。

    :param path: 偏好文件路径，默认由 :func:`prefs_path` 确定。
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path) if path is not None else prefs_path()

    def load(self) -> TuiPrefs:
        """读取偏好设置。文件缺失或内容无法解析时返回默认值。"""
        if not self.path.is_file():
            return TuiPrefs()
        try:
            document = tomlkit.parse(self.path.read_text(encoding="utf-8")).unwrap()
        except Exception:  # noqa: BLE001 - 损坏的偏好文件不得阻止界面启动。
            return TuiPrefs()
        if not isinstance(document, Mapping):
            return TuiPrefs()
        mascot_raw = document.get("mascot")
        defaults = MascotPrefs()
        if isinstance(mascot_raw, Mapping):
            mascot = MascotPrefs(
                enabled=_parse_bool(mascot_raw.get("enabled"), defaults.enabled),
                width=_parse_non_negative_int(mascot_raw.get("width"), defaults.width),
                height=_parse_non_negative_int(mascot_raw.get("height"), defaults.height),
                render_mode=normalize_render_mode(mascot_raw.get("render_mode"), defaults.render_mode),
                placement=normalize_placement_mode(mascot_raw.get("placement"), defaults.placement),
                float_x=_parse_min_int(mascot_raw.get("float_x"), defaults.float_x, minimum=-1),
                float_y=_parse_min_int(mascot_raw.get("float_y"), defaults.float_y, minimum=-1),
                float_width=_parse_min_int(mascot_raw.get("float_width"), defaults.float_width, minimum=1),
                float_height=_parse_min_int(mascot_raw.get("float_height"), defaults.float_height, minimum=1),
                float_pet=_parse_bool(mascot_raw.get("float_pet"), defaults.float_pet),
            )
        else:
            mascot = defaults
        layouts: dict[str, dict[str, Any]] = {}
        layouts_raw = document.get("layouts")
        if isinstance(layouts_raw, Mapping):
            for key, value in layouts_raw.items():
                if not isinstance(key, str) or not key:
                    continue
                if isinstance(value, str):
                    try:
                        parsed = json.loads(value)
                    except (ValueError, TypeError):
                        continue
                    if isinstance(parsed, dict):
                        layouts[key] = parsed
                elif isinstance(value, Mapping):
                    layouts[key] = dict(value)
        return TuiPrefs(mascot=mascot, layouts=layouts)

    def save(self, prefs: TuiPrefs) -> None:
        """将偏好设置写入磁盘，以临时文件替换确保写入完整。

        :param prefs: 要保存的偏好对象。
        """
        document = self._load_existing_document()
        mascot_table = tomlkit.table()
        mascot_table["enabled"] = bool(prefs.mascot.enabled)
        mascot_table["width"] = max(0, int(prefs.mascot.width))
        mascot_table["height"] = max(0, int(prefs.mascot.height))
        mascot_table["render_mode"] = normalize_render_mode(prefs.mascot.render_mode)
        mascot_table["placement"] = normalize_placement_mode(prefs.mascot.placement)
        mascot_table["float_x"] = max(-1, int(prefs.mascot.float_x))
        mascot_table["float_y"] = max(-1, int(prefs.mascot.float_y))
        mascot_table["float_width"] = max(1, int(prefs.mascot.float_width))
        mascot_table["float_height"] = max(1, int(prefs.mascot.float_height))
        mascot_table["float_pet"] = bool(prefs.mascot.float_pet)
        document["mascot"] = mascot_table
        if prefs.layouts:
            layouts_table = tomlkit.table()
            for key in sorted(prefs.layouts):
                layouts_table[key] = json.dumps(prefs.layouts[key], ensure_ascii=False, separators=(",", ":"))
            document["layouts"] = layouts_table
        elif "layouts" in document:
            del document["layouts"]
        self._write_atomic(tomlkit.dumps(document))

    def update_mascot(
        self,
        *,
        enabled: bool | None = None,
        width: int | None = None,
        height: int | None = None,
        render_mode: str | None = None,
        placement: str | None = None,
        float_x: int | None = None,
        float_y: int | None = None,
        float_width: int | None = None,
        float_height: int | None = None,
        float_pet: bool | None = None,
    ) -> TuiPrefs:
        """读取当前偏好并更新非空的 ``mascot`` 字段，随后保存并返回最新结果。

        :param enabled: 是否启用角色装饰，为 ``None`` 时保留原始值。
        :param width: 停靠区宽度，为 ``None`` 时保留原始值。
        :param height: 舞台高度，为 ``None`` 时保留原始值。
        :param render_mode: 像素画布渲染模式，为 ``None`` 时保留原始值。
        :param placement: 角色显示位置模式，为 ``None`` 时保留原始值。
        :param float_x: 自由浮层横坐标，为 ``None`` 时保留原始值。
        :param float_y: 自由浮层纵坐标，为 ``None`` 时保留原始值。
        :param float_width: 自由浮层列宽，为 ``None`` 时保留原始值。
        :param float_height: 自由浮层行数，为 ``None`` 时保留原始值。
        :param float_pet: 自由浮层是否处于底部透明桌宠模式，为 ``None`` 时保留原始值。
        :return: 保存后的偏好对象。
        """
        current = self.load()
        mascot = MascotPrefs(
            enabled=current.mascot.enabled if enabled is None else bool(enabled),
            width=current.mascot.width if width is None else max(0, int(width)),
            height=current.mascot.height if height is None else max(0, int(height)),
            render_mode=(
                current.mascot.render_mode
                if render_mode is None
                else normalize_render_mode(render_mode, current.mascot.render_mode)
            ),
            placement=(
                current.mascot.placement
                if placement is None
                else normalize_placement_mode(placement, current.mascot.placement)
            ),
            float_x=current.mascot.float_x if float_x is None else max(-1, int(float_x)),
            float_y=current.mascot.float_y if float_y is None else max(-1, int(float_y)),
            float_width=current.mascot.float_width if float_width is None else max(1, int(float_width)),
            float_height=current.mascot.float_height if float_height is None else max(1, int(float_height)),
            float_pet=current.mascot.float_pet if float_pet is None else bool(float_pet),
        )
        updated = replace(current, mascot=mascot)
        self.save(updated)
        return updated

    def update_layout(self, workspace_id: str, tree_data: Mapping[str, Any] | None) -> TuiPrefs:
        """保存或移除指定工作区的内容框布局。

        :param workspace_id: 工作区或页面标识。
        :param tree_data: 序列化后的布局字典，传入 ``None`` 表示清除该工作区的自定义布局。
        :return: 保存后的偏好对象。
        """
        current = self.load()
        next_layouts = dict(current.layouts)
        if tree_data is None:
            next_layouts.pop(workspace_id, None)
        else:
            next_layouts[workspace_id] = dict(tree_data)
        updated = replace(current, layouts=next_layouts)
        self.save(updated)
        return updated

    def clear_layouts(self) -> TuiPrefs:
        """清除全部已保存的内容框自定义布局。

        :return: 保存后的偏好对象。
        """
        current = self.load()
        updated = replace(current, layouts={})
        self.save(updated)
        return updated

    def _load_existing_document(self) -> tomlkit.TOMLDocument:
        if self.path.is_file():
            try:
                return tomlkit.parse(self.path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001 - 既有文件损坏时重建空文档。
                pass
        document = tomlkit.document()
        document.add(tomlkit.comment(i18n.t("cli.tui.prefs.file_header")))
        return document

    def _write_atomic(self, content: str) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as handle:
                temp_path = Path(handle.name)
                handle.write(content)
                handle.flush()
            os.replace(temp_path, self.path)
        except Exception:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
            raise
