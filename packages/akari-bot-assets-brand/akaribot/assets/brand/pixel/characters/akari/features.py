from functools import cache

from pixel_actor.layout import layout, pixel
from pixel_actor.model import Face

from .front import EYE_BOX, MOUTH, master


EXPRESSIONS = {
    "smile": Face(),
    "happy": Face(0, 0, 1, blush=0.7, jaw=0.65, lift=0.4),
    "laugh": Face(0, 0, 1, blush=1, jaw=1),
    "surprise": Face(1.25, 1.25, brow=1, smile=0, jaw=0.8),
    "shy": Face(0.83, 0.83, gaze=-1, down=1, blush=1, lean=-0.45, lift=-0.8),
    "puzzled": Face(0.59, 1.1, brow=0.9, gaze=1, smile=0, jaw=0.44, lean=1),
    "sad": Face(0.83, 0.83, brow=0.8, smile=-1, tear=1, lift=-0.5),
    "angry": Face(0.63, 0.63, brow=-1, blush=0.6, smile=-0.3),
    "sleepy": Face(0.42, 0.42, gaze=0, down=0.7, smile=0, lift=-1),
    "wink": Face(0, 1, 1, blush=0.7, smile=1, jaw=0.3, lean=-0.5),
    "question": Face(1, 0.76, brow=0.9, gaze=1, smile=0, jaw=0.5, lean=-0.72, question=1),
    "cry": Face(0, 0, brow=1, blush=0.8, smile=-1, jaw=1, sob=1),
    "love": Face(blush=1, jaw=0.8, heart=1),
    "sparkle": Face(blush=0.6, jaw=0.65, star=1),
    "dizzy": Face(smile=0, jaw=0.65, spiral=1),
}


@cache
def _pattern(width, height, side):
    if width == 1:
        return 0, 1, ["#"] + ["i"] * (height - 1) + ["j"]
    if 3 <= width <= 5:
        palette = {3: ("iWi", "ijj", "jkk"), 4: ("iiii", "iWij", "jkkj"), 5: ("miiim", "iWWij", "jkkkj")}
        upper, middle, lower = palette[width]
        lines = ["#" * width, upper if height >= 3 else middle] + [middle] * (height - 2) + [lower]
        if height >= 4:
            lines[-2] = {3: "ijj", 4: "ijWj", 5: "ijjWj"}[width]
        return 0, 1, lines
    size = 25 if width <= 3 else 50 if width <= 6 else 100
    source = layout(size)
    start, top, end = EYE_BOX[size]
    lines = master(size)[1][side]
    extra = start - source.eye if not side else source.eye + source.eye_width - end
    brow = source.eye_top - top
    thickness = max(1, pixel(width * brow / source.eye_width))
    result = []
    for row in range(-thickness, height):
        original = (
            pixel(row * brow / thickness)
            if row < 0
            else pixel(row * (source.eye_bottom - source.eye_top) / max(1, height - 1))
        )
        line = lines[brow + original]
        values = []
        for col in range(extra, width + len(line) - source.eye_width + extra):
            index = (
                pixel(col * (source.eye_width - 1) / max(1, width - 1))
                if 0 <= col < width
                else col
                if col < 0
                else source.eye_width
            )
            values.append(line[index - extra])
        result.append("".join(values))
    return extra, thickness, result


def _symbol_eye(ink, face, left, top, diameter):
    if face.heart >= 0.5:
        pattern = (
            ".mm...mm.",
            "mkkm.mkkm",
            "kWWkkkkkj",
            "kWkkkkkkj",
            "jkkkkkkji",
            ".jkkkjji.",
            "..jjjji..",
            "...iji...",
            "....i....",
        )
        small = ("k.k", "iji", ".i.")
    elif face.star >= 0.5:
        pattern = (
            "..#####..",
            ".miiGiim.",
            "mijjGjjim",
            "ijjGWGjji",
            "iGGWWWGGi",
            "ijjGWGjji",
            "ikkkGkkki",
            ".ikkGkki.",
            "..ikkki..",
        )
        small = ("#G#", "GWG", "iGi")
    else:
        pattern = (
            "..#####..",
            ".#.....#.",
            "#.......#",
            "#..mmm..#",
            "#.m..m..#",
            "#.m.....#",
            "#..mmmmm.",
            ".#.......",
            "..#####..",
        )
        small = ("###", "#.m", ".m#")
    if diameter == 3:
        ink.stamp(left, top, small)
        return
    for row in range(diameter):
        for column in range(diameter):
            key = pattern[pixel(row * 8 / (diameter - 1))][pixel(column * 8 / (diameter - 1))]
            if key != ".":
                ink.span(key, left + column, left + column, top + row)


def eye(ink, face, side, start, top, width, height, symbol_width=None):
    openness = face.left if side else face.right
    extra, brow, pattern = _pattern(width, height, side)
    bottom = top + height - 1
    end = start + width - 1
    middle = (start + end) / 2
    sign = 1 if side else -1
    if face.blush > 0.34:
        center = pixel(middle + sign * width * 0.22)
        radius = max(1, pixel(width * (0.16 + face.blush * 0.13)))
        if width <= 3:
            ink.span("c", center, center, bottom + 1)
        else:
            ink.span("c" if face.blush > 0.8 else "b", center - radius, center + radius, bottom + 1)
        if width >= 5 and face.blush > 0.65:
            ink.span("b", center - radius + 1, center + radius - 1, bottom + 2)
            for column in range(center - radius + 1, center + radius, 2):
                ink.span("d", column, column, bottom + 1)
    if face.sob > 0.4:
        center = pixel(middle + sign * width * 0.24)
        source = top + pixel(height * 0.6)
        tip = bottom + max(1, pixel(width * (0.25 + face.jaw * 0.35)))
        radius = pixel(width * 0.14)
        for row in range(source, tip + 1):
            half = max(0, radius - int(row == tip))
            ink.span("g", center - half, center + half, row)
            if half:
                ink.span("u", center - half + 1, center + half, row)
            if row == source + 1 or row == tip - 1:
                ink.span("w" if half else "u", center, center, row)
    if openness <= 0.18:
        level = top + pixel((height - 1) * 0.55)
        if width < 4:
            left = start - (not side)
            right = end + side
            smile = face.curve >= 0.45
            ink.span("#", left + 1, right - 1, level - int(smile))
            for corner in (left, right):
                ink.span("#", corner, corner, level - int(not smile))
            return
        arch = max(1, pixel(width / 4))
        for index in range(-1 if not side else 0, width + side):
            fraction = (index + 0.5) / width * 2 - 1
            rise = pixel(arch * min(1, fraction**2))
            row = level + rise - arch if face.curve >= 0.45 else level - rise + arch // 2
            ink.span("#", start + index, start + index, row)
            if width > 6:
                ink.span("m", start + index, start + index, row + 1)
        return
    if max(face.heart, face.star, face.spiral) >= 0.5:
        diameter = max(3, (symbol_width or width) | 1)
        left = start + (width - diameter + side) // 2
        _symbol_eye(ink, face, left, top + (height - diameter) // 2, diameter)
        return
    gaze = pixel(face.gaze * max(1, width * 0.16))
    down = pixel(face.down * height * 0.15)
    cut = pixel(height * (1 - min(1, openness)))
    if width <= 3 and face.brow < -0.5:
        ink.line("#", (start - (not side), top - side), (end + side, top - (not side)))
        ink.span("i", start, end, bottom)
        return
    for offset, line in enumerate(pattern, -brow):
        for index, key in enumerate(line, extra):
            column = start + index
            slope = pixel(-face.brow * sign * (index - (width - 1) / 2) * 0.35)
            if cut or face.brow < -0.4:
                curve = pixel((abs(index - (width - 1) / 2) / width) ** 2 * width * 0.54)
                lid = min(height - 1, cut - 1 + slope + curve)
                if offset < lid - int(width >= 7):
                    continue
                if offset <= lid:
                    key = ("#" if offset == lid else "m") if 0 <= index < width else "."
                elif offset == lid + 1 and width > 4 and index in (1, 2):
                    key = "W"
            if key in "ijkWpP" and (gaze or down):
                original = index - gaze - extra
                value = pattern[max(0, offset + brow - down)][original] if 0 <= original < len(line) else "."
                key = value if value in "ijkWpP" else "W"
            if key != ".":
                ink.span(key, column, column, top + offset)
    if cut and width >= 4:
        outside = end if side else start
        level = top + cut - 1 + pixel(width * 0.1 - face.brow * width * 0.14)
        ink.line("#", (outside, level), (outside + sign, level - 1))
    if openness > 1.13:
        ink.span("#", start, end, top - brow)
        ink.span("W", start, end, bottom + 1)
        ink.span("k", pixel(middle), pixel(middle), bottom)
    if abs(face.brow) >= 0.5 and width > 3:
        inside = end if not side else start
        outside = start if not side else end
        level = top - brow - 1 + cut
        ink.line("x", (outside, level), (inside, level - face.brow * max(1, width * 0.18)))
    if face.tear > 0.4:
        outside = start if not side else end
        ink.span("W", outside, outside, bottom)
        ink.span("l", outside, outside, bottom + 1)


def profile_mouth(ink, grid, face, sign, row):
    height = max(1, pixel(face.jaw * grid.at(2, 3, 5)))
    if height == 1 and abs(face.smile) > 0.55:
        edge = ink.edge(row, sign)
        width = grid.at(2, 3, 4) if face.smile > 0 else grid.at(3, 3, 6)
        corner = edge - sign * (width - 1)
        ink.span("x", corner, corner, row - 1 if face.smile > 0 else row + 1)
        ink.line("m", (corner + sign, row), (edge, row))
        return
    width = grid.at(2, 3, 6)
    if face.jaw > 0.2 and face.smile < 0.5:
        width = max(1, width - 1)
    for offset in range(height):
        level = row + offset - (height - 1) // 2
        edge = ink.edge(level, sign)
        inset = int(width > 2 and height > 1 and offset in (0, height - 1))
        inside = edge - sign * (width - 1 - inset)
        ink.span("m" if offset < height * 0.55 else "d", min(edge, inside), max(edge, inside), level)
        if width >= 4 and 0 < offset < height - 1:
            ink.span("k" if offset > height * 0.35 else "i", min(edge, inside) + 1, max(edge, inside) - 1, level)


def mouth(ink, grid, face, center, row):
    if face.jaw < 0.21 and face.smile > 0.55 and grid.size in MOUTH:
        start, _, lips = MOUTH[grid.size]
        ink.stamp(start + pixel(center - grid.axis2 / 2), row, lips.splitlines())
        return
    width = max(1, grid.center_width(1, 4, 6))
    if face.smile <= 0.55 and face.jaw > 0.2:
        width = max(1, width - 2)
    if width < 3 and (face.jaw > 0.25 and face.smile > 0.55 or face.smile < -0.55):
        width += 2
    left = pixel(center - (width - 1) / 2)
    right = left + width - 1
    if face.smile > 0.55 and face.jaw > 0.21:
        if width <= 3:
            if face.jaw > 0.75:
                ink.span("m", left, right, row)
                ink.span("k", pixel(center), pixel(center), row + 1)
            else:
                ink.span("x", left, right, row)
            return
        if face.jaw > 0.78:
            left -= 1
            right += 1
            width += 2
    if face.jaw > 0.2:
        height = max(1, pixel(face.jaw * grid.at(2, 3, 5)))
        top = row - (height - 1) // 2
        for offset in range(height):
            inset = int(width > 2 and ((offset == 0 and face.smile < 0.5) or (offset == height - 1 and height > 1)))
            ink.span("m" if offset < height * 0.55 else "d", left + inset, right - inset, top + offset)
            if width > 3 and 0 < offset < height - 1:
                ink.span("k" if offset > height * 0.35 else "i", left + 1, right - 1, top + offset)
    elif width > 2 and abs(face.smile) > 0.55:
        raised = int(face.smile < 0)
        ink.span("x", left + 1, right - 1, row + 1 - raised)
        for column in (left, right):
            ink.span("d", column, column, row + raised)
    else:
        ink.span("m" if face.smile < 0.3 else "x", left, right, row)


def front_face(ink, grid, face, offset):
    shift, drop = offset
    for side, start in enumerate(grid.pair(grid.eye, grid.eye_width)):
        eye(ink, face, side, start + shift, grid.eye_top + drop, grid.eye_width, grid.eye_bottom - grid.eye_top + 1)
    mouth(ink, grid, face, grid.axis2 / 2 + shift, grid.at(11, 25, 51) + drop)
