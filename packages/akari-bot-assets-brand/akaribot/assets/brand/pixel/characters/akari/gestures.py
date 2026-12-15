from dataclasses import replace
from math import cos, sin, tau

from PIL import Image

from pixel_actor.face import smooth
from pixel_actor.layout import pixel

from .ink import Ink


def gesture_pose(pose):
    weight = pose.gesture_weight
    face = pose.face
    if pose.gesture == "read":
        scan = (pose.gesture_ms - 320) % 1120
        gaze = -0.8 + 1.6 * (smooth(scan / 720) - smooth((scan - 800) / 320))
        face = replace(face, down=weight, gaze=gaze * weight, lift=face.lift - 0.5 * weight)
    if pose.gesture == "peek":
        glance = smooth((pose.gesture_ms - 1080) / 240) - smooth((pose.gesture_ms - 1600) / 320)
        face = replace(face, gaze=weight * (glance - 1), down=weight * 0.35, lift=face.lift + 0.4 * glance)
    return replace(pose, face=face)


def _spark(ink, column, row, radius):
    for level in range(-radius, radius + 1):
        half = radius if not level else max(0, radius // 2 - abs(level))
        ink.span("O", column - half, column + half, row + level)
        if half:
            ink.span("G", column - half + 1, column + half - 1, row + level)
    ink.span("W", column, column, row)


def accents(ink, grid, pose):
    face = pose.face
    size = grid.size
    phase = tau * pose.time_ms / 880
    if face.question > 0.4:
        if size < 40:
            mark = ("UUU", "..U", ".U.", "...", ".U.")
        elif size < 70:
            mark = (".UUU.", "UllvU", "U..vU", "..vU.", "..U..", ".....", "..U..")
        else:
            mark = (
                "..UUUUU..",
                ".UlllvvU.",
                "UlWWlvvvU",
                "UlvU.UvvU",
                "UUU..UvvU",
                "....UvvU.",
                "...UvvU..",
                "...UvU...",
                "...UUU...",
                ".........",
                "...UUU...",
                "...UlU...",
                "...UUU...",
            )
        rise = pixel((1 - face.question + 0.35 * sin(phase)) * size * 0.06)
        layer = Ink(size)
        margin = grid.at(1, 2, 5)
        column = margin if pose.gesture == "peek" else size - len(mark[0]) - margin
        layer.stamp(column, max(1, grid.at(1, 3, 7) + rise), mark)
        ink.paste(layer, outline=True)
    if face.heart > 0.45:
        pattern = (
            ("i.i", "iki", ".i.")
            if size < 45
            else (
                ".mm.mm.",
                "mkWmkkm",
                "mWkkkkm",
                "mkkkkjm",
                ".mkjjm.",
                "..mjm..",
                "...m...",
            )
        )
        for side in (0, 1):
            progress = (pose.time_ms / 1200 + 0.5 * side) % 1
            if progress < 0.85:
                column = grid.at(1, 2, 6) if not side else size - len(pattern[0]) - grid.at(1, 2, 6)
                ink.stamp(column, pixel(size * (0.24 - 0.24 * progress)), pattern)
    if face.spiral > 0.4:
        for index in range(3):
            angle = phase + tau * index / 3
            column = pixel(grid.axis2 * (0.5 + 0.35 * cos(angle)))
            level = pixel(size * (0.105 + 0.064 * sin(angle)))
            _spark(ink, column, level, max(1, pixel(size * 0.035)))
    if face.star > 0.4:
        for side in (-1, 1):
            wave = side * sin(phase)
            column = pixel(grid.axis2 * (0.5 + side * 0.415))
            level = pixel(size * (0.18 + 0.07 * wave))
            _spark(ink, column, level, max(1, pixel(size * (0.043 + 0.014 * wave))))
            if size >= 48:
                _spark(ink, column - side * pixel(size * 0.068), level - pixel(size * 0.07), pixel(size * 0.021))


def _hand(ink, column, level, size, sign):
    if size < 40:
        pattern = (".x.", "xfx", ".x.")
    elif size < 70:
        pattern = (".xx.", "xffx", "xhfx", "xffx", ".xx.")
    else:
        pattern = ("..xxx..", ".xfffx.", "xffWffx", "xffWffx", "xhffffx", "xfffhfx", ".xhhhx.", "..xxx..")
    if sign < 0:
        pattern = tuple(line[::-1] for line in pattern)
    ink.stamp(column - len(pattern[0]) // 2, level - len(pattern) // 2, pattern)


def book(ink, grid, pose, shoulder):
    weight = pose.gesture_weight
    if weight < 0.1:
        return
    size = grid.size
    scale = size / 100
    center = grid.axis2 / 2
    spread = (21 + 2 * weight) * scale
    turn = smooth(((pose.gesture_ms - 720) % 1120 - 240) / 520) if pose.gesture_ms >= 720 else 0
    top = grid.at(15, 32, 64) + shoulder + pixel((1 - weight) * size * 0.1)
    height = max(2, pixel((6 + 12 * weight) * scale))
    bottom = top + height
    arch = max(1, pixel(3 * scale))
    depth = max(1, pixel(3 * scale))
    edge = Ink(size)
    if 0 < turn < 1:
        lift = sin(turn * tau / 2)
        across = center - (spread - depth) * cos(turn * tau / 2)
        tip = across, top - arch - depth - 7 * scale * lift
        fold = (center + across) / 2 - 3 * scale * lift, top - arch - depth - 4 * scale * lift
        edge.fill("W" if turn < 0.5 else "L", (center, top), fold, tip, (across, top))
        edge.line("v", (center, top), fold, tip, (across, top))
    for side in (-1, 1):
        outer = center + side * (spread - depth)
        crest = center + side * spread * 0.55, top - arch - depth
        corner = outer, top - arch - depth
        edge.fill("Y", (center, top), crest, corner, (outer, top))
        edge.line("W", (center, top - 1), crest, corner)
        end = center + side * spread
        outer_top = top - arch
        outer_base = bottom - arch - 1
        edge.fill("U", (center, top), (end, outer_top), (end, outer_base), (center, bottom))
        inset = center + side * depth
        lip = end - side
        edge.fill("V", (inset, top), (lip, outer_top), (lip, outer_base - 1), (inset, bottom - 1))
        edge.line("v", (inset, top), (lip, outer_top))
        if size >= 48 and weight > 0.5:
            corner = end - side * depth
            edge.line("Y", (corner, outer_top + depth), (lip, outer_top + 1), (corner, outer_top + 1))
            edge.line("G", (corner, outer_base - depth), (lip, outer_base - 1), (corner, outer_base - 1))
            edge.line("l", (inset, top + 1), (inset, bottom - 2))
        if size >= 65 and weight > 0.45:
            inside = inset + side * depth
            edge.line("v", (corner, outer_top + 2), (inside, top + 2), (inside, bottom - 3), (corner, outer_base - 2))
    if weight > 0.4:
        column = pixel(center + spread * 0.52)
        row = pixel((top + bottom - arch) / 2)
        if size >= 65:
            emblem = ("...G...", "..YGY..", ".YGWGY.", "GGWWWGG", ".YGWGY.", "..YGY..", "...G...")
            edge.stamp(column - 3, row - 3, emblem)
        else:
            edge.stamp(column - 1, row - 1, (".G.", "GWG", ".G."))
    spine = max(0, pixel(1.5 * scale))
    for level in range(top, bottom + 1):
        color = "G" if level in (top + depth, bottom - depth) else "U"
        edge.span(color, pixel(center) - spine, pixel(center) + spine, level)
    across = center - spread * 0.4
    edge.line("r", (across, bottom - 1), (across, bottom + depth), width=depth)
    if size >= 48:
        edge.line("p", (across, bottom - 1), (across, bottom + depth))
    for side in (-1, 1):
        _hand(edge, pixel(center + side * spread), pixel(top + 0.42 * height - arch / 2), size, side)
    ink.paste(edge, outline=True)


def _bent_sleeve(wall, grid, edge, angle, across):
    size = grid.size
    radians = angle * tau / 360
    elbow = across + size * (0.26 + 0.04 * cos(radians) - 0.67 * sin(radians))
    if elbow >= edge:
        return
    sleeve = Ink(size)
    width = edge - elbow

    def point(across, level):
        return elbow + width * across, size * level

    sleeve.fill(
        "x",
        point(0.24, 0.63),
        point(0.55, 0.62),
        point(0.72, 0.655),
        point(1, 0.66),
        point(1, 0.745),
        point(0.25, 0.765),
        point(0, 0.73),
        point(0, 0.68),
    )
    sleeve.fill(
        "P",
        point(0.26, 0.64),
        point(0.55, 0.635),
        point(0.72, 0.67),
        point(1, 0.67),
        point(1, 0.735),
        point(0.25, 0.75),
        point(0.06, 0.72),
        point(0.06, 0.68),
    )
    sleeve.line("h", point(0.18, 0.69), point(0.36, 0.66), point(0.52, 0.66), width=grid.at(1, 2, 4))
    sleeve.line("r", point(0.3, 0.745), point(0.63, 0.72), width=grid.at(1, 1, 2))
    sleeve.line("W", point(0.72, 0.66), point(0.57, 0.70), point(0.69, 0.75), width=grid.at(1, 2, 3))
    wall.paste(sleeve, outline=True)


def behind_wall(image, grid, pose):
    size = grid.size
    elapsed = pose.gesture_ms
    weight = pose.gesture_weight
    reveal = smooth((elapsed - 360) / 480) - 0.38 * smooth((elapsed - 1320) / 320)
    reveal += 0.38 * smooth((elapsed - 1720) / 360) - smooth((elapsed - 2480) / 400)
    edge = size - pixel(size * 0.36 * weight)
    if edge == size:
        return image
    angle = grid.at(31, 33, 34) * reveal
    across = pixel(size * (0.64 * weight - 0.1 * reveal) - grid.at(1, 0, 0) * reveal)
    down = pixel(size * 0.045 * sin(tau * reveal / 2))
    image = image.rotate(
        angle,
        resample=Image.Resampling.NEAREST,
        center=(size * 0.26, size * 1.32),
        translate=(across, down),
    )
    image.paste((0, 0, 0, 0), (edge, 0, size, size))
    wall = Ink(size)
    if reveal > 0.5:
        _bent_sleeve(wall, grid, edge, angle, across)
        accents(wall, grid, pose)
    lip = max(1, pixel(size * 0.045))
    block = max(3, pixel(size * 0.13))
    for row in range(grid.ground + 1):
        wall.span("l" if row % block else "v", edge, size - 1, row)
        seam = edge + lip + block + row // block % 2 * block
        if seam < size:
            wall.span("v", seam, seam, row)
        wall.span("V", edge, min(size - 1, edge + lip), row)
        wall.span("U", edge, edge, row)
        if edge + 1 < size:
            wall.span("L", edge + 1, edge + 1, row)
        if row % block == 1 and edge + lip + 2 < size:
            wall.span("L", edge + lip + 1, min(size - 1, seam - 1), row)
    if reveal > 0.08:
        _hand(wall, edge, pixel(0.55 * size), size, 1)
        _hand(wall, edge, pixel(0.71 * size), size, 1)
    image.alpha_composite(wall.finish()[0])
    return image
