"""角色装饰插槽测试，覆盖无品牌包回退、入口发现、动画交互、页面反应与缩放持久化。"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any
from unittest import mock

from typer.testing import CliRunner

from akaribot.cli import i18n, main
from akaribot.cli.commands import tui as tui_cmd
from akaribot.cli.tui import _compat as compat
from akaribot.cli.tui import selfcheck, slots, terminal_graphics
from akaribot.cli.tui.app import TuiApp
from akaribot.cli.tui.config import ConfigField, StaticConfigSource
from akaribot.cli.tui.doctor import DoctorConflict, DoctorSnapshot, StaticDoctorSource
from akaribot.cli.tui.logs import StaticLogSource
from akaribot.cli.tui.modules import ModuleRecord, StaticModuleSource
from akaribot.cli.tui.run import STATE_RUNNING, STATE_STOPPED, ProcessRecord, StaticRunSource
from akaribot.cli.tui_prefs import TuiPrefsStore
from akaribot.testing import Tester, func_case

_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*m")
_SHOWCASE_SCENES = frozenset(
    {
        "sip_tea",
        "read",
        "swing",
        "water",
        "summon",
        "cheer",
        "reminisce",
        "bag_rummage",
        "butterfly_play",
        "windup_reboot",
        "paper_plane",
        "twirl",
        "book_avalanche",
        "mirror_prank",
        "fishing_portal",
        "snack_summon",
        "magnifier_hunt",
        "music_box",
        "starlight_lantern",
        "flower_crown",
        "dandelion_wish",
        "ghost_sheet",
    }
)
_GREETING_MOODS = frozenset({"happy", "wink", "proud", "love", "wave", "giggle", "curtsy", "heart_toss"})


def _use_cli_locale() -> None:
    i18n.build_locale_snapshot(list(i18n.SUPPORTED_LOCALES), [i18n.locales_dir()], "akaribot-cli")
    i18n.connect_locale_snapshot("akaribot-cli")


def _base_sources(**overrides: Any) -> dict[str, Any]:
    sources = selfcheck.self_check_sources()
    sources.update(overrides)
    return sources


def _module_source() -> StaticModuleSource:
    record = ModuleRecord(name="dice", dist="akari-bot-module-dice", version="1.0.0", state="installed")
    return StaticModuleSource(records=[record], available=[record])


def _advance_slot(provider: Any, steps: int = 26, step_ms: int = 250) -> None:
    # 推进时间线以越过登场保护阶段或场景占用阶段，便于稳定验证后续事件反馈。
    for _ in range(steps):
        provider.advance(step_ms)


@dataclass(frozen=True)
class _CustomDescriptor:
    slot: str = "mascot"
    provider_id: str = "custom"
    title: str = "自定义伙伴"
    min_size: int = 25
    max_size: int = 100
    default_size: int = 28
    expressions: tuple[str, ...] = ("smile", "wave")
    gestures: tuple[str, ...] = ("bow",)
    stories: tuple[str, ...] = ("story_a",)


@dataclass(frozen=True)
class _CustomFrame:
    size: int
    palette: tuple[tuple[int, int, int] | None, ...]
    xterm: tuple[int, ...]
    pixels: bytes
    offset: tuple[int, int] = (0, 0)
    pivot2: tuple[int, int] = (0, 0)
    headroom: int = 2
    mood: str = "idle"


class _CustomSlot:
    def __init__(self) -> None:
        self._descriptor = _CustomDescriptor()
        self.entrances: list[dict[str, Any]] = []
        self.advances: list[int] = []
        self.renders: list[int] = []
        self.interactions: list[tuple[str, dict[str, Any]]] = []
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.reset_count = 0
        self._mood = "idle"

    @property
    def descriptor(self) -> _CustomDescriptor:
        return self._descriptor

    def advance(self, dt_ms: int) -> None:
        self.advances.append(int(dt_ms))

    def render(self, size: int) -> _CustomFrame:
        clamped = max(self._descriptor.min_size, min(self._descriptor.max_size, int(size)))
        self.renders.append(clamped)
        pixels = bytearray([1] * (clamped * clamped))
        pixels[0:clamped] = bytes([2] * clamped)
        return _CustomFrame(
            size=clamped,
            palette=(None, (214, 156, 221), (139, 69, 97)),
            xterm=(0, 176, 96),
            pixels=bytes(pixels),
            mood=self._mood,
        )

    def play_entrance(self, payload: dict[str, Any] | None = None) -> None:
        self.entrances.append(dict(payload or {}))
        self._mood = "entrance"

    def interact(self, action: str = "click", payload: dict[str, Any] | None = None) -> None:
        self.interactions.append((action, dict(payload or {})))
        self._mood = f"interact:{action}"

    def react(self, event_kind: str, payload: dict[str, Any] | None = None) -> None:
        self.events.append((event_kind, dict(payload or {})))
        self._mood = f"event:{event_kind}"

    def reset_idle(self) -> None:
        self.reset_count += 1


class _MutableDoctorSource(StaticDoctorSource):
    def set_snapshot(self, snapshot: DoctorSnapshot) -> None:
        self._snapshot = snapshot


class _MutableRunSource(StaticRunSource):
    def set_records(self, records: tuple[ProcessRecord, ...]) -> None:
        self.records = list(records)


async def _test_decoupling_without_brand_slot() -> bool:
    absent = slots.probe_mascot_slot(entry_points_fn=lambda **_: ())
    if absent.provider is not None or absent.reason != "" or absent.discovered != () or absent.title != "":
        return False
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=None,
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(120, 36)) as pilot:
            await pilot.pause()
            no_dock = len(app.query("#mascot-dock")) == 0 and app.mascot_dock() is None
            no_splitter = len(app.query("#mascot-splitter")) == 0
            await pilot.press("ctrl+b")
            await pilot.pause()
            still_absent = len(app.query("#mascot-dock")) == 0 and app.is_running
            prefs_untouched = not store.path.exists()
            await pilot.press("q")
    return no_dock and no_splitter and still_absent and prefs_untouched


async def _test_entry_point_discovers_brand_slot() -> bool:
    report = slots.probe_mascot_slot()
    if report.provider is None or report.reason != "":
        return False
    descriptor = report.provider.descriptor
    return (
        report.slot == slots.MASCOT_SLOT
        and report.title == "小可"
        and "akaribot.assets.brand.tui_slot:create_mascot_slot" in report.discovered
        and isinstance(report.provider, slots.MascotSlotProvider)
        and descriptor.title == "小可"
        and descriptor.min_size == 25
        and descriptor.max_size == 100
    )


async def _test_custom_third_party_slot_provider() -> bool:
    provider = _CustomSlot()
    if not isinstance(provider, slots.MascotSlotProvider):
        return False
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=provider,
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(app, size=(120, 36)) as pilot:
            await pilot.pause()
            dock = app.mascot_dock()
            if dock is None or not dock.display:
                return False
            title_text = str(app.query_one("#mascot-title", compat.Static).render())
            entrance_mood = dock.mood
            no_caption = len(app.query("#mascot-caption")) == 0
            canvas = dock.query_one("#mascot-canvas", compat.PixelCanvas)
            no_tooltips = all(widget.tooltip is None for widget in app.query("#shell *"))
            rendered_lines = [canvas.render_line(y) for y in range(int(canvas.content_size.height))]
            rendered = "".join(line.text for line in rendered_lines)
            solid_space_ok = any(
                seg.text.strip() == ""
                and seg.style is not None
                and seg.style.bgcolor is not None
                and seg.style.bgcolor.triplet == (214, 156, 221)
                for line in rendered_lines
                for seg in line
            )
            app.show_page("logs")
            await pilot.pause()
            compat.notify(app, "自定义通知内容", severity="information", title="通知标题")
            await pilot.pause()
            await pilot.click("#mascot-canvas", offset=(2, 2))
            await pilot.pause()
            click_mood = dock.mood
            await pilot.press("q")
    event_kinds = [kind for kind, _ in provider.events]
    page_events = [payload.get("page") for kind, payload in provider.events if kind == "page_changed"]
    notify_events = [payload.get("severity") for kind, payload in provider.events if kind == "notify"]
    click_actions = [action for action, _ in provider.interactions]
    return (
        "自定义伙伴" in title_text
        and entrance_mood == "entrance"
        and no_caption
        and no_tooltips
        and len(provider.entrances) == 1
        and ("▄" in rendered and "▀" not in rendered)
        and solid_space_ok
        and "page_changed" in event_kinds
        and "logs" in page_events
        and "information" in notify_events
        and "click" in click_actions
        and click_mood == "interact:click"
    )


async def _test_entrance_and_idle_animations() -> bool:
    provider = slots.load_mascot_slot(seed=7)
    if provider is None:
        return False
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=provider,
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(app, size=(120, 36)) as pilot:
            await pilot.pause()
            dock = app.mascot_dock()
            if dock is None or not dock.display or not dock.is_animating:
                return False
            entrance_frame = provider.render(dock.pixel_size)
            workers_before = [w for w in app.workers if not w.is_finished and not w.is_cancelled]
            for _ in range(4):
                dock._on_tick()
            await pilot.pause()
            workers_after = [w for w in app.workers if not w.is_finished and not w.is_cancelled]
            idle_moods: set[str] = set()
            frames_valid = True
            for step in range(160):
                provider.advance(250)
                if step >= 24 and step % 4 == 0:
                    frame = provider.render(dock.pixel_size)
                    dock._render_current()
                    if len(frame.pixels) != frame.size * frame.size:
                        frames_valid = False
                    idle_moods.add(frame.mood)
            await pilot.press("q")
    non_entrance = idle_moods - {"entrance", "idle"}
    return (
        entrance_frame.mood == "entrance"
        and workers_before == []
        and workers_after == []
        and frames_valid
        and "peek" not in idle_moods
        and len(non_entrance) >= 1
    )


async def _test_direct_user_interactions() -> bool:
    provider = slots.load_mascot_slot(seed=11)
    if provider is None:
        return False
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="modules",
            boot_started_at=time.monotonic(),
            mascot_provider=provider,
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(app, size=(120, 36)) as pilot:
            await pilot.pause()
            await app.modules_page().wait_for_idle()
            await pilot.pause()
            dock = app.mascot_dock()
            if dock is None or not dock.display:
                return False
            _advance_slot(provider)

            # 每次单击错开坐标，避免在短时间窗口内被框架合并为双击事件。
            streak_moods: list[str] = []
            for idx in range(6):
                await pilot.click("#mascot-canvas", offset=(2 + idx * 2, 2))
                await pilot.pause()
                streak_moods.append(provider.render(dock.pixel_size).mood)
                provider.advance(150)

            await pilot.click("#mascot-canvas", offset=(4, 6), times=2)
            await pilot.pause()
            double_click_mood = provider.render(dock.pixel_size).mood

            # 角色框标题栏仅保留关闭按钮（×），验证不挂载额外操作标签。
            header_clean = (
                len(app.query("#mascot-perform")) == 0
                and len(app.query("#mascot-render")) == 0
                and str(app.query_one("#mascot-close", compat.Static).render()) == "×"
            )
            dock.query_one("#mascot-canvas", compat.PixelCanvas).focus()
            await pilot.pause()
            await pilot.press("p")
            await pilot.pause()
            perform_key_mood = provider.render(dock.pixel_size).mood

            app.show_page("modules")
            await pilot.pause()
            _advance_slot(provider)
            focus_before = app.focused
            focus_in_page_before = focus_before is not None and app.page("modules") in focus_before.ancestors_with_self
            await pilot.press("f6")
            await pilot.pause()
            focus_after = app.focused
            f6_mood = provider.render(dock.pixel_size).mood
            await pilot.press("q")

    return (
        header_clean
        and streak_moods[0] in _GREETING_MOODS
        and streak_moods[3] == "flustered"
        and streak_moods[4] == "panic"
        and streak_moods[5] == "dizzy"
        and double_click_mood in _SHOWCASE_SCENES
        and perform_key_mood in _SHOWCASE_SCENES
        and perform_key_mood != double_click_mood
        and focus_in_page_before
        and focus_after is focus_before
        and f6_mood in _GREETING_MOODS
    )


async def _test_page_content_aware_reactions() -> bool:
    provider = slots.load_mascot_slot(seed=19)
    if provider is None:
        return False
    error_doctor = DoctorSnapshot(
        conflicts=(DoctorConflict(kind="port", level="error", message="端口冲突"),),
        error_count=1,
        warning_count=0,
    )
    clean_doctor = DoctorSnapshot(conflicts=(), error_count=0, warning_count=0)
    doctor_source = _MutableDoctorSource(error_doctor)
    run_source = _MutableRunSource(records=(ProcessRecord(state=STATE_RUNNING, pid=1234),))
    log_source = StaticLogSource({"bot_2026-01-01.log": ["INFO startup ok"]})
    config_source = StaticConfigSource(("config",), {"config": (ConfigField("name", value="before"),)})

    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(doctor=doctor_source, run=run_source, logs=log_source, config=config_source),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=provider,
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(app, size=(120, 36)) as pilot:
            await pilot.pause()
            dock = app.mascot_dock()
            if dock is None or not dock.display:
                return False
            _advance_slot(provider)

            def _poll_mood() -> str:
                dock._poll_page_context()
                dock._render_current()
                return provider.render(dock.pixel_size).mood

            app.show_page("doctor")
            doctor_page = app.page("doctor")
            await doctor_page.wait_for_idle()
            await pilot.pause()
            doctor_error_mood = _poll_mood()

            doctor_source.set_snapshot(clean_doctor)
            doctor_page.refresh_report()
            await doctor_page.wait_for_idle()
            await pilot.pause()
            _advance_slot(provider)
            doctor_clean_mood = _poll_mood()

            _advance_slot(provider)
            app.show_page("run")
            run_page = app.page("run")
            await run_page.wait_for_idle()
            await pilot.pause()
            run_running_mood = _poll_mood()

            run_source.set_records((ProcessRecord(state=STATE_STOPPED),))
            run_page.refresh_status(manual=True)
            await run_page.wait_for_idle()
            await pilot.pause()
            _advance_slot(provider)
            run_stopped_mood = _poll_mood()

            app.show_page("logs")
            logs_page = app.page("logs")
            await logs_page.wait_for_idle()
            await pilot.pause()
            _advance_slot(provider)
            logs_page.pause()
            await pilot.pause()
            logs_paused_mood = _poll_mood()

            log_source.append("bot_2026-01-01.log", "ERROR critical fault")
            logs_page.resume()
            await pilot.pause()
            logs_error_mood = _poll_mood()

            app.show_page("config")
            config_page = app.page("config")
            await config_page.wait_for_idle()
            await pilot.pause()
            _advance_slot(provider)
            config_page.row_for("name").set_text("edited")
            await pilot.pause()
            config_dirty_mood = _poll_mood()
            config_page.row_for("name").set_text("before")
            await pilot.pause()

            _advance_slot(provider)
            app.show_page("misc")
            await pilot.pause()
            misc_mood = provider.render(dock.pixel_size).mood

            _advance_slot(provider)
            compat.notify(app, "保存失败详情", severity="error", title="保存失败")
            await pilot.pause()
            notify_error_mood = provider.render(dock.pixel_size).mood

            _advance_slot(provider)
            await pilot.press("ctrl+t")
            await pilot.pause()
            light_mood = provider.render(dock.pixel_size).mood

            await pilot.press("ctrl+t")
            await pilot.pause()
            dark_mood = provider.render(dock.pixel_size).mood
            await pilot.press("q")

    return (
        doctor_error_mood in {"glitch", "cry", "soul_out"}
        and doctor_clean_mood in {"proud", "revive", "touched"}
        and run_running_mood == "cheer"
        and run_stopped_mood in {"sleepy", "yawn", "melt", "paper_doll"}
        and logs_paused_mood == "sip_tea"
        and logs_error_mood in {"panic", "surprise", "soul_out"}
        and config_dirty_mood in {"think", "flustered", "brainstorm", "puff_cheeks"}
        and misc_mood == "reminisce"
        and notify_error_mood in {"panic", "glitch", "soul_out"}
        and light_mood in {"bloom", "preen"}
        and dark_mood in {"wink", "preen"}
    )


async def _test_toggle_and_prefs_persistence() -> bool:
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        base = Path(raw)
        store = TuiPrefsStore(base / "tui.toml")
        provider = slots.load_mascot_slot(seed=7)
        if provider is None:
            return False
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=provider,
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(120, 36)) as pilot:
            await pilot.pause()
            dock = app.mascot_dock()
            if dock is None or not dock.display or not dock.is_animating:
                return False
            _advance_slot(provider)
            dock.interact("click")
            await pilot.press("ctrl+b")
            await pilot.pause()
            disabled_ok = not dock.display and not dock.is_animating and store.load().mascot.enabled is False

            await pilot.press("ctrl+b")
            await pilot.pause()
            reenabled_ok = (
                dock.display
                and dock.is_animating
                and provider.render(dock.pixel_size).mood == "entrance"
                and dock.mood == "entrance"
                and store.load().mascot.enabled is True
            )

            await pilot.click("#mascot-close")
            await pilot.pause()
            close_ok = not dock.display and not dock.is_animating and store.load().mascot.enabled is False
            await pilot.press("q")

        store.update_mascot(enabled=True)
        disabled_override = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_enabled=False,
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(disabled_override, size=(120, 36)) as pilot:
            await pilot.pause()
            override_dock = disabled_override.mascot_dock()
            override_ok = override_dock is not None and not override_dock.display and not override_dock.is_animating
            await pilot.press("q")

        ephemeral_store = TuiPrefsStore(base / "ephemeral.toml")
        no_persist = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=ephemeral_store,
            persist_prefs=False,
        )
        async with compat.app_test(no_persist, size=(120, 36)) as pilot:
            await pilot.pause()
            await pilot.press("ctrl+b")
            await pilot.pause()
            ephemeral_dock = no_persist.mascot_dock()
            no_persist_ok = (
                ephemeral_dock is not None and not ephemeral_dock.display and not ephemeral_store.path.exists()
            )
            await pilot.press("q")

    return disabled_ok and reenabled_ok and close_ok and override_ok and no_persist_ok


async def _test_responsive_autohide_and_resize_scaling() -> bool:
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(app, size=(80, 24)) as pilot:
            await pilot.pause()
            dock = app.mascot_dock()
            splitter = app.query_one("#mascot-splitter", compat.DragHandle)
            nav = app.query_one("#nav")
            content = app.query_one("#content")
            if dock is None:
                return False
            hidden_80 = (
                not dock.display
                and not splitter.display
                and not dock.is_animating
                and content.size.width == app.size.width - nav.outer_size.width
            )

            await pilot.resize_terminal(60, 20)
            await pilot.pause()
            hidden_60 = (
                not dock.display
                and not splitter.display
                and not dock.is_animating
                and content.size.width == app.size.width - nav.outer_size.width
            )

            await pilot.resize_terminal(100, 30)
            await pilot.pause()
            size_100 = dock.pixel_size
            shown_100 = dock.display and splitter.display and dock.is_animating and size_100 >= 25

            await pilot.resize_terminal(120, 34)
            await pilot.pause()
            app.show_page("database")
            await pilot.pause()
            yielded_db = not dock.display and not splitter.display and not dock.is_animating

            app.show_page("misc")
            await pilot.pause()
            restored_misc = dock.display and splitter.display and dock.is_animating

            await pilot.resize_terminal(160, 48)
            await pilot.pause()
            size_160 = dock.pixel_size
            scaled_160 = dock.display and size_160 > size_100
            app.show_page("database")
            await pilot.pause()
            db_wide_shown = dock.display and splitter.display and dock.is_animating
            await pilot.press("q")

    return hidden_80 and hidden_60 and shown_100 and yielded_db and restored_misc and scaled_160 and db_wide_shown


async def _test_drag_and_keyboard_resizing() -> bool:
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(150, 44)) as pilot:
            await pilot.pause()
            shell = app.shell_workspace()
            dock = app.mascot_dock()
            splitter = app.query_one("#mascot-splitter", compat.DragHandle)
            if shell is None or dock is None or not dock.display:
                return False

            width_auto = dock.outer_size.width
            px_auto = dock.pixel_size
            sx = splitter.region.x
            sy = splitter.region.y + splitter.region.height // 2
            await pilot.mouse_down(None, offset=(sx, sy))
            await pilot.hover(None, offset=(sx - 14, sy))
            await pilot.mouse_up(None, offset=(sx - 14, sy))
            await pilot.pause()
            header_after_x = str(app.query_one("#mascot-title", compat.Static).render())
            x_drag_ok = (
                dock.outer_size.width > width_auto
                and dock.pixel_size > px_auto
                and "手动" in header_after_x
                and "shell" in store.load().layouts
            )

            await pilot.click("#mascot-splitter", times=2)
            await pilot.pause()
            header_after_x_reset = str(app.query_one("#mascot-title", compat.Static).render())
            x_reset_ok = "shell" not in store.load().layouts and "手动" not in header_after_x_reset

            moved = shell.move_pane("mascot", "content", "bottom")
            await pilot.pause()
            y_splitter = next(
                (handle for handle in shell.query(compat.DragHandle) if handle.display and handle.axis == "y"),
                None,
            )
            pane_mascot = shell.pane("mascot")
            if not moved or y_splitter is None or pane_mascot is None:
                return False
            height_before_y = pane_mascot.outer_size.height
            px_before_y = dock.pixel_size
            vx = y_splitter.region.x + y_splitter.region.width // 2
            vy = y_splitter.region.y
            await pilot.mouse_down(None, offset=(vx, vy))
            await pilot.hover(None, offset=(vx, max(3, vy - 8)))
            await pilot.mouse_up(None, offset=(vx, max(3, vy - 8)))
            await pilot.pause()
            px_after_y = dock.pixel_size
            y_drag_ok = (
                pane_mascot.outer_size.height > height_before_y
                and px_after_y > px_before_y
                and "shell" in store.load().layouts
            )

            await pilot.press("f8")
            await pilot.pause()
            y_reset_ok = not shell.is_custom_layout and "shell" not in store.load().layouts

            canvas = dock.query_one("#mascot-canvas", compat.PixelCanvas)
            canvas.focus()
            await pilot.pause()
            px_key_base = dock.pixel_size
            await pilot.press("plus")
            await pilot.pause()
            px_key_plus = dock.pixel_size
            plus_ok = px_key_plus > px_key_base and "shell" in store.load().layouts

            await pilot.press("minus")
            await pilot.pause()
            minus_ok = dock.pixel_size < px_key_plus

            await pilot.press("0")
            await pilot.pause()
            zero_ok = not shell.is_custom_layout and "shell" not in store.load().layouts

            await pilot.press("escape")
            await pilot.pause()
            escape_ok = app.focused is not None and app.page("misc") in app.focused.ancestors_with_self
            await pilot.press("q")

    return x_drag_ok and x_reset_ok and y_drag_ok and y_reset_ok and plus_ok and minus_ok and zero_ok and escape_ok


async def _test_cli_flag_parsing() -> bool:
    runner = CliRunner()
    help_result = runner.invoke(main.app, ["tui", "--help"], env={"NO_COLOR": "1", "TERM": "dumb"})
    help_text = _ANSI_ESCAPE.sub("", help_result.output)
    help_ok = (
        help_result.exit_code == 0
        and "--mascot" in help_text
        and "--no-mascot" in help_text
        and "--mascot-size" in help_text
        and "--mascot-render" in help_text
        and "--mascot-placement" in help_text
    )

    recorded: list[dict[str, Any]] = []

    def _capture(**kwargs: Any) -> None:
        recorded.append(dict(kwargs))

    with mock.patch.object(tui_cmd, "run_interactive", side_effect=_capture):
        first = runner.invoke(
            main.app,
            ["tui", "--no-mascot", "--mascot-size", "36", "--mascot-render", "block", "--mascot-placement", "floating"],
        )
        second = runner.invoke(main.app, ["tui", "--mascot", "--no-mouse", "--mascot-placement", "pet"])
        invalid_render = runner.invoke(main.app, ["tui", "--mascot-render", "invalid"])
        invalid_placement = runner.invoke(main.app, ["tui", "--mascot-placement", "invalid"])

    return (
        help_ok
        and first.exit_code == 0
        and second.exit_code == 0
        and invalid_render.exit_code != 0
        and invalid_placement.exit_code != 0
        and recorded
        == [
            {
                "mouse": True,
                "mascot_enabled": False,
                "mascot_size": 36,
                "mascot_render": "block",
                "mascot_placement": "floating",
            },
            {
                "mouse": False,
                "mascot_enabled": True,
                "mascot_size": None,
                "mascot_render": None,
                "mascot_placement": "pet",
            },
        ]
    )


async def _test_render_mode_block_half_auto_and_prefs() -> bool:
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        # 1. 在宽画布下分别按 F7 键、右键点击画布或在画布聚焦时按 m 键打开渲染方式弹窗，验证切换与偏好持久化。
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=_CustomSlot(),
            mascot_size=30,
            mascot_render="block",
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(150, 42)) as pilot:
            await pilot.pause()
            dock = app.mascot_dock()
            if dock is None or not dock.display:
                return False
            canvas = dock.query_one("#mascot-canvas", compat.PixelCanvas)
            lines_block = [canvas.render_line(y) for y in range(int(canvas.content_size.height))]
            text_block = "".join(line.text for line in lines_block)
            block_active_ok = (
                dock.render_mode == "block"
                and dock.effective_render_mode == "block"
                and canvas.render_mode == "block"
                and "▄" not in text_block
                and "▀" not in text_block
                and any(
                    seg.text.strip() == ""
                    and seg.style is not None
                    and seg.style.bgcolor is not None
                    and seg.style.bgcolor.triplet == (214, 156, 221)
                    for line in lines_block
                    for seg in line
                )
            )

            # 按 F7 键打开渲染方式弹窗，按 4 键选择半块字符。
            await pilot.press("f7")
            await pilot.pause()
            f7_dialog_ok = app.screen.id == "mascot-render-screen"
            await pilot.press("4")
            await pilot.pause()
            lines_half = [canvas.render_line(y) for y in range(int(canvas.content_size.height))]
            text_half = "".join(line.text for line in lines_half)
            half_active_ok = (
                dock.render_mode == "half"
                and dock.effective_render_mode == "half"
                and canvas.render_mode == "half"
                and "▄" in text_half
                and "▀" not in text_half
                and store.load().mascot.render_mode == "half"
            )

            # 右键点击画布打开同一弹窗，按 1 键切换至自动。
            await pilot.click("#mascot-canvas", offset=(4, 4), button=3)
            await pilot.pause()
            right_click_dialog_ok = app.screen.id == "mascot-render-screen"
            await pilot.press("1")
            await pilot.pause()
            auto_ok = dock.render_mode == "auto" and store.load().mascot.render_mode == "auto"

            # 聚焦画布按 m 键打开弹窗，按 3 键切换回实色块并验证偏好已持久化。
            canvas.focus()
            await pilot.pause()
            await pilot.press("m")
            await pilot.pause()
            m_dialog_ok = app.screen.id == "mascot-render-screen"
            await pilot.press("3")
            await pilot.pause()
            reblock_ok = (
                dock.render_mode == "block"
                and dock.effective_render_mode == "block"
                and store.load().mascot.render_mode == "block"
            )
            await pilot.press("q")

        # 2. 重新启动时读取已保存的 block 偏好，在窄画布下自动回退至半块字符，扩大终端尺寸后自动生效。
        reloaded = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=_CustomSlot(),
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(reloaded, size=(120, 34)) as pilot:
            await pilot.pause()
            dock2 = reloaded.mascot_dock()
            if dock2 is None or not dock2.display:
                return False
            narrow_fallback_ok = dock2.render_mode == "block" and dock2.effective_render_mode == "half"
            await pilot.resize_terminal(220, 44)
            await pilot.pause()
            wide_block_ok = dock2.effective_render_mode == "block"
            await pilot.press("q")

        # 3. image 模式在不支持原生图像协议的 Apple_Terminal 下自动回退至实色块。
        apple_env = {"TERM_PROGRAM": "Apple_Terminal", "TERM": "xterm-256color"}
        with mock.patch.dict("os.environ", apple_env, clear=True):
            apple_app = TuiApp(
                source=_module_source(),
                sources=_base_sources(),
                initial_page="misc",
                boot_started_at=time.monotonic(),
                mascot_provider=_CustomSlot(),
                mascot_render="image",
                mascot_size=30,
                prefs_store=store,
                persist_prefs=False,
            )
            async with compat.app_test(apple_app, size=(150, 42)) as pilot:
                await pilot.pause()
                dock3 = apple_app.mascot_dock()
                apple_fallback_ok = (
                    dock3 is not None
                    and dock3.display
                    and dock3.render_mode == "image"
                    and dock3.graphics_protocol == ""
                    and dock3.effective_render_mode == "block"
                )
                await pilot.press("q")

        # 4. 支持原生图像协议的终端在 auto 模式下自动启用原生图像绘制方式。
        kitty_env = {"TERM_PROGRAM": "ghostty", "TERM": "xterm-ghostty"}
        with mock.patch.dict("os.environ", kitty_env, clear=True):
            kitty_app = TuiApp(
                source=_module_source(),
                sources=_base_sources(),
                initial_page="misc",
                boot_started_at=time.monotonic(),
                mascot_provider=_CustomSlot(),
                mascot_render="auto",
                prefs_store=store,
                persist_prefs=False,
            )
            async with compat.app_test(kitty_app, size=(150, 42)) as pilot:
                await pilot.pause()
                dock4 = kitty_app.mascot_dock()
                kitty_auto_ok = (
                    dock4 is not None
                    and dock4.display
                    and dock4.graphics_protocol == "kitty"
                    and dock4.effective_render_mode == "image"
                )
                await pilot.press("q")

    return (
        block_active_ok
        and f7_dialog_ok
        and half_active_ok
        and right_click_dialog_ok
        and auto_ok
        and m_dialog_ok
        and reblock_ok
        and narrow_fallback_ok
        and wide_block_ok
        and apple_fallback_ok
        and kitty_auto_ok
    )


async def _test_native_terminal_graphics_protocols() -> bool:
    detect = terminal_graphics.detect_graphics_protocol
    detect_ok = (
        detect({"TERM": "xterm-kitty", "KITTY_WINDOW_ID": "1"}) == "kitty"
        and detect({"TERM_PROGRAM": "ghostty", "TERM": "xterm-ghostty"}) == "kitty"
        and detect({"TERM_PROGRAM": "WezTerm", "TERM": "xterm-256color"}) == "kitty"
        and detect({"TERM_PROGRAM": "iTerm.app", "TERM": "xterm-256color"}) == "iterm2"
        and detect({"TERM_PROGRAM": "WarpTerminal", "TERM": "xterm-256color"}) == "iterm2"
        and detect({"TERM": "foot"}) == "sixel"
        and detect({"TERM_PROGRAM": "Apple_Terminal", "TERM": "xterm-256color"}) == ""
        and detect({"TERM": "xterm-kitty", "TMUX": "/tmp/tmux-1000/default"}) == ""
        and detect({"TERM_PROGRAM": "Apple_Terminal", "AKARIBOT_TUI_GRAPHICS": "kitty"}) == "kitty"
        and detect({"TERM": "xterm-kitty", "AKARIBOT_TUI_GRAPHICS": "none"}) == ""
    )

    frame = _CustomSlot().render(25)
    rgba, width, height = terminal_graphics.scale_indexed_to_rgba(frame.pixels, frame.size, frame.palette, scale=2)
    png_bytes = terminal_graphics.encode_png(rgba, width, height)
    padded_rgba, padded_w, padded_h = terminal_graphics.scale_indexed_to_rgba(
        frame.pixels,
        frame.size,
        frame.palette,
        scale=2,
        bg_rgb=(36, 23, 39),
        pad_top=3,
        offset_y=-1,
    )
    png_ok = (
        width == 50
        and height == 50
        and len(rgba) == 50 * 50 * 4
        and padded_w == 50
        and padded_h == 56
        and padded_rgba[:4] == bytes((36, 23, 39, 255))
        and padded_rgba[4 * 50 * 4 : 4 * 50 * 4 + 4] == bytes((139, 69, 97, 255))
        and png_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        and b"IHDR" in png_bytes
        and b"IEND" in png_bytes
    )

    # 非 1:2 单元格终端（如 iTerm2 14×34 单元格）应按真实单元格高宽比计算等比占位尺寸。
    aspect_box_wide = terminal_graphics.compute_native_cell_box(50, 13, 25, 28, cell_aspect=34.0 / 14.0)
    aspect_box_narrow = terminal_graphics.compute_native_cell_box(28, 32, 28, 32, cell_aspect=34.0 / 14.0)
    aspect_ok = aspect_box_wide == (28, 13) and aspect_box_narrow == (28, 13)

    kitty_seq = terminal_graphics.encode_native_frame(frame, "kitty", 26, 13, image_id=1)
    kitty_clear = terminal_graphics.encode_kitty_clear(image_id=1)
    iterm_seq = terminal_graphics.encode_native_frame(frame, "iterm2", 26, 13)
    sixel_seq = terminal_graphics.encode_native_frame(frame, "sixel", 26, 13)
    wrapped = terminal_graphics.wrap_positioned_sequence(kitty_seq, 4, 20)
    encode_ok = (
        kitty_seq.startswith("\x1b_Ga=T,f=100,i=1,p=1,c=26,r=13,C=1,q=2,")
        and kitty_seq.endswith("\x1b\\")
        and kitty_clear == "\x1b_Ga=d,d=I,i=1,q=2;\x1b\\"
        and iterm_seq.startswith("\x1b]1337;File=inline=1;")
        and iterm_seq.endswith("\x07")
        and sixel_seq.startswith('\x1bP0;1;0q"1;1;')
        and sixel_seq.endswith("\x1b\\")
        and wrapped.startswith("\x1b[?2026h\x1b7\x1b[4;20H")
        and wrapped.endswith("\x1b8\x1b[?2026l")
    )

    # 验证画布在存在终端驱动时输出 Kitty 序列，模态框打开遮挡时自动清理并回退至字符渲染。
    written: list[str] = []

    class _FakeDriver:
        def write(self, data: str) -> None:
            written.append(data)

    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        with mock.patch.dict("os.environ", {"TERM_PROGRAM": "ghostty", "TERM": "xterm-ghostty"}, clear=True):
            app = TuiApp(
                source=_module_source(),
                sources=_base_sources(),
                initial_page="misc",
                boot_started_at=time.monotonic(),
                mascot_provider=_CustomSlot(),
                mascot_render="image",
                prefs_store=store,
                persist_prefs=False,
            )
            async with compat.app_test(app, size=(120, 36)) as pilot:
                await pilot.pause()
                dock = app.mascot_dock()
                if dock is None:
                    return False
                canvas = dock.query_one("#mascot-canvas", compat.PixelCanvas)
                fake_driver = _FakeDriver()
                with mock.patch.object(canvas, "_terminal_driver", return_value=fake_driver):
                    canvas._flush_native_image()
                    emitted_kitty = any("\x1b_Ga=T,f=100,i=1,p=1," in chunk for chunk in written)
                    await pilot.press("f7")
                    await pilot.pause()
                    fallback_lines = [canvas.render_line(y).text for y in range(int(canvas.content_size.height))]
                    cleared_on_modal = any("\x1b_Ga=d,d=I,i=1,q=2;\x1b\\" in chunk for chunk in written)
                    fallback_on_modal = any("▄" in line for line in fallback_lines)
                    await pilot.press("escape")
                    await pilot.pause()
                await pilot.press("q")

        # 验证 iTerm2 协议下跳过相同内容帧的重复写入，新帧原地覆盖并避免画布空白重绘。
        iterm_written: list[str] = []

        class _ItermFakeDriver:
            def write(self, data: str) -> None:
                iterm_written.append(data)

            def flush(self) -> None:
                return None

        with mock.patch.dict("os.environ", {"TERM_PROGRAM": "iTerm.app", "TERM": "xterm-256color"}, clear=True):
            iterm_app = TuiApp(
                source=_module_source(),
                sources=_base_sources(),
                initial_page="misc",
                boot_started_at=time.monotonic(),
                mascot_provider=_CustomSlot(),
                mascot_render="auto",
                prefs_store=store,
                persist_prefs=False,
            )
            async with compat.app_test(iterm_app, size=(120, 36)) as pilot:
                await pilot.pause()
                iterm_dock = iterm_app.mascot_dock()
                if iterm_dock is None:
                    return False
                iterm_canvas = iterm_dock.query_one(compat.PixelCanvas)
                if iterm_dock._timer is not None:
                    iterm_dock._timer.pause()
                iterm_driver = _ItermFakeDriver()
                with (
                    mock.patch.object(iterm_canvas, "_terminal_driver", return_value=iterm_driver),
                    mock.patch.object(iterm_canvas, "_native_cell_aspect", return_value=34.0 / 14.0),
                ):
                    iterm_canvas._flush_native_image()
                    first_count = len(iterm_written)
                    iterm_emitted = first_count == 1 and "\x1b]1337;File=inline=1;" in iterm_written[0]

                    same_frame = _CustomFrame(
                        size=iterm_canvas._frame.size,
                        palette=iterm_canvas._frame.palette,
                        xterm=iterm_canvas._frame.xterm,
                        pixels=iterm_canvas._frame.pixels,
                        offset=iterm_canvas._frame.offset,
                        pivot2=iterm_canvas._frame.pivot2,
                        headroom=iterm_canvas._frame.headroom,
                        mood=iterm_canvas._frame.mood,
                    )
                    refresh_calls = 0
                    original_refresh = iterm_canvas.refresh

                    def _counting_refresh(*args: Any, **kwargs: Any) -> Any:
                        nonlocal refresh_calls
                        refresh_calls += 1
                        return original_refresh(*args, **kwargs)

                    with mock.patch.object(iterm_canvas, "refresh", side_effect=_counting_refresh):
                        iterm_canvas.set_frame(same_frame)
                        await pilot.pause()
                        dedup_ok = len(iterm_written) == first_count and refresh_calls == 0

                        changed_pixels = bytearray(same_frame.pixels)
                        changed_pixels[0] = 1
                        next_frame = _CustomFrame(
                            size=same_frame.size,
                            palette=same_frame.palette,
                            xterm=same_frame.xterm,
                            pixels=bytes(changed_pixels),
                            offset=same_frame.offset,
                            pivot2=same_frame.pivot2,
                            headroom=same_frame.headroom,
                            mood="smile",
                        )
                        iterm_canvas.set_frame(next_frame)
                        await pilot.pause()
                        inplace_update_ok = len(iterm_written) == first_count + 1 and refresh_calls == 0

                    # 画布被框架重绘清空后，即使帧内容未变也必须重新发送原生图像。
                    iterm_canvas.render_line(0)
                    await pilot.pause()
                    iterm_canvas._flush_native_image()
                    redraw_after_repaint_ok = len(iterm_written) >= first_count + 2
                await pilot.press("q")

    return (
        detect_ok
        and png_ok
        and aspect_ok
        and encode_ok
        and emitted_kitty
        and cleared_on_modal
        and fallback_on_modal
        and iterm_emitted
        and dedup_ok
        and inplace_update_ok
        and redraw_after_repaint_ok
    )


async def _test_mascot_three_placement_modes() -> bool:
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="dashboard",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(140, 42)) as pilot:
            await pilot.pause()
            await app.page("dashboard").wait_for_idle()
            await pilot.pause()
            shell = app.shell_workspace()
            if shell is None:
                return False

            # 1. 按 F9 键打开位置弹窗并选择“侧边栏下方”，验证仅外层显示且任意页面内部无角色框。
            await pilot.press("f9")
            await pilot.pause()
            f9_dialog_ok = app.screen.id == "mascot-placement-screen"
            await pilot.press("1")
            await pilot.pause()
            pane_nav = shell.pane("nav")
            pane_mascot = shell.pane("mascot")
            sidebar_geom_ok = (
                app.mascot_placement == "shell"
                and pane_nav is not None
                and pane_mascot is not None
                and pane_mascot.display
                and pane_mascot.region.x == pane_nav.region.x
                and pane_mascot.region.y > pane_nav.region.y
                and store.load().mascot.placement == "shell"
            )
            sidebar_no_inner_ok = True
            for page_key in ("dashboard", "logs", "run", "misc"):
                app.show_page(page_key)
                await pilot.pause()
                page_ws = next(iter(app.page(page_key).query(compat.DockWorkspace)), None)
                if page_ws is None or page_ws.pane("mascot") is not None and page_ws.pane("mascot").display:
                    sidebar_no_inner_ok = False
                if not pane_mascot.display:
                    sidebar_no_inner_ok = False

            # 2. 在画布聚焦时按 f 键打开位置弹窗并切换至页内独立模式，验证各页挂载独立实例且隐藏页面暂停。
            app.show_page("dashboard")
            await pilot.pause()
            shell_dock = app.mascot_dock()
            if shell_dock is None:
                return False
            shell_dock.query_one(compat.PixelCanvas).focus()
            await pilot.pause()
            await pilot.press("f")
            await pilot.pause()
            f_dialog_ok = app.screen.id == "mascot-placement-screen"
            await pilot.press("3")
            await pilot.pause()
            await pilot.pause()
            dash_dock = app.mascot_dock()
            dash_ws = app.page("dashboard").query_one("#dashboard-body", compat.DockWorkspace)
            page_dash_ok = (
                app.mascot_placement == "page"
                and not pane_mascot.display
                and app.mascot_host_workspace() is dash_ws
                and dash_dock is not None
                and dash_dock.display
                and dash_dock.is_animating
                and store.load().mascot.placement == "page"
            )

            app.show_page("logs")
            await pilot.pause()
            await pilot.pause()
            logs_dock = app.mascot_dock()
            logs_ws = app.page("logs").query_one(compat.DockWorkspace)
            page_logs_ok = (
                app.mascot_host_workspace() is logs_ws
                and logs_dock is not None
                and logs_dock is not dash_dock
                and logs_dock._provider is not dash_dock._provider
                and logs_dock.display
                and logs_dock.is_animating
                and not dash_dock.is_animating
                and not pane_mascot.display
            )

            app.show_page("run")
            await pilot.pause()
            await pilot.pause()
            run_dock = app.mascot_dock()
            app.show_page("misc")
            await pilot.pause()
            await pilot.pause()
            misc_dock = app.mascot_dock()
            page_single_ok = (
                run_dock is not None
                and misc_dock is not None
                and run_dock is not misc_dock
                and misc_dock.display
                and misc_dock.is_animating
                and not run_dock.is_animating
                and not logs_dock.is_animating
            )

            # 3. 切换至独立自由浮层，验证移动、边框缩放、键盘缩放、页面无挤压且浮层外区域仍可直接点击。
            await pilot.press("f9")
            await pilot.pause()
            await pilot.press("4")
            await pilot.pause()
            overlay = app.floating_mascot_overlay()
            float_dock = app.mascot_dock()
            if overlay is None or float_dock is None:
                return False
            float_open_ok = (
                app.mascot_placement == "floating"
                and app.mascot_host_workspace() is None
                and overlay.display
                and float_dock.display
                and float_dock.is_animating
                and not pane_mascot.display
                and not misc_dock.display
                and store.load().mascot.placement == "floating"
            )

            # 拖拽浮层标题栏至屏幕中心上方，并拖拽右下角扩大尺寸。
            orig_x, orig_y, orig_w, orig_h = overlay.geometry
            hx = overlay.region.x + 6
            hy = overlay.region.y + 1
            await pilot.mouse_down(None, offset=(hx, hy))
            await pilot.hover(None, offset=(max(28, orig_x - 24), max(4, orig_y - 8)))
            await pilot.mouse_up(None, offset=(max(28, orig_x - 24), max(4, orig_y - 8)))
            await pilot.pause()
            moved_x, moved_y, moved_w, moved_h = overlay.geometry
            float_move_ok = (moved_x, moved_y) != (orig_x, orig_y) and store.load().mascot.float_x == moved_x

            se_x = overlay.region.right - 1
            se_y = overlay.region.bottom - 1
            await pilot.mouse_down(None, offset=(se_x, se_y))
            await pilot.hover(None, offset=(se_x + 8, se_y + 4))
            await pilot.mouse_up(None, offset=(se_x + 8, se_y + 4))
            await pilot.pause()
            resized_x, resized_y, resized_w, resized_h = overlay.geometry
            float_resize_ok = (
                resized_w > moved_w
                and resized_h > moved_h
                and store.load().mascot.float_width == resized_w
                and store.load().mascot.float_height == resized_h
            )

            # 浮层画布聚焦时按 +、- 键缩放，再点击浮层外的侧边栏仍可正常切换页面。
            float_dock.query_one(compat.PixelCanvas).focus()
            await pilot.pause()
            await pilot.press("plus")
            await pilot.pause()
            plus_w = overlay.geometry[2]
            await pilot.press("minus")
            await pilot.pause()
            float_keys_ok = plus_w > resized_w and overlay.geometry[2] < plus_w

            await pilot.click("#nav-logs")
            await pilot.pause()
            click_through_ok = app.active_page == "logs" and overlay.display

            # 浮层状态下按 Ctrl+B 键停用再启用，位置与模式保持不变。
            await pilot.press("ctrl+b")
            await pilot.pause()
            float_hide_ok = not overlay.display and not float_dock.is_animating
            await pilot.press("ctrl+b")
            await pilot.pause()
            float_reopen_ok = overlay.display and float_dock.is_animating and app.mascot_placement == "floating"
            saved_geom = overlay.geometry
            await pilot.press("q")

        # 4. 重启后自动还原浮层位置与尺寸，按 F8 键重置回外层默认布局。
        restored = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="dashboard",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(restored, size=(140, 42)) as pilot:
            await pilot.pause()
            r_overlay = restored.floating_mascot_overlay()
            restored_float_ok = (
                restored.mascot_placement == "floating"
                and r_overlay is not None
                and r_overlay.display
                and r_overlay.geometry == saved_geom
            )
            await pilot.press("f8")
            await pilot.pause()
            f8_reset_ok = (
                restored.mascot_placement == "shell"
                and r_overlay is not None
                and not r_overlay.display
                and restored.mascot_host_workspace() is restored.shell_workspace()
                and store.load().mascot.placement == "shell"
            )
            await pilot.press("q")

        # 5. CLI --mascot-placement 覆盖仅对当前会话生效，无品牌插槽时忽略所有位置偏好。
        override_app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            mascot_placement="floating",
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(override_app, size=(140, 42)) as pilot:
            await pilot.pause()
            ov_overlay = override_app.floating_mascot_overlay()
            cli_override_ok = (
                override_app.mascot_placement == "floating"
                and ov_overlay is not None
                and ov_overlay.display
                and store.load().mascot.placement == "shell"
            )
            await pilot.press("q")

        store.update_mascot(placement="floating", float_x=20, float_y=5, float_width=34, float_height=18)
        no_brand = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=None,
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(no_brand, size=(140, 42)) as pilot:
            await pilot.pause()
            no_brand_ok = (
                no_brand.floating_mascot_overlay() is None
                and len(no_brand.query("#mascot-float")) == 0
                and len(no_brand.query("#pane-mascot")) == 0
            )
            await pilot.press("q")

    return (
        f9_dialog_ok
        and sidebar_geom_ok
        and sidebar_no_inner_ok
        and f_dialog_ok
        and page_dash_ok
        and page_logs_ok
        and page_single_ok
        and float_open_ok
        and float_move_ok
        and float_resize_ok
        and float_keys_ok
        and click_through_ok
        and float_hide_ok
        and float_reopen_ok
        and restored_float_ok
        and f8_reset_ok
        and cli_override_ok
        and no_brand_ok
    )


async def _test_mascot_bottom_transparent_pet_mode() -> bool:
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="dashboard",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            mascot_render="half",
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(app, size=(140, 42)) as pilot:
            await pilot.pause()
            await app.page("dashboard").wait_for_idle()
            await pilot.pause()

            # 1. 进入独立浮层后拖拽至页面底部，验证拖拽中透明预览与释放后进入底部透明桌宠模式。
            app.set_mascot_placement("floating", float_pos=(20, 12), notify_user=False)
            await pilot.pause()
            overlay = app.floating_mascot_overlay()
            dock = app.mascot_dock()
            if overlay is None or dock is None:
                return False
            canvas = dock.query_one(compat.PixelCanvas)
            _advance_slot(dock._provider, steps=30)
            dock._render_current()

            hx, hy = overlay.region.x + 6, overlay.region.y + 1
            await pilot.mouse_down(None, offset=(hx, hy))
            await pilot.hover(None, offset=(26, 39))
            await pilot.pause()
            drag_preview_ok = overlay.has_class("-pet-ready") and canvas.transparent_bg
            await pilot.mouse_up(None, offset=(26, 39))
            await pilot.pause()
            entered_pet_ok = (
                app.mascot_pet_mode
                and overlay.pet_mode
                and overlay.has_class("-pet-mode")
                and canvas.transparent_bg
                and overlay.geometry[1] == 25
                and store.load().mascot.float_pet is True
            )

            # 2. 透明背景可透出下层概览页真实文案，且每行总显示宽度保持完整，中文宽字符排版准确。
            half_lines = [canvas.render_line(y) for y in range(int(canvas.content_size.height))]
            half_passthrough_ok = any(any(ch not in " ▄▀" for ch in strip.text) for strip in half_lines) and all(
                compat.display_width(strip.text) == int(canvas.content_size.width) for strip in half_lines
            )

            dock.set_render_mode("block")
            await pilot.pause()
            block_lines = [canvas.render_line(y) for y in range(int(canvas.content_size.height))]
            block_passthrough_ok = any(any(ch not in " ▄▀" for ch in strip.text) for strip in block_lines) and all(
                compat.display_width(strip.text) == int(canvas.content_size.width) for strip in block_lines
            )
            dock.set_render_mode("half")
            await pilot.pause()

            # 3. 推进桌宠漫步状态机，验证角色转向行走、浮层沿底边平移、画布内无额外偏移且模态弹窗期间暂停。
            start_x = overlay.geometry[0]
            app._pet_walk_timer_s = 0.05
            moved_any = False
            saw_walk = False
            for _ in range(32):
                dock._provider.advance(100)
                if app.advance_pet_walk(0.1, mood="idle"):
                    moved_any = True
                if dock._provider._pose.action in ("turn", "walk"):
                    saw_walk = True
            await pilot.pause()
            walk_x = overlay.geometry[0]
            walk_ok = (
                moved_any
                and saw_walk
                and walk_x != start_x
                and overlay.geometry[1] == 25
                and dock._provider.render(28).offset[0] == 0
            )

            await pilot.press("f9")
            await pilot.pause()
            modal_paused_ok = not app.advance_pet_walk(0.5, mood="idle")
            await pilot.press("escape")
            await pilot.pause()

            # 4. 桌宠模式下直接单击暂停漫步并响应互动，滚轮缩放后双脚仍紧贴底栏上方。
            cx = overlay.region.x + overlay.region.width // 2
            cy = overlay.region.y + overlay.region.height // 2
            await pilot.mouse_down(None, offset=(cx, cy))
            await pilot.mouse_up(None, offset=(cx, cy))
            await pilot.pause()
            click_stop_ok = app._pet_walk_state == "resting" and dock._provider._mood != "walk"

            old_h = overlay.geometry[3]
            dock._on_canvas_scroll(1)
            await pilot.pause()
            resized_y = overlay.geometry[1]
            resized_h = overlay.geometry[3]
            resize_floor_ok = resized_h > old_h and resized_y + resized_h == 41

            # 5. 直接按住桌宠向上拖拽至实例清单中央区域，退出桌宠模式并恢复常规有框浮层。
            inst_pane = app.page("dashboard").query_one(compat.DockWorkspace).pane("instances")
            if inst_pane is None:
                return False
            up_x = inst_pane.region.x + inst_pane.region.width // 2
            up_y = inst_pane.region.y + inst_pane.region.height // 2
            cx = overlay.region.x + overlay.region.width // 2
            cy = overlay.region.y + overlay.region.height // 2
            await pilot.mouse_down(None, offset=(cx, cy))
            await pilot.hover(None, offset=(up_x, up_y))
            await pilot.mouse_up(None, offset=(up_x, up_y))
            await pilot.pause()
            drag_up_exit_ok = (
                not app.mascot_pet_mode
                and not overlay.pet_mode
                and not canvas.transparent_bg
                and app.mascot_placement == "floating"
                and store.load().mascot.float_pet is False
            )

            # 6. 按 F9 键选择 5 可切换回底部透明桌宠并保存偏好。
            await pilot.press("f9")
            await pilot.pause()
            await pilot.press("5")
            await pilot.pause()
            f9_pet_ok = (
                app.mascot_pet_mode
                and overlay.pet_mode
                and canvas.transparent_bg
                and store.load().mascot.float_pet is True
            )
            await pilot.press("q")

        # 7. 重启恢复底部透明桌宠模式、按 F8 键重置，以及 --mascot-placement pet 启动覆盖校验。
        restored = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="dashboard",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(restored, size=(140, 42)) as pilot:
            await pilot.pause()
            r_ov = restored.floating_mascot_overlay()
            r_dock = restored.mascot_dock()
            restored_pet_ok = (
                restored.mascot_pet_mode
                and r_ov is not None
                and r_ov.display
                and r_ov.pet_mode
                and r_dock is not None
                and r_dock.transparent_bg
            )
            await pilot.press("f8")
            await pilot.pause()
            reset_ok = not restored.mascot_pet_mode and store.load().mascot.float_pet is False
            await pilot.press("q")

        cli_pet_app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="misc",
            boot_started_at=time.monotonic(),
            mascot_provider=slots.load_mascot_slot(seed=7),
            mascot_placement="pet",
            prefs_store=store,
            persist_prefs=True,
        )
        async with compat.app_test(cli_pet_app, size=(140, 42)) as pilot:
            await pilot.pause()
            cli_pet_ok = (
                cli_pet_app.mascot_pet_mode
                and cli_pet_app.floating_mascot_overlay() is not None
                and cli_pet_app.floating_mascot_overlay().pet_mode
                and store.load().mascot.float_pet is False
            )
            await pilot.press("q")

        # 8. 原生图像协议在透明桌宠模式下输出透明背景 PNG，保持透明通道完整。
        iterm_written: list[str] = []

        class _PetDriver:
            def write(self, data: str) -> None:
                iterm_written.append(data)

            def flush(self) -> None:
                return None

        with mock.patch.dict("os.environ", {"TERM_PROGRAM": "iTerm.app", "TERM": "xterm-256color"}, clear=True):
            native_pet = TuiApp(
                source=_module_source(),
                sources=_base_sources(),
                initial_page="misc",
                boot_started_at=time.monotonic(),
                mascot_provider=_CustomSlot(),
                mascot_render="auto",
                mascot_placement="pet",
                prefs_store=store,
                persist_prefs=False,
            )
            async with compat.app_test(native_pet, size=(140, 42)) as pilot:
                await pilot.pause()
                n_dock = native_pet.mascot_dock()
                if n_dock is None:
                    return False
                n_canvas = n_dock.query_one(compat.PixelCanvas)
                if n_dock._timer is not None:
                    n_dock._timer.pause()
                with (
                    mock.patch.object(n_canvas, "_terminal_driver", return_value=_PetDriver()),
                    mock.patch.object(n_canvas, "_native_cell_aspect", return_value=2.0),
                ):
                    n_canvas._flush_native_image()
                    native_transparent_ok = (
                        n_canvas.transparent_bg
                        and len(iterm_written) == 1
                        and "\x1b]1337;File=inline=1;" in iterm_written[0]
                        and n_canvas._last_native_signature is not None
                        and n_canvas._last_native_signature[3] is None
                    )
                await pilot.press("q")

    return (
        drag_preview_ok
        and entered_pet_ok
        and half_passthrough_ok
        and block_passthrough_ok
        and walk_ok
        and modal_paused_ok
        and click_stop_ok
        and resize_floor_ok
        and drag_up_exit_ok
        and f9_pet_ok
        and restored_pet_ok
        and reset_ok
        and cli_pet_ok
        and native_transparent_ok
    )


async def _test_clean_quit_and_focus_invariants() -> bool:
    provider = slots.load_mascot_slot(seed=7)
    if provider is None:
        return False
    with TemporaryDirectory(prefix="akari-mascot-") as raw:
        store = TuiPrefsStore(Path(raw) / "tui.toml")
        app = TuiApp(
            source=_module_source(),
            sources=_base_sources(),
            initial_page="dashboard",
            boot_started_at=time.monotonic(),
            mascot_provider=provider,
            prefs_store=store,
            persist_prefs=False,
        )
        async with compat.app_test(app, size=(120, 36)) as pilot:
            await pilot.pause()
            await app.page("dashboard").wait_for_idle()
            await pilot.pause()
            dock = app.mascot_dock()
            active_ok = dock is not None and dock.display and dock.is_animating
            focus_in_page = app.focused is not None and app.page("dashboard") in app.focused.ancestors_with_self
            await pilot.press("q")
            await pilot.pause()
            quit_ok = bool(app._exit) and len(app.screen_stack) == 1
    return active_ok and focus_in_page and quit_ok


@func_case
async def test_tui_mascot(tester: Tester):
    """cli.tui.mascot 角色装饰插槽、交互反应与偏好持久化测试"""
    _use_cli_locale()
    await tester.test(_test_decoupling_without_brand_slot, "缺少品牌插槽时不挂载停靠区且按 Ctrl+B 键保持应用运行")
    await tester.test(_test_entry_point_discovers_brand_slot, "入口发现机制加载品牌包小可插槽")
    await tester.test(_test_custom_third_party_slot_provider, "自定义第三方插槽可挂载渲染并接收界面事件")
    await tester.test(_test_entrance_and_idle_animations, "登场表演与待机动画正常运行且不新增后台任务")
    await tester.test(_test_direct_user_interactions, "点击连击升级、双击表演与按 F6 键均保持页面焦点")
    await tester.test(_test_page_content_aware_reactions, "页面切换、实时状态、错误通知与主题切换触发对应反馈")
    await tester.test(_test_toggle_and_prefs_persistence, "开关切换、关闭按钮、启动覆盖与偏好持久化正确")
    await tester.test(_test_responsive_autohide_and_resize_scaling, "窄屏幕终端下自动隐藏并在扩大终端时提升像素分辨率")
    return tester


@func_case
async def test_tui_mascot_rendering_and_modes(tester: Tester):
    """cli.tui.mascot 角色拖拽缩放、渲染模式与位置模式测试"""
    _use_cli_locale()
    await tester.test(_test_drag_and_keyboard_resizing, "水平与垂直拖拽、双击重置及画布键盘缩放生效")
    await tester.test(
        _test_cli_flag_parsing,
        "命令行参数 --mascot、--no-mascot、--mascot-size、--mascot-render 与 --mascot-placement 解析并原样传递",
    )
    await tester.test(
        _test_render_mode_block_half_auto_and_prefs,
        "弹窗切换自动、原生图像、实色块与半块方式及回退持久化生效",
    )
    await tester.test(
        _test_native_terminal_graphics_protocols,
        "终端原生图像协议探测、编码与模态遮挡清理回退正确",
    )
    await tester.test(
        _test_mascot_three_placement_modes,
        "侧边栏下方外层停靠、各页独立渲染与独立自由浮层 3 种位置模式及持久化生效",
    )
    await tester.test(
        _test_mascot_bottom_transparent_pet_mode,
        "浮层拖至底部进入透明桌宠模式、透出下层页面、自主漫步与交互退出生效",
    )
    await tester.test(_test_clean_quit_and_focus_invariants, "动画运行期间初始焦点位于当前页面且按 q 键直接退出")
    return tester
