from collections import deque
from dataclasses import dataclass, replace
from math import sin, tau

from .face import Expression, smooth
from .model import DIRECTIONS, CharacterSpec, Event, Pose


@dataclass(frozen=True)
class _Segment:
    action: str
    start: int
    angle: int
    position: float
    end: int | None = None
    turn: int = 0
    right: bool = True
    first: bool = False
    phase: float = 0
    distance: float = 0


def _breath(time):
    time %= 3200
    return smooth(time / 1200) - smooth((time - 1400) / 1500)


def _landmark(segment, time, spec):
    age = time - segment.start
    angle = segment.angle
    action = segment.action
    pose = Pose(time, action, angle, angle, angle, angle, position=segment.position)
    if action == "turn":
        angles = [(angle + segment.turn * int(age >= delay)) % 8 for delay in (25, 45, 65, 85)]
        return replace(
            pose,
            head=angles[0],
            shoulder=angles[1],
            skirt=angles[2],
            feet=angles[3],
            bob=0.32 * sin(age * tau / 200),
            support="right" if segment.turn > 0 else "left",
        )
    if action == "jump":
        flight = min(1, max(0, (age - 120) / 400))
        height = spec.peak * 4 * flight * (1 - flight)
        crouch = smooth(age / 120) - smooth((age - 120) / 80)
        crouch += smooth((age - 520) / 80) - smooth((age - 600) / 120)
        return replace(pose, height=height, crouch=crouch, support="air" if 120 <= age < 520 else "both")
    if action in ("walk", "brake", "settle"):
        forward = 1 if angle == 2 else -1
        half_step = forward * spec.stride / 4
        progress = age / (segment.end - segment.start)
        if action == "settle":
            remaining = 1 - smooth(progress)
            return replace(
                pose,
                right_step=remaining * segment.distance,
                left_step=-remaining * segment.distance,
                bob=-0.38 * sin(tau * progress / 2),
            )
        phase = segment.phase + (1 - segment.phase) * progress
        start = 0 if segment.first else 1
        advance = phase * (1 + start)
        distance = (1 + start) * (phase - segment.phase) * half_step
        contact = (start - advance) * half_step
        swing = (smooth(phase) * (1 + start) - start) * half_step
        if action == "brake":
            shortening = min(0.65, 0.55 * (1 + start) * (1 - segment.phase))
            contact += half_step * smooth(progress) * shortening
            distance -= half_step * smooth(progress) * shortening
            swing -= half_step * smooth(progress) * shortening
        lift = sin(phase * tau / 2) ** 2 * 0.053
        return replace(
            pose,
            position=segment.position + distance,
            bob=sin(phase * tau / 2) ** 2,
            right_step=contact if segment.right else swing,
            left_step=swing if segment.right else contact,
            right_lift=0 if segment.right else lift,
            left_lift=lift if segment.right else 0,
            support="right" if segment.right else "left",
        )
    return pose


class Animator:
    def __init__(self, character: CharacterSpec, seed=7, automatic=True, direction="front", walking=False):
        self.spec = character
        self.time_ms = 0
        self.face = Expression(character, seed, automatic)
        self.events = []
        self.history = deque()
        self.last_turn = 1
        self.jump_requested = False
        self.gesture_name = ""
        self.gesture_start = self.gesture_end = 0
        angle = DIRECTIONS.index(direction)
        self.walking = walking
        self.target = angle
        if walking and angle not in (2, 6):
            raise ValueError(direction)
        self.segment = _Segment("walk" if walking else "idle", 0, angle, 0, 320 if walking else None)
        self.rest = -3200
        self.depart = -160 if walking else -6400

    def _change(self, segment):
        if self.segment.start < self.time_ms:
            self.history.append(self.segment)
        self.segment = segment
        while self.history and len(self.history) > 1 and self.history[1].start <= self.time_ms - 120:
            self.history.popleft()

    def _intent(self):
        current = self.segment
        angle = current.angle
        target = 0 if self.jump_requested else self.target
        now = self.time_ms
        if current.action == "walk":
            if self.walking and angle == target:
                return
            phase = (now - current.start) / 320
            position = _landmark(current, now, self.spec).position
            self._change(
                replace(
                    current, action="brake", start=now, end=min(current.end, now + 160), position=position, phase=phase
                )
            )
            return
        if current.action == "turn":
            if target == angle and now - current.start < 25:
                self._change(_Segment("idle", now, angle, current.position))
                self.rest = now
            else:
                return
        if self.segment.action != "idle":
            return
        if angle == target and not self.jump_requested and not self.walking:
            return
        if self.rest >= self.depart and current.action == "idle":
            self.depart = now
        if angle != target:
            difference = (target - angle) % 8
            if difference == 4:
                turn = {2: -1, 6: 1}.get(angle, self.last_turn)
            else:
                turn = 1 if difference < 4 else -1
            self.last_turn = turn
            self._change(_Segment("turn", now, angle, current.position, now + 100, turn))
        elif self.jump_requested:
            self.jump_requested = False
            self._change(_Segment("jump", now, angle, current.position, now + 720))
        elif self.walking:
            self._change(_Segment("walk", now, angle, current.position, now + 320, right=angle == 2, first=True))

    def move(self, direction):
        if direction not in ("left", "right"):
            raise ValueError(direction)
        self._look(direction, True)

    def turn(self, direction):
        self._look(direction, False)

    def _look(self, direction, walking):
        target = DIRECTIONS.index(direction)
        if target == self.target and walking == self.walking:
            return
        self.target, self.walking = target, walking
        self.face.gaze = 1 if 0 < target < 4 else -1 if target > 4 else 0
        self.face.look_start = self.time_ms
        self._intent()

    def stop(self, direction="front"):
        self.turn(direction)

    def jump(self):
        self.jump_requested = True
        self._intent()

    def express(self, name, duration_ms=None, side="right"):
        self.face.express(self.time_ms, name, duration_ms, side, self._pose().face)

    def blink(self):
        self.face.blink_start = self.time_ms

    def gesture(self, name, duration_ms):
        self.gesture_name = name
        self.gesture_start = self.time_ms
        self.gesture_end = self.time_ms + duration_ms

    def _finish(self):
        now = self.time_ms
        segment = self.segment
        final = _landmark(segment, now, self.spec)
        angle = final.feet
        if segment.action in ("walk", "brake"):
            self.events.append(Event(now, "contact", "left" if segment.right else "right"))
            if segment.action == "brake":
                self._change(_Segment("settle", now, angle, final.position, now + 120, distance=final.right_step))
            else:
                self._change(_Segment("walk", now, angle, final.position, now + 320, right=not segment.right))
            return
        if segment.action == "jump":
            self.events.append(Event(now, "recovered"))
        self._change(_Segment("idle", now, angle, final.position))
        self._intent()
        if self.segment.action == "idle":
            self.rest = now

    def _past(self, time):
        for segment in (self.segment, *reversed(self.history)):
            if time >= segment.start:
                return _landmark(segment, time, self.spec)
        first = self.history[0] if self.history else self.segment
        if first.action == "walk" and not first.first:
            distance = self.spec.stride * (1 if first.angle == 2 else -1) / 2
            return _landmark(
                replace(first, start=-320, end=0, position=-distance, right=not first.right), time, self.spec
            )
        return Pose.standing(DIRECTIONS[first.angle])

    def _pose(self):
        now = self.time_ms
        pose = self._past(now)
        jump_ms = now - self.segment.start if pose.action == "jump" else None
        face = self.face.sample(now, jump_ms)
        if self.gesture_start <= now < self.gesture_end and pose.action == "idle" and not pose.head:
            elapsed = now - self.gesture_start
            weight = smooth(elapsed / 360) * smooth((self.gesture_end - now) / 360)
            pose = replace(pose, gesture=self.gesture_name, gesture_ms=elapsed, gesture_weight=weight)
        if pose.action == "idle":
            strength = smooth((now - self.rest) / 240)
        else:
            strength = 1 - smooth((now - self.depart) / 160)
        breath = _breath(now) * strength
        hair, hem, ribbon = (self._past(now - delay) for delay in (80, 40, 120))
        face_80 = self.face.peek(now - 80)
        head_swing = max(-0.45, min(0.45, (face_80.lean - face.lean) * 0.55))
        head_lift = max(-0.8, min(0.8, (face.lift - face_80.lift) * 0.85))

        def swing(sample):
            stride = (sample.right_step - sample.left_step) * 5
            drift = (sample.position - pose.position) * 8
            return stride + drift + sin((sample.head - pose.head) * tau / 8) * 0.55

        def rise(sample):
            return (sample.height - pose.height) * 10 + (pose.crouch - sample.crouch) * 0.7 + sample.bob * 0.6

        return replace(
            pose,
            face=face,
            breath=breath + max(0, face.lift) * 0.48,
            inhale=_breath(now - 100) * strength,
            hair_swing=swing(hair) + head_swing,
            hair_lift=rise(hair) + _breath(now - 180) * strength * 0.3 + head_lift,
            hem_swing=swing(hem) + rise(hem),
            ribbon_swing=swing(ribbon),
            ribbon_lift=rise(ribbon),
        )

    def advance_to(self, time_ms: int) -> tuple[Pose, tuple[Event, ...]]:
        if type(time_ms) is not int or time_ms < self.time_ms:
            raise ValueError(time_ms)
        while True:
            segment = self.segment
            destination = min(time_ms, segment.end) if segment.end is not None else time_ms
            if segment.action == "jump":
                for offset, kind in ((120, "takeoff"), (320, "apex"), (520, "land")):
                    moment = segment.start + offset
                    if self.time_ms < moment <= destination:
                        self.events.append(Event(moment, kind))
            self.time_ms = destination
            if segment.end != destination:
                break
            self._finish()
        events = tuple(self.events)
        self.events.clear()
        return self._pose(), events
