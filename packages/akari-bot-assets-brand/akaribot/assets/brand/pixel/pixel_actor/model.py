from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Mapping

if TYPE_CHECKING:
    from PIL.Image import Image

    from .layout import Layout


DIRECTIONS = ("front", "front_right", "right", "back_right", "back", "back_left", "left", "front_left")


@dataclass(frozen=True)
class Face:
    right: float = 1
    left: float = 1
    curve: float = 0
    brow: float = 0
    gaze: float = 0
    down: float = 0
    blush: float = 0
    smile: float = 1
    jaw: float = 0
    lean: float = 0
    lift: float = 0
    tear: float = 0
    question: float = 0
    sob: float = 0
    heart: float = 0
    star: float = 0
    spiral: float = 0
    eye_style: str = ""
    eye_phase: float = 0.0
    mouth_style: str = ""
    tint: float = 0.0
    accent: str = ""
    accent_level: float = 0.0
    arm_weight: float = 0.0
    arm_lx: float = 30.5
    arm_ly: float = 72.0
    arm_rx: float = 69.5
    arm_ry: float = 72.0
    arm_fold: str = ""
    arm_prop: str = ""
    body_scale: float = 1.0
    body_angle: float = 0.0
    head_angle: float = 0.0
    squash: float = 0.0


@dataclass(frozen=True)
class Pose:
    time_ms: int = 0
    action: str = "idle"
    head: int = 0
    shoulder: int = 0
    skirt: int = 0
    feet: int = 0
    face: Face = Face()
    position: float = 0
    height: float = 0
    crouch: float = 0
    breath: float = 0
    inhale: float = 0
    bob: float = 0
    right_step: float = 0
    left_step: float = 0
    right_lift: float = 0
    left_lift: float = 0
    support: str = "both"
    hair_swing: float = 0
    hair_lift: float = 0
    hem_swing: float = 0
    ribbon_swing: float = 0
    ribbon_lift: float = 0
    gesture: str = ""
    gesture_ms: int = 0
    gesture_weight: float = 0

    @classmethod
    def standing(cls, direction: str = "front") -> Pose:
        angle = DIRECTIONS.index(direction)
        return cls(head=angle, shoulder=angle, skirt=angle, feet=angle)


@dataclass(frozen=True)
class Event:
    time_ms: int
    kind: str
    side: str = ""


@dataclass(frozen=True)
class Frame:
    image: Image
    pivot2: tuple[int, int]
    offset: tuple[int, int]
    overflow: int = 0
    soles: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class CharacterSpec:
    palette: Mapping[str, str]
    expressions: Mapping[str, Face]
    paint: Callable[[Layout, Pose], Frame]
    stride: float = 0.32
    peak: float = 0.12
    animate_face: Callable[[str, Face, int, str], Face] | None = None
    face_durations: Mapping[str, int] | None = None
    no_blink_faces: frozenset[str] = frozenset()
