from pixel_actor.layout import pixel, project

from .costume import Brush
from .features import eye, mouth, profile_mouth
from .ink import PAD, Ink


def _motif(brush, column, row, pattern, flip=False):
    center, level = (pixel(value) for value in brush.point(column, row))
    if (brush.sign < 0) != flip:
        pattern = tuple(line[::-1] for line in pattern)
    brush.ink.stamp(center - len(pattern[0]) // 2, level - len(pattern) // 2, pattern)


def _pony(brush, pose, root, side, pink, far=False):
    wind = round(pose.hair_swing * 4, 8) * brush.sign
    if brush.view == 3 and not far:
        wind += 5
    length = 25 if far else 29
    width = 1.12 if brush.view == 2 else 0.91
    if brush.grid.size < 40:
        width = 1 if brush.view == 2 else 0.8
    if far:
        width = 0.8

    def point(across, rise):
        progress = rise / 31
        return (root + side * across * width + progress * wind, 48 + progress * (length - pose.hair_lift * 4))

    def shape(key, *coords):
        brush.fill(key, *(point(*coord) for coord in coords))

    def strand(key, *coords):
        brush.line(key, *(point(*coord) for coord in coords))

    shape(
        "x",
        (-5, 2),
        (2, -2),
        (9, 4),
        (15, 12),
        (17, 18),
        (17, 24),
        (14, 30),
        (10, 33),
        (5, 33),
        (1, 30),
        (0, 26),
        (1, 23),
        (3, 27),
        (6, 27),
        (6, 22),
        (4, 18),
        (1, 15),
        (1, 21),
        (-3, 17),
        (-5, 11),
    )
    shape(
        "d" if far else "c",
        (-4, 2),
        (2, -1),
        (9, 6),
        (14, 13),
        (16, 18),
        (16, 24),
        (13, 29),
        (10, 32),
        (5, 32),
        (2, 29),
        (1, 27),
        (3, 29),
        (6, 28),
        (8, 25),
        (6, 19),
        (0, 13),
        (0, 19),
        (-3, 14),
    )
    shape(
        "c" if far else "b", (0, 4), (7, 5), (13, 12), (16, 19), (15, 25), (11, 30), (6, 31), (10, 26), (9, 19), (5, 13)
    )
    shape("b" if far else "a", (5, 5), (11, 10), (15, 18), (15, 22), (13, 26), (12, 18))
    if brush.grid.size >= 40:
        strand("a" if far else "h", (8, 9), (12, 14), (14, 20))
        strand("d", (0, 10), (6, 16), (8, 22), (7, 26))
        strand("b" if far else "h", (13, 24), (11, 28), (8, 29))
    if far and brush.view == 2:
        return
    if brush.grid.size < 40:
        if brush.grid.size < 30:
            pattern = ("xp...px", "pPWxWPp", "xrpWprx", "..p.r..")
        else:
            pattern = (".x.....x.", "xPp...pPx", "pWWpWpWWp", "xrpWYWprx", "...pWr...")
        if far or brush.view == 4:
            pattern = tuple(line[: len(line) // 2 + 1].ljust(len(line), ".") for line in pattern)
        if not pink:
            purple = str.maketrans("xprP", "UvVl")
            pattern = tuple(line.translate(purple) for line in pattern)
        _motif(brush, root, 49, pattern, side > 0)
        return
    brush.fill(
        "x" if pink else "U",
        (root, 46),
        (root + side * 7, 61),
        (root + side * 3, 59),
        (root - side, 62),
        (root - side * 3, 48),
    )
    brush.line("p" if pink else "v", (root, 49), (root + side * 3, 58), weight=4)
    brush.line("W", (root, 50), (root + side * 2, 57))
    brush.wing(root, 49, side * (10 if far else 13), 8, pink)
    if not far and brush.view in (2, 3):
        brush.wing(root, 49, -side * (9 if brush.view == 2 else 11), 7, pink)
    if brush.view < 3 or (brush.view == 3 and not far):
        brush.flower(root, 49, 5.5, "x" if pink else "U")


def _pony_shift(layer, shift):
    left, _, right, _ = layer.image.getbbox()
    return max(PAD + 1 - left, min(shift, PAD + layer.size - 1 - right))


def hair_roots(ink, grid, pose, offset):
    layer = Ink(grid.size)
    brush = Brush(layer, grid, pose.head)
    far = {1: 75 if grid.size < 40 else 73, 2: 22, 3: 23, 4: 23}[brush.view]
    _pony(brush, pose, far, 1 if brush.view == 1 else -1, brush.sign < 0, brush.view != 4)
    if brush.view == 2:
        offset = _pony_shift(layer, offset[0]), offset[1]
    if brush.view == 4:
        _pony(brush, pose, 77, 1, True)
    ink.paste(layer, offset, outline=True)


def _crown(brush):
    for side in (-1, 1):

        def points(*coords):
            if side == 1 and brush.view <= 2:
                edge = (31, 30, 26, 18, 9) if brush.view == 1 else (29, 23, 20, 14, 9)
                coords = [(min(across, project(level, (21, 36, 45, 53, 57), edge)), level) for across, level in coords]
            if brush.view == 1:
                coords = [(across, level + max(0, 12 - level) * 0.25) for across, level in coords]
            return [(50 + side * across, level) for across, level in coords]

        brush.fill(
            "x",
            *points(
                (0, 4), (7, 4), (16, 7), (23, 12), (28, 20), (31, 29), (31, 36), (28, 45), (23, 53), (15, 57), (0, 56)
            ),
        )
        brush.fill(
            "b",
            *points(
                (0, 4), (6, 4), (16, 7), (23, 13), (28, 21), (30, 29), (30, 36), (27, 45), (22, 52), (14, 56), (0, 55)
            ),
        )
        brush.fill("a", *points((0, 5), (7, 5), (16, 8), (22, 13), (27, 21), (29, 32), (26, 44), (19, 49), (0, 52)))
        brush.line("h", *points((0, 6), (6, 6), (14, 8), (22, 14)))
        brush.line("c", *points((22, 15), (26, 23), (27, 31), (25, 40)))
    if brush.view == 2:
        brush.fill("b", (21, 35), (25, 40), (34, 42), (40, 41), (43, 51), (26, 49))
        brush.line("c", (23, 38), (28, 42), (35, 44), (40, 42))
        brush.line("b", (39, 13), (34, 21), (33, 30), (35, 37), (38, 41))
        brush.line("h", (25, 28), (30, 24), (38, 21), weight=3)
        brush.line("W", (27, 26), (29, 25), weight=2)
        brush.line("W", (32, 24), (33, 23), weight=2)


def _back(brush):
    part = 50 if brush.view == 4 else 39
    for side in (-1, 1):
        reach = 50 + 28 * side

        def point(fraction, level):
            return part + (reach - part) * fraction, level

        brush.fill(
            "d",
            point(0, 40),
            point(0.95, 33),
            point(0.94, 47),
            point(0.63, 54),
            point(0.42, 58),
            point(0.15, 56),
            point(0, 58),
        )
        brush.fill(
            "c",
            point(0, 39),
            point(0.94, 32),
            point(0.9, 46),
            point(0.56, 55),
            point(0.46, 56),
            point(0.49, 51),
            point(0.22, 55),
            point(0, 56),
        )
        brush.fill(
            "b",
            point(0, 17),
            point(0.6, 15),
            point(0.91, 35),
            point(0.79, 46),
            point(0.5, 50),
            point(0.66, 44),
            point(0.21, 52),
            point(0, 51),
        )
        brush.fill(
            "a",
            point(0, 12),
            point(0.47, 11),
            point(0.83, 23),
            point(0.83, 35),
            point(0.67, 41),
            point(0.28, 45),
            point(0, 43),
        )
        brush.line("c", point(0, 39), point(0.17, 45), point(0.49, 47), point(0.7, 46))
        brush.line("b", point(0, 24), point(0.14, 34), point(0.38, 40), point(0.68, 43))
        brush.line("h", point(0.05, 25), point(0.2, 34), point(0.47, 39))
        brush.line("h", point(0.45, 14), point(0.6, 22), point(0.63, 33), point(0.77, 39))
        brush.line("h", point(0.05, 20), point(0.49, 22), point(0.85, 26), weight=4)
        for across in (0.12, 0.33, 0.72):
            brush.line("W", point(across, 19 + across * 5), point(across + 0.1, 20 + across * 5), weight=2)


def _band(brush):
    if brush.view >= 3:
        points = [(22, 30), (25, 20), (30, 13), (36, 9), (43, 6), (56, 6), (63, 9), (69, 13), (74, 20), (77, 30)]
        if brush.view == 3:
            points[2:8] = [(30, 13), (35, 9), (42, 6), (54, 6), (63, 9), (70, 14)]
        if brush.grid.size < 40:
            brush.line("v", *points)
            return
        brush.line("V", *points, weight=4)
        brush.line("l", *points, weight=2)
        if brush.grid.size >= 65:
            brush.line("W", *points[2:4])
            brush.line("W", *points[6:8])
        return
    if brush.view == 2:
        center = 62
        points = ((65, 8), (60, 7), (55, 7), (50, 9), (45, 14), (42, 23), (41, 28))
    else:
        center = 59
        points = ((68, 9), (61, 7), (54, 7), (46, 7), (38, 11), (32, 19), (30, 30))
    if brush.grid.size < 40:
        brush.line("v", *points, weight=5)
        brush.line("U", (center, 4), (center, 7))
        return
    for key, weight in (("V", 5), ("l", 3), ("W", 1)):
        brush.line(key, *points, weight=weight)
    brush.fill("U", (center, 4), (center + 3, 7), (center, 10), (center - 3, 7))
    brush.fill("v", (center, 5), (center + 2, 7), (center, 9), (center - 2, 7))
    brush.line("W", (center - 1, 7), (center, 6))


def _head_bow(brush, center, level, radius, slope):
    if brush.grid.size < 40 and brush.view != 3:
        if brush.view == 4:
            pattern = ("xp..", "pWx.", ".rpx", "..Wp", "..rx")
            _motif(brush, center, level, pattern)
            return
        if brush.view != 2:
            center += 3 if center > 50 else -3
        if radius < 10 and brush.grid.size < 30:
            pattern = ("...xp", "..pWp", ".xRrx", "pWp..", "xp...")
        elif brush.grid.size < 31 or radius < 10:
            pattern = ("....xx.", "...xPWp", "...pWpr", ".pxRrxx", "pWpx...", "xpWr...", ".xx....")
        else:
            pattern = (".....xpx.", "....xPWpx", "....pWppW", ".ppxPrRRx", "xWWpRx...", "ppWrx....", ".xrx.....")
        _motif(brush, center, level, pattern, slope > 0)
        return
    for side in (-1, 1):

        def points(*coords):
            return [
                (center + side * radius * (across - slope * rise) / 14, level + side * (rise + slope * across))
                for across, rise in coords
            ]

        brush.fill("x", *points((0, -2), (10, -8), (13, -7), (15, -2), (15, 5), (12, 8), (6, 7), (0, 2)))
        brush.fill("r", *points((1, -1), (10, -7), (13, -5), (14, 5), (12, 7), (6, 6), (1, 2)))
        brush.fill("p", *points((1, -1), (10, -7), (12, -6), (14, 0), (13, 4), (9, 5), (2, 1)))
        brush.fill("P", *points((2, -1), (10, -6), (12, -5), (12, -3)))
        brush.line("W", *points((2, -1), (10, -4), (12, -4)), weight=2)
        brush.line("W", *points((2, 1), (10, 3), (13, 2)), weight=2)
        brush.line("R", *points((5, 4), (9, 5), (13, 5)))
    brush.fill(
        "x",
        (center - 4, level),
        (center - 1, level - 4),
        (center + 2, level - 3),
        (center + 4, level),
        (center + 1, level + 4),
        (center - 2, level + 3),
    )
    brush.fill("p", (center - 3, level), (center - 1, level - 3), (center + 2, level - 1), (center, level + 2))
    brush.line("W", (center - 2, level), (center - 1, level - 2))


def _ornament(brush):
    if brush.view == 4:
        _head_bow(brush, 75, 21, 6, 0.24)
        return
    if brush.view == 3:
        if brush.sign > 0:
            _head_bow(brush, 76, 20, 8, 0.65)
        else:
            brush.line("r", (73, 26), (79, 29), weight=2)
            brush.flower(78, 29, 4)
            brush.flower(76, 34, 2.5)
        return
    center = 34 if brush.view == 1 else 46
    if brush.sign > 0:
        _head_bow(brush, center, 17, 14, -0.46 if brush.view == 1 else -0.27)
        if brush.view == 1:
            brush.flower(76, 31, 3.5)
    else:
        brush.line("r", (center - 5, 26), (center + 5, 31), weight=3)
        brush.line("r", (center - 6, 30), (center + 3, 35), weight=2)
        brush.flower(center, 29, 5)
        brush.flower(center - 5, 35, 2.7)
        if brush.view == 1:
            _head_bow(brush, 73, 18, 9, 0.46)


def _cheek(brush):
    profile = brush.view == 2
    grid = brush.grid
    left = 47 if profile else 35
    compact = profile and grid.at(1, 0, 0)
    for inset, key in enumerate("xaf"):
        socket = brush.point(74, 41)[0] + brush.sign * (compact - pixel(inset * brush.scale))
        brow = socket + brush.sign * int(grid.size >= 40)
        hollow = (
            (socket, grid.eye_top + pixel(brush.scale)),
            (socket, grid.eye_bottom - pixel(5 * brush.scale)),
        )
        if profile:
            tip = socket + brush.sign * max(1, pixel(2 * brush.scale))
            if compact:
                jawline = (
                    (socket, grid.eye_bottom + 2),
                    (socket - brush.sign, grid.chin),
                    brush.point(62, 58),
                )
            else:
                jaw = grid.at(4, 2, 0)
                jawline = (
                    (tip - brush.sign, grid.eye_bottom + 2),
                    (socket, grid.at(12, 27, 53)),
                    brush.point(71 - jaw - inset, 55),
                    brush.point(67 - jaw, 57 - inset),
                    brush.point(62, 58 - inset),
                )
            contour = (
                (brow, grid.eye_top - pixel(7 * brush.scale)),
                (brow, grid.eye_top - pixel(2 * brush.scale)),
                *hollow,
                (tip - brush.sign, grid.eye_bottom - max(1, pixel(2 * brush.scale))),
                (tip, grid.eye_bottom),
                (tip, grid.eye_bottom + 1),
                *jawline,
            )
        else:
            contour = (
                brush.point(77 - inset, 32),
                (brow, grid.eye_top - pixel(3 * brush.scale)),
                *hollow,
                (brow, grid.eye_bottom - pixel((1 + inset) * brush.scale)),
                brush.point(74 - inset, 50 - inset),
                brush.point(70 - inset, 54 - inset),
                brush.point(66, 56 - inset),
                brush.point(62, 58 - inset),
            )
        brush.ink.fill(
            key,
            brush.point(left, 31),
            brush.point(68, 25),
            *contour,
            brush.point(57, 58 - inset),
            brush.point(48, 56 - inset),
            brush.point(left, 49),
        )
    if not profile and grid.size >= 45:
        column = brush.point(63, 48)[0]
        row = grid.eye_bottom - grid.at(0, 1, 1)
        brush.ink.span("b", column, column, row)
        if grid.size >= 65:
            brush.ink.line("b", (column, row - 1), (column + brush.sign, row))


def _features(brush, pose):
    grid = brush.grid
    profile = brush.view == 2
    near = int(brush.sign < 0)
    symbol_width = None if profile else pixel(grid.size / 10)
    for side, anchor, ratio in [(near, 64, 0.94)] if profile else [(near, 50, 1), (1 - near, 68, 0.68)]:
        width = max(1, pixel(grid.eye_width * ratio))
        start = pixel((grid.size - width) * 0.5 + (anchor - 50) * brush.scale)
        if near:
            start = grid.size - start - width
        height = grid.eye_bottom - grid.eye_top + 1
        top = grid.eye_top - (pixel(2 * brush.scale) if side != near and grid.size >= 30 else 0)
        eye(brush.ink, pose.face, side, start, top, width, height, symbol_width)
    lip = grid.at(12, 26, 52)
    if profile:
        profile_mouth(brush.ink, grid, pose.face, brush.sign, lip)
    else:
        center = brush.axis + brush.sign * pixel(11 * brush.scale)
        mouth(brush.ink, grid, pose.face, center, lip - int(grid.center_width(1, 4, 6) > 2))


def _profile_fringe(brush):
    fill, line = brush.fill, brush.line
    if brush.grid.size < 40:
        fill("d", (47, 18), (58, 11), (67, 9), (76, 12), (82, 19), (82, 29), (75, 37), (65, 24), (55, 36))
        fill("b", (48, 18), (58, 12), (67, 10), (76, 13), (81, 20), (81, 28), (75, 34), (65, 21), (55, 33))
        fill("a", (50, 18), (59, 13), (67, 11), (74, 14), (79, 20), (78, 28), (74, 31), (65, 19), (56, 30))
        line("c", (65, 16), (65, 24), (61, 31), (56, 35))
        line("d", (65, 24), (70, 32), (75, 36))
        line("h", (53, 16), (61, 13), (69, 12))
        line("W", (56, 22), (63, 20), (72, 20), (77, 23))
        return
    fill(
        "d",
        (47, 19),
        (51, 12),
        (57, 10),
        (62, 9),
        (68, 8),
        (73, 10),
        (78, 13),
        (81, 18),
        (82, 23),
        (82, 28),
        (80, 32),
        (75, 37),
        (70, 35),
        (67, 32),
        (65, 29),
        (63, 33),
        (59, 36),
        (55, 37),
        (47, 29),
    )
    fill(
        "b",
        (48, 19),
        (52, 12),
        (58, 11),
        (62, 10),
        (67, 9),
        (73, 11),
        (77, 13),
        (80, 18),
        (81, 23),
        (81, 28),
        (79, 32),
        (75, 36),
        (70, 33),
        (66, 26),
        (64, 27),
        (61, 33),
        (55, 36),
        (48, 28),
    )
    fill(
        "a",
        (49, 19),
        (53, 13),
        (59, 12),
        (66, 10),
        (72, 11),
        (76, 14),
        (79, 20),
        (79, 28),
        (77, 32),
        (74, 34),
        (70, 31),
        (67, 24),
        (64, 22),
        (62, 29),
        (59, 33),
        (55, 34),
        (49, 28),
    )
    line("c", (63, 13), (65, 18), (65, 26), (63, 31), (60, 34), (56, 36))
    line("c", (65, 25), (67, 30), (71, 34), (75, 36))
    line("h", (52, 16), (57, 13), (63, 11), (68, 11), (73, 13), (77, 17))
    if brush.grid.size < 60:
        line("h", (56, 22), (63, 20), (72, 20), (78, 24), weight=3)
        line("W", (58, 21), (63, 20))
        line("W", (68, 20), (73, 21))
        return
    line("b", (60, 23), (60, 28), (58, 32))
    line("h", (62, 26), (61, 30))
    line("h", (67, 16), (67, 24), (69, 29))
    line("b", (72, 13), (76, 19), (77, 25), (76, 30), (74, 33))
    line("h", (55, 22), (61, 20), (69, 20), (76, 22), (79, 25), weight=3)
    for column, row in ((58, 21), (62, 20), (68, 20), (72, 21), (76, 23)):
        line("W", (column, row - 1), (column + 1, row + 1), weight=2)


def _fringe(brush):
    fill, line = brush.fill, brush.line
    fill("c", (29, 30), (32, 20), (37, 13), (44, 8), (49, 6), (53, 6), (57, 8), (60, 10), (52, 25))
    fill("b", (30, 30), (33, 20), (38, 13), (44, 9), (49, 7), (53, 7), (58, 10), (59, 11), (51, 24))
    fill("a", (32, 28), (34, 20), (39, 14), (45, 10), (50, 8), (54, 8), (58, 10), (51, 23))
    fill("d", (60, 10), (65, 8), (69, 8), (75, 10), (79, 14), (82, 24), (82, 32), (70, 26), (63, 18))
    fill("b", (60, 11), (65, 9), (69, 9), (74, 11), (78, 14), (81, 23), (81, 31), (68, 25))
    fill("a", (60, 12), (66, 10), (69, 10), (74, 12), (77, 15), (80, 24), (79, 29), (67, 23))
    line("h", (35, 21), (39, 15), (45, 11), (50, 9), (54, 9))
    line("h", (64, 12), (68, 11), (72, 12), (76, 15), (78, 20))
    fill("c", (49, 16), (53, 11), (58, 9), (63, 9), (68, 14), (60, 13))
    fill("d", (53, 13), (58, 9), (62, 10), (66, 13), (60, 12))

    if brush.grid.size < 40:
        fill(
            "d",
            (39, 25),
            (50, 13),
            (65, 12),
            (76, 20),
            (81, 33),
            (70, 30),
            (62, 40),
            (57, 38),
            (49, 31),
            (42, 35),
        )
        fill("b", (39, 23), (51, 13), (64, 12), (76, 20), (78, 32), (70, 27), (63, 37), (57, 34), (49, 28), (41, 33))
        fill("a", (42, 23), (51, 13), (64, 12), (74, 19), (77, 28), (70, 24), (62, 34), (55, 30), (50, 24), (42, 29))
        line("c", (68, 16), (71, 23), (70, 29))
        line("W", (55, 20), (64, 20))
        return

    fill("c", (39, 18), (55, 10), (54, 26), (50, 33), (44, 37), (39, 31))
    fill("b", (39, 18), (55, 10), (53, 26), (49, 32), (44, 35), (39, 30))
    fill("a", (39, 18), (55, 10), (51, 26), (48, 31), (44, 32), (39, 30))
    fill("d", (62, 11), (71, 14), (77, 20), (80, 28), (82, 32), (79, 32), (78, 35), (74, 38), (68, 34))
    fill("b", (62, 12), (71, 15), (77, 22), (79, 28), (81, 31), (78, 30), (77, 34), (74, 36), (68, 32))
    fill("a", (62, 13), (70, 15), (75, 21), (77, 28), (75, 33), (71, 35), (67, 31))
    line("h", (71, 18), (75, 24), (75, 29))
    line("c", (77, 27), (75, 32), (71, 35), (68, 35))
    fill(
        "d",
        (53, 14),
        (59, 12),
        (63, 12),
        (68, 15),
        (71, 21),
        (71, 28),
        (69, 34),
        (65, 39),
        (62, 41),
        (57, 40),
        (52, 36),
        (49, 30),
        (49, 22),
    )
    fill(
        "c",
        (54, 14),
        (59, 12),
        (63, 13),
        (68, 16),
        (70, 22),
        (70, 29),
        (67, 35),
        (63, 39),
        (59, 39),
        (54, 36),
        (50, 29),
        (50, 21),
    )
    fill("b", (55, 14), (62, 13), (67, 16), (70, 23), (69, 30), (65, 37), (61, 39), (56, 36), (51, 29), (51, 20))
    fill("a", (55, 15), (62, 14), (67, 17), (69, 22), (68, 30), (65, 35), (61, 37), (56, 34), (52, 27), (52, 19))
    line("h", (56, 15), (52, 19), (52, 27), (55, 33))
    line("c", (66, 28), (65, 34), (66, 36))
    line("b", (55, 28), (56, 32), (59, 35))
    line("h", (62, 29), (62, 34))
    line("h", (52, 21), (58, 20), (66, 21), (69, 23), weight=4)
    for column, row in ((54, 21), (57, 20), (61, 20), (65, 21), (73, 24)):
        line("W", (column, row - 1), (column + 1, row + 1), weight=2)


def _temple(brush):
    grid = brush.grid
    levels = (grid.eye_top, grid.at(11, 26, 52), grid.chin)

    def points(coords):
        for column, row in coords:
            if brush.view == 2:
                column = 56 + (column - 44) * 0.85
            across, level = brush.point(column, row)
            if row >= 40:
                level = project(row, (40, 52, 58), levels)
            yield across, level

    def fill(key, *coords):
        brush.ink.fill(key, *points(coords))

    def line(key, *coords, weight=1):
        brush.ink.line(key, *points(coords), width=max(1, pixel(weight * brush.scale)))

    if grid.size < 40:
        fill("x", (23, 33), (39, 36), (42, 48), (50, 55), (37, 58), (28, 53), (23, 45))
        fill("b", (24, 33), (38, 36), (40, 49), (46, 54), (36, 54), (28, 49))
        fill(
            "d",
            (27, 18),
            (22, 33),
            (16, 41),
            (24, 39),
            (30, 46),
            (38, 50),
            (48, 52),
            (42, 43),
            (42, 26),
            (51, 11),
        )
        fill("b", (28, 18), (23, 33), (19, 40), (26, 37), (32, 45), (43, 49), (40, 40), (41, 24), (50, 11))
        fill("a", (32, 17), (26, 32), (29, 38), (38, 45), (37, 34), (40, 24), (48, 12))
        line("d", (50, 12), (42, 26), (42, 39))
        line("c", (28, 42), (35, 48), (48, 52))
        line("h", (29, 28), (39, 23))
        return

    fill(
        "x",
        (23, 33),
        (41, 35),
        (43, 48),
        (47, 53),
        (52, 55),
        (47, 57),
        (39, 57),
        (41, 60),
        (35, 58),
        (30, 55),
        (26, 51),
        (23, 45),
    )
    fill(
        "c",
        (24, 34),
        (40, 35),
        (42, 48),
        (46, 53),
        (50, 55),
        (46, 56),
        (37, 55),
        (39, 59),
        (32, 56),
        (27, 51),
        (24, 45),
    )
    fill("b", (25, 34), (39, 38), (42, 51), (48, 55), (40, 54), (34, 51), (36, 56), (30, 52), (26, 46))
    fill("a", (27, 39), (38, 43), (41, 51), (45, 54), (37, 51), (32, 47), (33, 52), (29, 48))
    if grid.size >= 60:
        line("d", (29, 43), (32, 49), (36, 53), (41, 56))
        line("h", (26, 41), (28, 47), (32, 52), weight=2)

    fill("d", (26, 20), (23, 26), (21, 36), (17, 43), (22, 42), (28, 37), (32, 24))
    fill("b", (26, 21), (23, 28), (22, 36), (19, 42), (23, 40), (28, 34), (31, 24))
    fill("a", (27, 22), (24, 29), (23, 36), (21, 40), (26, 35), (31, 23))
    fill(
        "x",
        (26, 26),
        (25, 34),
        (26, 40),
        (29, 45),
        (34, 49),
        (42, 52),
        (48, 52),
        (44, 47),
        (43, 40),
        (43, 27),
        (46, 18),
        (51, 10),
    )
    fill(
        "c",
        (27, 23),
        (26, 34),
        (27, 40),
        (30, 45),
        (35, 49),
        (42, 51),
        (46, 51),
        (43, 45),
        (42, 37),
        (43, 25),
        (46, 18),
        (51, 10),
    )
    fill(
        "b",
        (32, 17),
        (27, 25),
        (26, 33),
        (28, 40),
        (32, 45),
        (37, 48),
        (45, 50),
        (42, 44),
        (41, 36),
        (43, 24),
        (46, 17),
        (51, 10),
        (42, 11),
    )
    fill(
        "a",
        (34, 17),
        (29, 25),
        (28, 33),
        (30, 40),
        (34, 44),
        (41, 48),
        (39, 42),
        (39, 33),
        (41, 24),
        (45, 17),
        (50, 11),
        (43, 12),
    )
    line("d", (51, 10), (46, 18), (43, 26), (43, 40), (44, 47), (48, 52))
    if grid.size < 60:
        line("d", (26, 38), (30, 45), (36, 49), (44, 52), (48, 52))
        line("h", (37, 29), (36, 36), (38, 41))
        line("W", (30, 28), (34, 25), (41, 23))
        return
    line("c", (43, 23), (39, 31), (38, 39), (40, 45), (44, 50))
    line("b", (30, 32), (31, 38), (35, 43))
    line("h", (44, 17), (39, 26), (37, 34), (37, 38), weight=2)
    line("h", (28, 29), (34, 25), (43, 22), weight=3)
    for column, row in ((30, 28), (34, 25), (39, 23)):
        line("W", (column, row - 1), (column + 1, row + 1), weight=2)


def _locks(brush):
    if brush.view == 3:
        brush.fill("d", (70, 18), (79, 26), (80, 36), (82, 41), (78, 40), (75, 46), (69, 50), (65, 36))
        brush.fill("b", (70, 18), (78, 26), (79, 36), (81, 40), (77, 38), (75, 44), (69, 48), (67, 34))
        brush.fill("a", (69, 18), (77, 26), (78, 36), (76, 33), (74, 41), (70, 44))
        brush.line("c", (70, 19), (74, 27), (75, 35), (74, 40), (71, 44))
        brush.line("h", (71, 22), (73, 29), (73, 35), (71, 40), weight=2)
        return
    brush.fill("x", (74, 28), (81, 33), (81, 39), (79, 44), (76, 48), (72, 51), (71, 39))
    brush.fill("c", (74, 30), (80, 33), (80, 39), (78, 44), (74, 48), (72, 39))
    brush.fill("b", (75, 31), (79, 34), (79, 40), (77, 44), (74, 46), (73, 39))
    brush.line("a", (78, 34), (78, 39), (76, 44), weight=2)


def head(ink, grid, pose, offset):
    layer = Ink(grid.size)
    brush = Brush(layer, grid, pose.head)
    if brush.view == 4 or (brush.view == 3 and brush.sign > 0):
        _ornament(brush)
    _crown(brush)
    if brush.view <= 2:
        _band(brush)
        if brush.view == 1:
            _locks(brush)
        _cheek(brush)
        if brush.view == 2:
            _pony(brush, pose, 33 if grid.size < 40 else 32, -1, brush.sign > 0)
            _profile_fringe(brush)
        else:
            pony = Ink(grid.size)
            _pony(Brush(pony, grid, pose.head), pose, 22 if grid.size < 40 else 24, -1, brush.sign > 0)
            layer.paste(pony, (_pony_shift(pony, offset[0]) - offset[0], 0))
            _fringe(brush)
        _temple(brush)
        _features(brush, pose)
        _ornament(brush)
    else:
        if brush.view == 3:
            _locks(brush)
        _back(brush)
        _band(brush)
        if brush.view == 3:
            if brush.sign < 0:
                _ornament(brush)
            _pony(brush, pose, 69, 1, brush.sign > 0)
        for side in (-1, 1):
            if side == 1 and brush.view == 3:
                continue
            center = 50 + side * 27
            brush.flower(center, 49, 5, "x" if side * brush.sign > 0 else "U")
            brush.line("c", (center - side * 3, 44), (center - side * 4, 49), (center - side * 7, 52), weight=2)
    ink.paste(layer, offset, outline=True)
