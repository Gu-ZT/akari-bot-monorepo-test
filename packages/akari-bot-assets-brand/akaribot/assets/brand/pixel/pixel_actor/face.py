from dataclasses import fields, replace
from math import cos, tau
from random import Random

from .model import Face

_DISCRETE_FIELDS = frozenset(("eye_style", "mouth_style", "arm_fold"))
_DELAYED_FIELDS = frozenset(("jaw", "smile", "blush"))
_DEFAULT_NO_BLINK = frozenset(("happy", "laugh", "wink", "sleepy", "sad", "cry"))
_DEFAULT_DURATIONS = {"happy": 220, "sleepy": 240, "wink": 120, "surprise": 120}


def smooth(value):
    value = min(1, max(0, value))
    return value * value * (3 - 2 * value)


def blend(source, target, elapsed, duration=160):
    result = {}
    base = smooth(elapsed / max(1, duration))
    for field in fields(Face):
        name = field.name
        origin = getattr(source, name)
        goal = getattr(target, name)
        if name in _DISCRETE_FIELDS:
            result[name] = goal if base >= 0.5 else origin
            continue
        if name in ("accent", "arm_prop"):
            if origin == goal:
                result[name] = origin
            elif origin and not goal:
                result[name] = "" if base >= 0.99 else origin
            elif not origin and goal:
                result[name] = goal if base > 0 else ""
            else:
                result[name] = goal if base >= 0.5 else origin
            continue
        delay = 40 if name in _DELAYED_FIELDS else 0
        progress = smooth((elapsed - delay) / max(1, duration - delay)) if delay else base
        result[name] = origin + (goal - origin) * progress
    return Face(**result)


def blink(elapsed):
    if elapsed < 0 or elapsed >= 200:
        return 1
    if elapsed <= 80:
        return 1 - elapsed / 80
    if elapsed <= 120:
        return (elapsed - 80) / 80
    return 0.5 + (elapsed - 120) / 160


_blink = blink


def _legacy_animate(name, target, elapsed, side):
    if name == "wink" and side == "left":
        target = replace(target, right=target.left, left=target.right, lean=-target.lean)
    if name == "laugh":
        pulse = (1 - cos(tau * elapsed / 320)) / 2
        target = replace(target, lift=pulse, jaw=0.65 + 0.35 * pulse)
    if name == "sleepy":
        phase = elapsed % 2000
        open_amount = 0.42 * (1 - smooth((phase - 360) / 280)) + 0.58 * smooth((phase - 1200) / 400)
        target = replace(target, right=open_amount, left=open_amount)
    if name == "sad":
        amount = 0.83 * _blink((elapsed - 520) / 2)
        target = replace(target, right=amount, left=amount)
    if name == "shy":
        target = replace(target, gaze=-1 + smooth((elapsed - 550) / 350))
    if name == "puzzled":
        target = replace(target, lean=1 - smooth((elapsed - 480) / 300))
    if name == "question":
        target = replace(target, gaze=1 - 1.6 * smooth((elapsed - 600) / 320), lift=0.55 * _blink(elapsed - 380))
    if name == "cry":
        sob = (1 - cos(tau * elapsed / 440)) / 2
        target = replace(target, jaw=0.5 + 0.5 * sob, lift=0.4 * sob - 0.8)
    if name in ("love", "sparkle"):
        target = replace(target, lift=0.38 * (1 - cos(tau * elapsed / 560)))
    if name == "dizzy":
        target = replace(target, lean=0.72 * cos(tau * elapsed / 880))
    if name == "surprise" and 480 <= elapsed <= 680:
        target = replace(target, right=_blink(elapsed - 480), left=_blink(elapsed - 480))
    return target


class Expression:
    def __init__(self, spec, seed, automatic):
        self.expressions = spec.expressions
        self.animate_face = spec.animate_face
        self.face_durations = dict(spec.face_durations) if spec.face_durations else {}
        self.no_blink_faces = spec.no_blink_faces or _DEFAULT_NO_BLINK
        self.random = Random(seed)
        self.next_blink = self.random.randint(2500, 5500) if automatic else float("inf")
        self.blink_start = -200
        self.name = "smile"
        self.source = self.expressions[self.name]
        self.start = -200
        self.until = None
        self.side = "right"
        self.gaze = 0
        self.look_start = -200

    def express(self, now, name, duration_ms, side, current):
        if name not in self.expressions or side not in ("right", "left"):
            raise ValueError((name, side))
        if duration_ms is not None and duration_ms <= 0:
            raise ValueError(duration_ms)
        self.source = current
        self.name, self.side, self.start = name, side, now
        if name == "wink" and duration_ms is None:
            duration_ms = 280
        self.until = now + duration_ms if duration_ms is not None else None
        self.blink_start = -200
        self.look_start = now - 200

    def _duration(self, name):
        return self.face_durations.get(name, _DEFAULT_DURATIONS.get(name, 160))

    def _expression(self, now):
        elapsed = now - self.start
        target = self.expressions[self.name]
        if self.animate_face is not None:
            target = self.animate_face(self.name, target, elapsed, self.side)
        else:
            target = _legacy_animate(self.name, target, elapsed, self.side)
        face = blend(self.source, target, elapsed, self._duration(self.name))
        if self.name == "happy":
            closed = smooth((elapsed - 70) / 150)
            face = replace(face, right=self.source.right * (1 - closed), left=self.source.left * (1 - closed))
        return face

    def peek(self, now):
        if now < self.start:
            return self.source
        if self.until is not None and now >= self.until:
            source = self._expression(self.until)
            return blend(source, self.expressions["smile"], now - self.until, self._duration("smile"))
        return self._expression(now)

    def _schedule(self, now):
        while now >= self.next_blink:
            if self.name not in self.no_blink_faces:
                self.blink_start = self.next_blink
            self.next_blink += self.random.randint(2500, 5500)

    def sample(self, now, jump_ms=None):
        if self.until is not None and now >= self.until:
            self._schedule(self.until - 1)
            self.source = self._expression(self.until)
            self.start = self.until
            self.until = None
            self.name = "smile"
        self._schedule(now)
        face = self._expression(now)
        if self.name == "smile" and self.until is None:
            if jump_ms is not None and now - self.start >= 160:
                crouch = smooth(jump_ms / 90) * (1 - smooth((jump_ms - 90) / 70))
                smile = smooth((jump_ms - 200) / 100) * (1 - smooth((jump_ms - 340) / 90))
                landing = smooth((jump_ms - 470) / 50) * (1 - smooth((jump_ms - 560) / 100))
                joy = smooth((jump_ms - 60) / 120) * (1 - smooth((jump_ms - 500) / 210))
                amount = 1 - crouch * 0.45 - smile - landing
                return replace(face, right=amount, left=amount, curve=smile, jaw=joy * 0.8, blush=joy)
            attention = max(0, 1 - (now - self.look_start) / 200)
            if attention:
                face = replace(face, gaze=attention * self.gaze)
        if self.name not in self.no_blink_faces:
            openness = _blink(now - self.blink_start)
            face = replace(face, right=face.right * openness, left=face.left * openness)
        return face
