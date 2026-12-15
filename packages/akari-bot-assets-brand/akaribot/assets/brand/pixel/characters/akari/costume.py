from pixel_actor.layout import pixel, project

from .ink import Ink


def direction(angle):
    return -1 if angle > 4 else 1


class Brush:
    def __init__(self, ink, grid, angle, shoulder=0, waist=0, hem=0):
        self.ink = ink
        self.grid = grid
        self.sign = direction(angle)
        self.view = min(angle, 8 - angle)
        self.scale = grid.size / 100
        self.axis = grid.axis2 * 0.5
        self.rows = (grid.crown + 1, grid.chin + shoulder, grid.waist + waist, grid.hem + hem, grid.ground - 1)

    def point(self, column, row):
        across = pixel(self.axis + (column - 50) * self.scale)
        return (across if self.sign > 0 else self.grid.axis2 - across, project(row, (4, 58, 68, 84, 97), self.rows))

    def fill(self, key, *points):
        self.ink.fill(key, *(self.point(*point) for point in points))

    def line(self, key, *points, weight=1):
        self.ink.line(key, *(self.point(*point) for point in points), width=max(1, pixel(weight * self.scale)))

    def flower(self, column, row, radius=4, edge="d"):
        center, level = (pixel(value) for value in self.point(column, row))
        diameter = self.scale * radius * 2
        if diameter <= 2:
            pattern = ("W",)
        elif diameter < 4:
            pattern = (".W.", "WYW", ".W.")
        elif diameter < 6:
            pattern = (".xWx.", "xWWWx", "WWYWW", ".WhW.", ".W.W.")
        elif diameter < 9:
            pattern = ("..xWx..", ".xWWxx.", "xWWWWWx", ".WWYWW.", ".xWhWx.", ".WhxhW.", ".xx.xx.")
        else:
            pattern = (
                "....x....",
                "...xWx...",
                ".xxWWxxx.",
                "xWWWWWWWx",
                "xhWW" + "YYWhx",
                ".xxWYWWx.",
                "..WWWWWh.",
                ".xWhxhWx.",
                "..xx.xx..",
            )
        margin = len(pattern) // 2
        self.ink.stamp(center - margin, level - margin, [line.replace("x", edge) for line in pattern])

    def wing(self, origin, level, width, height, pink, stripe=True):
        edge, shade, color, light, inside = ("x", "r", "p", "P", "v") if pink else ("U", "V", "v", "l", "p")

        def points(*pairs):
            return [(origin + across * width, level + rise * height) for across, rise in pairs]

        self.fill(
            edge,
            *points((0, -0.28), (0.69, -1), (0.9, -0.95), (1, -0.55), (1, 0.49), (0.84, 0.82), (0.55, 0.8), (0, 0.23)),
        )
        self.fill(
            color,
            *points(
                (0.09, -0.18), (0.71, -0.87), (0.85, -0.79), (0.93, -0.43), (0.88, 0.5), (0.72, 0.66), (0.12, 0.17)
            ),
        )
        self.fill(light, *points((0.14, -0.17), (0.7, -0.8), (0.86, -0.64), (0.95, -0.37)))
        self.fill(shade, *points((0.07, 0), (0.66, -0.23), (0.77, -0.07), (0.48, 0.14), (0.13, 0.17)))
        if stripe:
            self.line("W", *points((0.14, -0.2), (0.9, -0.53)), weight=1.6)
            self.line("W", *points((0.09, 0.03), (0.76, 0.43), (0.91, 0.41)), weight=1.5)
            if self.grid.size > 36:
                self.fill(inside, *points((0.25, 0.35), (0.83, 0.69), (0.59, 0.67)))


def back_bow(brush, pose):
    view = brush.view
    center = (50, 38, 37, 43, 50)[view]
    width = (16, 11, 12, 14, 16)[view]
    if view == 4:
        width = brush.grid.center_width(9, 16, 32) / (brush.scale * 2) - 0.5
    for side in (1, -1):
        pink = side * brush.sign < 0
        outside = center + (side * 13 if view == 4 else -7 + side * 10 if view == 3 else -7 + side * 4)
        tip = outside + pose.ribbon_swing * brush.sign * 5
        bottom = 89 - pose.ribbon_lift * 3 + side * pose.hem_swing
        edge, base, light, lining = ("x", "p", "P", "v") if pink else ("U", "v", "l", "p")
        waist = center + side * 1.5
        brush.fill(
            edge,
            (waist, 67),
            (outside - 4, 77),
            (tip - 4, bottom - 2),
            (tip, bottom - 3),
            (tip + 3, bottom),
            (outside + 4, 77),
            (waist + 2, 67),
        )
        brush.fill(
            base,
            (waist, 68),
            (outside - 3, 77),
            (tip - 3, bottom - 3),
            (tip, bottom - 4),
            (tip + 2, bottom - 1),
            (outside + 3, 77),
        )
        brush.line(light, (waist, 69), (outside, 77), (tip, bottom - 5), weight=3)
        brush.line("W", (waist, 69), (outside - 2, 77), (tip - 2, bottom - 3))
        brush.line(lining, (tip - 2, bottom - 3), (tip + 2, bottom - 1))
    if view >= 3:
        brush.wing(center, 68, width, 8, brush.sign < 0)
    brush.wing(center, 68, -width, 8, brush.sign > 0)
    brush.fill("x", (center - 3, 66), (center, 64), (center + 3, 66), (center + 3, 70), (center, 72), (center - 3, 70))
    brush.fill("P", (center - 2, 66), (center + 2, 66), (center + 2, 69), (center, 71), (center - 2, 69))
    brush.line("W", (center - 1, 66), (center - 1, 69), weight=2)
    if view >= 3 and brush.grid.size < 36:
        column, row = map(pixel, brush.point(center, 68))
        pattern = ("xr.....VU", "pWrxUxWlv", "pPrWPWvlv", "xrPxPxvVU", ".xP...vU.")
        if brush.sign < 0:
            pattern = tuple(line[::-1] for line in pattern)
        brush.ink.stamp(column - 4, row - 2, pattern)


def _dress(brush, pose):
    brush.fill("x", (38, 54), (61, 54), (58, 68), (42, 68))
    brush.fill("t", (39, 56), (60, 56), (57, 67), (43, 67))
    brush.fill("W", (40, 57), (59, 57), (56, 63), (51, 64), (46, 63))
    brush.line("p", (42, 60), (48, 64), (55, 64), (59, 61))
    brush.fill("r", (42, 66), (58, 66), (69, 73), (75, 81), (69, 84), (30, 84), (25, 81), (31, 73))
    brush.fill("t", (43, 67), (57, 67), (68, 73), (74, 81), (67, 83), (31, 83), (26, 81), (32, 73))
    spread = pose.hem_swing * 1.7
    for side in (-1, 1):

        def point(distance, level):
            return 50 + side * distance + spread * (level - 68) / 16, level

        brush.fill("P", point(6, 67), point(18, 73), point(23, 80), point(16, 82), point(9, 72))
        brush.fill("W", point(6, 68), point(16, 74), point(20, 80), point(13, 79))
        brush.fill("P", point(4, 70), point(13, 81), point(5, 82))
        brush.line("W", point(1, 71), point(3, 78), point(2, 82), weight=3)
        brush.line("r", point(0, 76), point(10, 75), point(17, 72))
        brush.line("p", point(0, 78), point(14, 77), point(20, 75))
        brush.line("v", point(0, 80), point(15, 79), point(22, 78))
        brush.line("x", point(0, 84), point(15, 84), point(25, 82))
        for distance in (2, 7, 12, 17, 22):
            level = 82 - int(distance > 15) - int(distance > 20)
            brush.line(
                "W",
                point(distance - 2, level - 1),
                point(distance, level + 1),
                point(distance + 2, level - 1),
                weight=2,
            )
        brush.flower(*point(17, 76), 2.8)
    brush.line("v", (42, 67), (58, 67), weight=3)
    if brush.view <= 2:
        brush.wing(59, 60, -10, 5, False, False)
        brush.wing(60, 60, 5, 5, False, False)
        brush.line("p", (59, 61), (56, 65), weight=3)
        brush.line("x", (59, 59), (59, 61), weight=4)
        brush.line("t", (59, 59), (59, 60), weight=2)
    if brush.view != 4:
        brush.line("U", (41, 69), (58, 65), weight=3)
        brush.line("l", (41, 69), (58, 65))
    if brush.sign > 0 and brush.view <= 3:
        center = (0, 44, 51, 59)[brush.view]
        brush.fill(
            "U",
            (center - 5, 69),
            (center + 4, 68),
            (center + 5, 73),
            (center + 2, 78),
            (center - 5, 77),
            (center - 6, 73),
        )
        brush.fill("v", (center - 4, 70), (center + 3, 69), (center + 3, 74), (center, 77), (center - 4, 75))
        brush.line("l", (center - 4, 72), (center, 74), (center + 4, 71), weight=2)
        brush.flower(center, 73, 2.8, "U")


def _arm(brush, pose, near):
    spread = (0, 13, 2, -10, -14)[brush.view]
    origin = 50 - spread if near else 50 + spread
    right = near == (brush.sign > 0)
    swing = (pose.left_step if right else pose.right_step) * 110 * brush.sign
    center = origin + swing + (origin - 50) * 0.35
    wrist = 71 - abs(swing) / 4
    brush.fill(
        "x",
        (origin - 3, 56),
        (origin + 4, 56),
        (center + 4, wrist),
        (center + 2, wrist + 4),
        (center - 3, wrist + 4),
        (center - 5, wrist),
    )
    brush.fill("P", (origin - 2, 57), (origin + 3, 57), (center + 3, wrist), (center - 4, wrist))
    brush.line("h", (origin, 57), (center - 1, wrist - 2), weight=5)
    brush.line("W", (origin - 1, 59), (center - 3, wrist - 3), weight=2)
    brush.line("U" if right else "r", (origin - 3, 61), (origin + 2, 62), weight=3)
    brush.line("l" if right else "P", (origin - 3, 61), (origin + 2, 62))
    brush.line("r", (center - 4, wrist - 1), (center, wrist + 1), (center + 4, wrist - 1), weight=2)
    brush.line("W", (center - 4, wrist), (center, wrist + 1), (center + 3, wrist))
    brush.line("f", (center - 2, wrist + 2), (center + 1, wrist + 3), weight=2)


def _shoe_flower(limb, grid, profile, sign, center, bottom, near):
    if profile == 2:
        offset = 4.5
        pattern = (".W.", "WWW", "WYW", ".WW") if grid.size >= 75 else (".W", "WW")
    else:
        offset = 3.1 if near else 1.7
        pattern = ("..W..", ".WWW.", "WWYWW", ".W.W.") if grid.size >= 75 else (".W.", "WYW", ".W.")
    if grid.size < 45:
        pattern = ("W",)
    if sign < 0:
        pattern = tuple(row[::-1] for row in pattern)
    column = pixel(center + sign * offset * grid.size / 100 - (len(pattern[0]) - 1) / 2)
    limb.stamp(column, bottom + 1 - len(pattern) - int(grid.size >= 75), pattern)


def legs(ink, grid, pose):
    sign = direction(pose.feet)
    profile = min(pose.feet, 8 - pose.feet)
    soles = []
    for right in (sign < 0, sign > 0):
        step = pose.right_step if right else pose.left_step
        lift = pose.right_lift if right else pose.left_lift
        across = (1 if right else -1) * (-5.6, -4.8, -1.6, 4.8, 5.6)[profile]
        center = grid.axis2 / 2 + (across / 100 + step) * grid.size
        sole = grid.ground - pixel(lift * grid.size)
        soles.append((pixel(center), sole))
        limb = Ink(grid.size)
        radius = max(1, 0.04 * grid.size)
        hip = grid.axis2 / 2 + across * 0.01 * grid.size
        ankle = sole - max(2, pixel(grid.size * 0.06))
        limb.fill(
            "x",
            (hip - radius, grid.hem - 5),
            (hip + radius, grid.hem - 5),
            (center + radius, ankle),
            (center - radius, ankle),
        )
        limb.line("l", (hip, grid.hem - 4), (center, ankle + 1), width=max(1, pixel(radius * 1.8)))
        limb.line("W", (hip, grid.hem - 4), (center, ankle + 1), width=max(1, pixel(radius * 1.25)))
        if right:
            cuff = min(ankle, grid.hem + pixel(grid.size * 0.03))
            limb.line("f", (hip, grid.hem - 2), (center, cuff - 1), width=max(1, pixel(radius * 1.35)))
            limb.line("p", (center - radius, cuff), (center + radius, cuff), width=1)
            if grid.size >= 45:
                limb.line("W", (center - radius, cuff - 1), (center + radius, cuff - 1))
        length = radius * (1.0, 1.55, 2.12, 1.35, 1.0)[profile]
        toe = sign if profile != 4 else 1 if right else -1
        front = center + length * toe
        heel = center - radius * toe
        bottom = sole - 1
        limb.fill(
            "r",
            (heel, ankle),
            (center + radius * toe, ankle),
            (front, bottom - 1),
            (front - toe, bottom),
            (heel, bottom),
        )
        limb.line(
            "p", (heel, ankle), (center + radius * toe, ankle), (front, bottom - 1), width=max(1, pixel(radius / 2))
        )
        if profile < 3:
            limb.line("P", (center, bottom - 1), (front - toe, bottom - 1))
            _shoe_flower(limb, grid, profile, sign, center, bottom, right == (sign > 0))
        elif grid.size >= 45:
            limb.line("P", (heel + toe, ankle + 1), (center, ankle + 1))
            limb.line("R", (heel + toe, bottom), (front - toe, bottom))
        ink.paste(limb, outline=True)
    return tuple(soles if sign < 0 else reversed(soles))


def costume(ink, grid, pose, shoulder, waist, hem):
    layer = Ink(grid.size)
    arms = Brush(layer, grid, pose.shoulder, shoulder, waist, hem)
    skirt = Brush(layer, grid, pose.skirt, shoulder, waist, hem)
    if pose.gesture != "water":
        _arm(arms, pose, False)
    if arms.view == 4:
        _arm(arms, pose, True)
    if skirt.view <= 2:
        back_bow(skirt, pose)
    _dress(skirt, pose)
    if skirt.view >= 3:
        back_bow(skirt, pose)
    if arms.view != 4 and pose.gesture != "water":
        _arm(arms, pose, True)
    ink.paste(layer, outline=True)
