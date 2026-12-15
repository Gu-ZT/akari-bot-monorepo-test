from dataclasses import replace
from math import cos, hypot, pi, sin, sqrt, tau

from PIL import Image

from pixel_actor.face import smooth
from pixel_actor.layout import layout, pixel

from .costume import Brush
from .gestures import _hand, _spark
from .ink import PAD, Ink


def _miniature(sprite, side, angle):
    if side < 17:
        return sprite.resize((side, side), Image.Resampling.NEAREST)
    columns = (1, 21, 5, 8, 13, 19, 23, 3) if angle else (1, 23, 5, 19, 10, 14, 3, 21)
    rows = (4, 18, 2, 16, 6, 20, 14, 15)
    across = [column for column in range(25) if column not in columns[: 25 - side]]
    down = [row for row in range(25) if row not in rows[: 25 - side]]
    source = sprite.load()
    result = Image.new("RGBA", (side, side))
    result.putdata([source[column, row] for row in down for column in across])
    return result


class Stage(Brush):
    def __init__(self, grid):
        super().__init__(Ink(grid.size), grid, 0)
        self.scale = grid.ground / 100

    def point(self, column, row):
        return pixel(self.axis + (column - 50) * self.scale), pixel(row * self.scale)

    def oval(self, key, column, row, width, height):
        left, top = self.point(column - width, row - height)
        right, bottom = self.point(column + width, row + height)
        self.ink.draw.ellipse((left + PAD, top + PAD, right + PAD, bottom + PAD), fill=ord(key))

    def spark(self, column, row, radius):
        _spark(self.ink, *self.point(column, row), max(1, pixel(radius * self.scale)))

    def hand(self, point, sign, scale=1):
        size = self.grid.size * scale
        if size < 80:
            _hand(self.ink, *self.point(*point), pixel(size * 0.85), sign)
            return
        palm = (".xxx.", "xfffx", "xfWfx", "xhffx", "xhhfx", ".xxx.")
        column, row = self.point(*point)
        self.ink.stamp(column - 2, row - 3, [line[::sign] for line in palm])

    def sleeve(self, shoulder, wrist, sign, scale=1, folded=False):
        across, down = wrist[0] - shoulder[0], wrist[1] - shoulder[1]
        span = hypot(across, down)
        bend = min(5 * scale, sqrt(max(0, (9 * scale) ** 2 - (span / 2) ** 2)))
        bend *= (-sign if folded else sign) / span
        elbow = shoulder[0] + across / 2 - bend * down, shoulder[1] + down / 2 + bend * across

        def section(origin, end, ratio, width):
            horizontal, vertical = end[0] - origin[0], end[1] - origin[1]
            offset = width * scale / hypot(horizontal, vertical)
            return (
                origin[0] + horizontal * ratio - vertical * offset,
                origin[1] + vertical * ratio + horizontal * offset,
            )

        def upper(along, width):
            return section(shoulder, elbow, along, width)

        def lower(along, width):
            return section(elbow, wrist, along, width)

        for key, inset in (("#", 0), ("P", 1.1), ("h", 2.2)):
            neck, joint, cuff = 3.4 - inset, 2.8 - inset, 6.3 - inset
            self.fill(key, upper(-0.29, -neck), upper(-0.29, neck), upper(1.22, joint), upper(1.22, -joint))
            self.fill(
                key,
                lower(-0.35, -joint),
                lower(-0.35, joint),
                lower(0.7, cuff),
                lower(0.82, 0),
                lower(0.7, -cuff),
            )
        if self.grid.size * scale >= 40:
            self.line("U" if sign < 0 else "r", upper(0.53, -3.2), upper(0.61, 3.2), weight=2.5 * scale)
            self.line("r", lower(0.42, -5), lower(0.59, 0), lower(0.42, 5), weight=2 * scale)
            self.line("W", lower(0.62, -5), lower(0.74, 0), lower(0.62, 5))

    def image(self):
        return self.ink.finish()[0]

    def actor(self, paint, pose, center=50, bottom=100, scale=1):
        side = pixel(self.grid.size * scale)
        local = layout(max(25, side))
        if local.eye_width <= 3:
            pose = replace(pose, face=replace(pose.face, gaze=0))
        sprite, overflow, soles = paint(local, pose)
        if side < local.size:
            sprite = _miniature(sprite, side, pose.head)
        level = pixel(bottom * self.scale)
        left = pixel(self.axis + (center - 50) * self.scale - (side - 1) / 2)
        if left < 0 or left + side > self.grid.size:
            start, _, end, _ = sprite.getbbox()
            left = min(self.grid.size - end, max(-start, left))
        top = level - min(side - 1, local.ground)
        picture = Image.new("RGBA", (self.grid.size,) * 2)
        picture.paste(sprite, (left, top))
        contacts = tuple((left + column, row) for column, row in soles if bottom == 100 and row == local.ground)
        return picture, overflow, contacts


def _window(time, start, rise, end, fall):
    return smooth((time - start) / rise) - smooth((time - end) / fall)


def _arc(time, start, length):
    phase = (time - start) / length
    return max(0, 4 * phase * (1 - phase))


def _butterfly(stage, column, row, age, scale=1):
    width = scale * (2.8 + 2.3 * sin(tau * age / 280))
    for side in (-1, 1):
        tip = column + side * width
        stage.fill("U", (column, row), (tip, row - 4 * scale), (tip, row + scale), (column, row + 2 * scale))
        stage.line("v", (column, row), (tip, row - 3 * scale), weight=2 * scale)
        stage.line("p", (column, row + scale), (tip, row + 1.5 * scale), weight=2 * scale)
    stage.line("W", (column, row - scale), (column, row + scale))


def _blossom(stage, column, row, radius, phase):
    for key, inset in (("m", 0), ("r", 0.9), ("p", 1.6)):
        if inset and radius * stage.scale < 3:
            continue
        for index in range(5):
            angle = tau * index / 5 + phase
            across = column + radius * 0.57 * sin(angle)
            level = row - radius * 0.57 * cos(angle)
            half = max(0.6, radius * 0.44 - inset)
            stage.oval(key, across, level, half, half)
            if key == "p":
                stage.oval("h", across - radius * 0.09, level - radius * 0.13, half * 0.6, half * 0.44)
    stage.oval("O", column, row, radius * 0.44, radius * 0.44)
    stage.oval("G", column, row, radius * 0.36, radius * 0.36)
    if radius * stage.scale >= 5:
        for sign in (-1, 1):
            across = column + sign * radius * 0.17
            stage.line("#", (across, row - 1.5), (across, row))
        stage.line("m", (column - 1, row + 1), (column, row + 2), (column + 1, row + 1))


def _plant(stage, time, show):
    if show < 0.15:
        return
    growth = smooth((time - 1960) / 880)
    bloom = smooth((time - 2480) / 480)
    bounce = _arc(time, 2720, 480)
    sway = sin((time - 1520) * tau / 1440)
    center = 86 + 8 * (1 - show)
    small = 1 - smooth((stage.grid.size - 25) / 20)
    top = 100 - show * (22 + (31 + 11 * small) * growth + 4 * bounce)
    flower = center + 1.5 * sway * growth
    root = 100 - 12 * show
    stem = ((center, root), (center - 2, root - 5 * show), (center + 1, (root + top) / 2), (flower, top))
    stage.line("U", *stem, weight=4 * show)
    stage.line("v", *stem, weight=1.7)
    for sign in (-1, 1):
        level = root - show * (4 + (10 + sign * 4) * growth)
        width = sign * show * (7 + 5 * growth)
        tip = center + width, level - abs(width) * 0.85
        stage.fill(
            "U",
            (center, level),
            (center + width * 0.4, tip[1]),
            tip,
            (tip[0] - sign, level - 2),
            (center + width * 0.6, level + 1),
        )
        stage.line("v", (center, level), (tip[0] - sign * 3, tip[1] + 2), weight=2)
    if growth:
        radius = show * (3 * growth + (8.5 - 2 * small) * bloom + 1.5 * bounce)
        _blossom(stage, flower, top, radius, sway * 0.22)
    if 2900 < time < 4160:
        flight = (time - 2900) / 1260
        _butterfly(
            stage, flower - 4 - 20 * flight, top - 10 - (29 - 11 * small) * flight + 3 * sin(4 * pi * flight), time
        )
        for sign in (-1, 1):
            stage.spark(center + sign * 10, top - 18 * flight - 5, 2.6 + 1.6 * sign * sin(flight * tau * 2))

    def pot(across, down):
        return center + across * show, 100 + down * show

    stage.fill("#", pot(-11, -14), pot(11, -14), pot(8, 0), pot(-8, 0))
    stage.fill("O", pot(-9, -13), pot(9, -13), pot(7, -1), pot(-7, -1))
    stage.fill("Y", pot(-8, -10), pot(5, -10), pot(4, -3), pot(-6, -3))
    stage.line("#", pot(-11, -13), pot(11, -13), weight=6 * show)
    stage.line("r", pot(-10, -13), pot(10, -13), weight=4 * show)
    stage.line("h", pot(-9, -14), pot(7, -14))
    if show > 0.7:
        stage.flower(*pot(0, -6), 3.2)


def _watering_can(stage, time, grip, tilt, bounce):
    angle = 0.55 * tilt - 0.10
    center = 56 - 10 * (1 - grip) + 2 * tilt
    level = 76 - 2 * grip - bounce

    def point(across, down):
        return (
            center + grip * (across * cos(angle) - down * sin(angle)),
            level + grip * (across * sin(angle) + down * cos(angle)),
        )

    support = point(8, 4.5)
    stage.sleeve((59, 65 - bounce), support, 1, folded=True)
    handle = [point(-8, 5), point(-15, 2), point(-17, -1), point(-14, -5), point(-7, -5)]
    for key, width in (("#", 5), ("V", 3), ("l", 1)):
        stage.line(key, *handle, weight=width * grip)
    spout = (point(6, 4), point(12, -2), point(16, -16))
    for key, width in (("#", 7), ("V", 5), ("l", 2)):
        stage.line(key, *spout, weight=width * grip)
    for key, width in (("#", 6), ("G", 4)):
        stage.line(key, point(12, -19), point(20, -13), weight=width * grip)
    stage.fill("#", point(-10, -8), point(10, -8), point(10, 7), point(6, 10), point(-7, 10), point(-10, 7))
    stage.fill("U", point(-9, -7), point(9, -7), point(9, 6), point(6, 9), point(-6, 9), point(-9, 6))
    stage.fill("V", point(-8, -6), point(6, -6), point(6, 5), point(3, 7), point(-6, 7), point(-8, 5))
    stage.line("l", point(-6, -4), point(-6, 4), weight=2 * grip)
    stage.line("#", point(-11, -8), point(11, -8), weight=4 * grip)
    stage.line("v", point(-10, -8), point(10, -8), weight=2 * grip)
    if grip > 0.55:
        stage.flower(*point(0, 1), 4.5, "U")
    stage.hand(support, 1)
    wrist = point(-15, 2)
    stage.sleeve((35, 63 - bounce), wrist, -1, folded=True)
    stage.hand(wrist, -1)
    for index in range(6):
        progress = (time - 1200 - index * 80) % 480 / 480
        if not 1200 <= time - progress * 480 < 2100:
            continue
        side = (-1, 1)[index % 2]
        across, down = point(17 + side, -17 + side)
        across += (86 + side * 5 - across) * progress + 3 * sin(pi * progress)
        down += (85 - down) * progress**2 - 5 * sin(pi * progress)
        stage.oval("g", across, down, 1.5, 1.9)
        stage.oval("u", across, down, 1, 1.4)
        if stage.grid.size >= 45:
            stage.line("w", (across, down - 1), (across, down - 1))


def _water(grid, pose, paint):
    time = pose.gesture_ms
    move = _window(time, 0, 640, 4080, 640)
    grip = _window(time, 360, 400, 3880, 480)
    tilt = _window(time, 840, 520, 2420, 520)
    hop = _arc(time, 3000, 480) + 0.55 * _arc(time, 3520, 360)
    dip = _arc(time, 2800, 200) + 0.6 * _arc(time, 3440, 160) + 0.5 * _arc(time, 3880, 240)
    angle = int(240 <= time < 4480)
    pose = replace(
        pose,
        head=angle,
        shoulder=angle,
        skirt=angle,
        feet=angle,
        gesture="water" if grip else "",
        face=replace(pose.face, gaze=move * 0.45, down=tilt, lean=0.5 * tilt),
        hair_lift=hop,
        ribbon_lift=hop,
        crouch=tilt * 0.55 + dip,
        bob=hop,
        right_step=-0.055 * hop,
        right_lift=0.05 * hop,
        left_lift=0.024 * hop,
        hair_swing=-tilt,
    )
    props = Stage(grid)
    picture, overflow, soles = props.actor(paint, pose, center=50 - 5 * move)
    _plant(props, time, _window(time, 160, 480, 3960, 520))
    if grip:
        _watering_can(props, time, grip, tilt, 3 * (hop - dip))
    picture.alpha_composite(props.image())
    return picture, overflow, soles, (0, 0)


def _glass(grid, amount, time, lift):
    frame = Stage(grid)
    mask = Stage(grid)
    angle = 0.19 * amount

    def point(across, down):
        return (
            50 + amount * (across * cos(angle) + down * sin(angle)),
            46 + lift + amount * (down * cos(angle) - across * sin(angle)),
        )

    def rim(width, height):
        return [point(across * width, down * height) for across, down in ((-1, -1), (1, -1), (1, 1), (-1, 1))]

    if not amount:
        return frame.image(), mask.image().getchannel("A")
    for key, width, height in (
        ("#", 38, 39),
        ("O", 37, 38),
        ("Y", 36, 37),
        ("G", 33, 34),
        ("O", 32, 33),
        ("U", 31, 32),
    ):
        frame.fill(key, *rim(width, height))
    inside = rim(30, 31)
    mask.fill("W", *inside)
    frame.fill("V", *inside)
    frame.fill("v", point(-30, 10), point(30, -16), point(30, 31), point(-30, 31))
    frame.fill("l", point(-30, 22), point(30, 0), point(30, 31), point(-30, 31))
    drift = sin(time * tau / 2800) * 7
    for start, width, key in ((-8, 8, "l"), (3, 2, "L"), (21, 5, "L")):
        top = start + drift * 0.5
        base = top - 18
        frame.fill(key, point(top, -31), point(top + width, -31), point(base + width, 31), point(max(-30, base), 31))
    if amount > 0.25:
        for sign in (-1, 1):
            for other in (-1, 1):
                curl = [
                    point(sign * across, other * row)
                    for across, row in ((16, 36), (26, 38), (34, 37), (36, 31), (34, 25), (35, 15))
                ]
                frame.line("O", *curl, weight=3 * amount)
                frame.line("f", *curl, weight=1.6 * amount)
                frame.oval("O", *point(sign * 34, other * 35), 3.5 * amount, 3.5 * amount)
                frame.oval("G", *point(sign * 34, other * 35), 2.5 * amount, 2.5 * amount)
            crest = [point(sign * across, -level) for across, level in ((0, 37), (8, 41), (12, 41), (18, 37), (24, 36))]
            frame.line("O", *crest, weight=5 * amount)
            frame.line("Y", *crest, weight=3 * amount)
            frame.line("W", *crest)
            if amount > 0.65:
                vine = [
                    point(sign * across, level * sign)
                    for across, level in (
                        (37, -25),
                        (41, -18),
                        (40, -12),
                        (35, -6),
                        (33, 2),
                        (36, 10),
                        (42, 13),
                        (44, 9),
                        (42, 6),
                    )
                ]
                frame.line("U", *vine, weight=3)
                frame.line("v", *vine, weight=1.5)
                frame.flower(*point(36 * sign, 10 * sign), 4.6, "U")
                frame.flower(*point(0, sign * 37), 6, "O")
    return frame.image(), mask.image().getchannel("A")


def _mirror_glint(light, age):
    if not 0 < age < 480:
        return
    glow = _arc(age, 0, 480)
    light.spark(50, 46, 12 * glow)
    radius = 34 * smooth(age / 480)
    if radius * light.scale < 4:
        return
    for index in range(4):
        angle = index * tau / 4 + age / 420
        light.spark(50 + radius * cos(angle), 46 + radius * sin(angle), 3 * glow)


def stage_transition(grid, pose, image):
    progress = smooth(pose.gesture_ms / 360)
    light = Stage(grid)
    edge = pixel(grid.size * progress)
    start, end = (0, edge) if pose.gesture == "vanish" else (edge, grid.size)
    image.paste((0, 0, 0, 0), (start, 0, end, grid.size))
    if 0 < edge < grid.size:
        light.ink.line("Y", (edge, grid.crown), (edge, grid.ground))
        for index in range(5):
            phase = index * 1.8 + progress * tau
            light.spark(progress * 100 + 4 * sin(phase), 10 + index * 20 + 4 * cos(phase), 3 + 2 * sin(phase))
        image.alpha_composite(light.image())


def _mirror_in(grid, pose, paint):
    time = pose.gesture_ms
    light = Stage(grid)
    leap = _arc(time, 400, 720)
    lift = pixel(grid.size * 0.075 * leap)
    picture, _ = _glass(grid, _window(time, 0, 640, 1360, 560), time, lift / light.scale)
    overflow, soles = 0, ()
    if time < 1120:
        retreat = smooth((time - 400) / 760)
        direction = min(4, max(0, (time - 120) // 100))
        turn = replace(
            pose,
            head=direction,
            shoulder=direction,
            skirt=direction,
            feet=direction,
            gesture="",
            crouch=_arc(time, 200, 240),
            hair_lift=leap,
            ribbon_lift=leap,
        )
        actor, overflow, soles = light.actor(paint, turn, bottom=100 - 49 * retreat, scale=1 - 0.94 * retreat)
        picture.alpha_composite(actor)
    if 840 < time < 1480:
        glow = _arc(time, 840, 640)
        light.spark(50, 48, 14 * glow)
        for index in range(6):
            angle = index * tau / 6 + time / 420
            light.spark(50 + 21 * glow * cos(angle), 48 + 21 * glow * sin(angle), 3 * glow)
    _mirror_glint(light, 2000 - time)
    picture.alpha_composite(light.image())
    return picture, overflow, () if leap else soles, (0, -lift)


def _mirror_out(grid, pose, paint):
    time = pose.gesture_ms - 640
    light = Stage(grid)
    leap = _arc(time, 1000, 960)
    lift = pixel(grid.size * 0.075 * leap)
    picture, opening = _glass(grid, _window(time, -560, 560, 2040, 960), time, lift / light.scale)
    if time <= 80:
        _mirror_glint(light, pose.gesture_ms)
        picture.alpha_composite(light.image())
        return picture, 0, (), (0, 0)
    peek = smooth((time - 80) / 520)
    dip = _window(time, 680, 240, 920, 160)
    step = smooth((time - 1000) / 480)
    spread = _window(time, 960, 400, 1800, 920)
    reach = smooth((time - 280) / 320) if time < 1160 else 0
    scale = 0.68 + 0.32 * step
    bottom = 152 - 43 * peek + 4 * dip - 9 * step - 18 * _arc(time, 1000, 480) * (1 - step)
    center = 50 - 3 * leap * (1 - step)
    pose = replace(
        pose,
        gesture="mirror_out" if reach or spread else "",
        gesture_weight=0 if reach else spread,
        hair_lift=1.9 * leap,
        hair_swing=1.3 * leap,
        ribbon_lift=leap,
        ribbon_swing=leap,
        hem_swing=-leap,
        crouch=_arc(time, 1960, 320),
        right_step=-0.11 * leap,
        right_lift=0.046 * leap,
        left_step=0.035 * leap,
        left_lift=0.018 * leap,
    )
    actor, overflow, soles = light.actor(paint, pose, center, bottom, scale)
    if reach:
        grip = smooth((time - 1000) / 160)
        sleeves = Stage(grid)
        for sign in (-1, 1):
            anchor = center + sign * 12 * scale, bottom - (37 + 2 * spread) * scale
            column = 50 + sign * 15
            rail = 79 - (column - 50) * 0.19 + lift / light.scale + (1 - reach) * 4
            flying = (
                center + sign * scale * (18 + 8 * spread),
                bottom - scale * (25 + (21 if sign < 0 else 15) * spread),
            )
            wrist = (column + grip * (flying[0] - column), rail + grip * (flying[1] - rail))
            if time >= 1000:
                sleeves.sleeve(anchor, wrist, sign, scale)
            light.hand(wrist, sign, scale)
        actor.alpha_composite(sleeves.image())
    if time < 1280:
        if time >= 1000:
            edge = grid.waist + pixel((grid.size - grid.waist) * smooth((time - 1080) / 200))
            opening.paste(255, (0, 0, grid.size, edge))
        actor = Image.composite(actor, Image.new("RGBA", actor.size), opening)
    picture.alpha_composite(actor)
    if 1040 < time < 2760:
        flight = (time - 1040) / 1720
        for sign in (-1, 1):
            _butterfly(
                light,
                50 + sign * (23 + 18 * sin(pi * flight)),
                74 - 62 * flight + sign * 5 * sin(tau * flight),
                time + sign * 40,
            )
            for index in range(3):
                level = (flight * 1.5 + index / 3) % 1
                light.spark(50 + sign * (31 + 13 * level), 86 - 77 * level, 3.5 * sin(pi * level))
    picture.alpha_composite(light.image())
    return picture, overflow, () if leap else soles, (0, -lift)


def _wisteria(stage, column, level, sign, time, length):
    wave = sin(time * tau / 920 + sign) * 2.5
    tip = column + wave
    stage.line("U", (column, level), (tip, level + length), weight=2)
    count = 5 if stage.grid.size >= 45 else 3
    for index in reversed(range(count)):
        part = index / count
        center = column + wave * part
        row = level + length * part
        radius = 3.5 - part * 2
        for side in (-1, 1):
            across = center + side * radius * 0.65
            stage.oval("U", across, row, radius, radius + 1)
            stage.oval("V" if (index + side) % 2 else "v", across, row - 0.6, radius * 0.8, radius)
            if stage.grid.size >= 45:
                stage.line("L", (across - 0.6, row - 1.3), (across, row - 1))
    stage.oval("l", tip, level + length, 1.2, 1.8)


def _vine(stage, sign, anchor, end, reach):
    column, height = end
    top = anchor[1] + (height - anchor[1]) * (1 - reach)
    vine = [(anchor[0] + (column - anchor[0]) * part / 8, top + (height - top) * part / 8) for part in range(9)]
    for key, width in (("#", 4), ("U", 3), ("v", 1)):
        if key == "v" and stage.grid.size < 45:
            continue
        stage.line(key, *vine, weight=width)
    if reach < 0.45:
        return
    for index, (across, row) in enumerate(vine[1:-1]):
        stage.line("V", (across - 1.8, row + 1), (across + 1.8, row - 1), weight=2)
        if index in (1, 5):
            width = sign * 5 * reach
            stage.fill(
                "U",
                (across, row),
                (across + width / 2, row - 5),
                (across + width * 1.5, row - 6),
                (across + width, row - 1),
            )
            stage.line("v", (across, row), (across + width, row - 4), weight=1.5)
    stage.flower(column, height - 2, 4.6, "U")


def _swing(grid, pose, paint):
    time = pose.gesture_ms
    mount = _window(time, 0, 640, 4080, 640)
    reach = _window(time, 160, 480, 4080, 480)
    power = _window(time, 320, 640, 3720, 680)
    phase = (time - 520) * tau / 1840
    sway = sin(phase) * power
    speed = cos(phase) * power
    kick = sin(phase - 0.5) * power
    lean = 0.095 * sway * smooth((grid.size - 32) / 36)
    shift = pixel(grid.size * 0.1 * sway)
    lift = pixel(grid.size * (0.055 * mount + 0.025 * sway**2))
    pose = replace(
        pose,
        gesture="swing" if reach else "",
        face=replace(pose.face, gaze=speed, lean=-0.6 * speed),
        crouch=0.6 * reach,
        hair_swing=-speed,
        hair_lift=0.8 * abs(kick),
        ribbon_swing=-speed,
        ribbon_lift=abs(kick),
        hem_swing=kick,
        right_step=kick * 0.07 - 0.038 * reach,
        left_step=kick * 0.07 + 0.038 * reach,
        right_lift=0.018 * reach + 0.045 * max(0, kick),
        left_lift=0.018 * reach + 0.045 * max(0, -kick),
    )
    seat_layer = Stage(grid)
    actor, overflow, soles = seat_layer.actor(paint, pose)
    if not reach:
        return actor, overflow, soles, (0, -lift)
    seat = 85
    for key, width, offset in (("#", 7, 0), ("O", 5, 0), ("Y", 3, -1), ("G", 1, 1)):
        seat_layer.line(key, (18, seat + offset), (82, seat + offset), weight=width * reach)
    rider = seat_layer.image()
    rider.alpha_composite(actor)
    pivot = 44
    if lean:
        rider = rider.rotate(lean * 180 / pi, center=seat_layer.point(50, pivot), resample=Image.Resampling.NEAREST)

    def rotate(across, level):
        return (
            50 + across * cos(lean) + (level - pivot) * sin(lean),
            pivot + (level - pivot) * cos(lean) - across * sin(lean),
        )

    ropes = Stage(grid)
    sleeves = Stage(grid)
    flowers = Stage(grid)
    for sign in (-1, 1):
        anchor = 50 + sign * 32 - shift / ropes.scale
        top = lift / ropes.scale
        end = rotate(sign * 25, seat)
        _vine(ropes, sign, (anchor, top), end, reach)
        start = rotate(sign * 13, 63 + 2 * reach)
        rest = rotate(sign * 19, 75)
        _, level = rotate(sign * 25, 63)
        grip = anchor + (end[0] - anchor) * (level - top) / (end[1] - top)
        wrist = rest[0] + reach * (grip - rest[0]), rest[1] + reach * (level - rest[1])
        sleeves.sleeve(start, wrist, sign)
        sleeves.hand(wrist, sign)
        top += 2 - (1 - reach) * 28
        flowers.line(
            "U",
            (anchor + 6 * sign, top + 1),
            (anchor + 5 * sign, top + 4),
            (anchor, top + 2),
            (anchor - 7 * sign, top - 1),
            weight=4,
        )
        flowers.line(
            "v",
            (anchor + 6 * sign, top),
            (anchor + 5 * sign, top + 3),
            (anchor, top + 1),
            (anchor - 7 * sign, top - 2),
            weight=2,
        )
        _wisteria(flowers, anchor + sign * 2, top + 7, sign, time, 16 - 3 * sign)
        _wisteria(flowers, anchor - sign * 5, top + 5, sign, time + 220, 10)
        flowers.flower(anchor, top + 2, 4, "U")
        if reach > 0.9:
            for index in range(3):
                fall = (time / 1960 + index / 3 + sign * 0.18) % 1
                across = anchor + sign * (4 + 5 * sin(tau * fall + index)) - speed * 3
                level = 18 + 76 * fall
                flowers.line("U", (across - 1, level + 1), (across + 1, level - 1), weight=2)
                flowers.line("v" if index % 2 else "p", (across - 1, level), (across + 1, level - 1))
    rider.alpha_composite(ropes.image())
    rider.alpha_composite(sleeves.image())
    rider.alpha_composite(flowers.image())
    return rider, overflow, (), (shift, -lift)


STORIES = {"water": _water, "mirror_in": _mirror_in, "mirror_out": _mirror_out, "swing": _swing}
