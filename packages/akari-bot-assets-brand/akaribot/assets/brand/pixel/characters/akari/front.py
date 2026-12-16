from collections import defaultdict
from functools import cache
from itertools import groupby

import draw
from pixel_actor.layout import layout, pixel, project

from .arms import use_expression_arms
from .ink import PAD, RGB, Ink


EYE_BOX = {25: (8, 8, 11), 50: (16, 18, 23), 100: (33, 37, 46)}
MOUTH = {
    25: (12, 11, "x"),
    50: draw.MEDIUM_SMILE,
    100: (draw.LARGE_SMILE[0], draw.LARGE_SMILE[1] + 3, draw.LARGE_SMILE[2]),
}
SLEEVE_EDGES = {25: (7, 7, 9, 8, 7, 7), 50: (20, 20, 20, 20, 20, 19, 18, 17)}
UNDERLAYS = {
    25: (
        ("collar", 7, 12, ("xllUxx", "....xW")),
        ("skirt", 5, 15, ("...x", "..#", ".#", "#p")),
        ("leg", 8, 21, ("#WWLx",)),
    ),
    50: (
        ("collar", 18, 28, ("xUllUxx", "......x")),
        ("arm", 16, 29, (".#Ul", "#")),
        ("skirt", 15, 31, ("....x", "....x", "....x", "...#r", "..#r", "#pt", "#t")),
        ("leg", 20, 41, ("xLWWx",)),
    ),
}


def _small_part(size, column, row):
    outside = min(column, size - 1 - column)
    if size == 25:
        if row < 13 or row == 13 and (outside < 5 or outside >= 11):
            return "hair"
        if 14 <= row <= 21 and outside < (5, 5, 5, 4, 4, 4, 5, 4)[row - 14]:
            return "pony"
        if row >= 22:
            return "leg"
        shoulder = 13
    else:
        if row < 29 or row == 29 and (outside < 20 or outside >= 24) or row == 30 and outside < 17:
            return "hair"
        if 31 <= row <= 40 and outside < (12 if row == 40 else 14):
            return "pony"
        if row > 42 or row == 42 and outside >= 17:
            return "tail" if row < 45 and outside < 20 else "leg"
        shoulder = 30
    edges = SLEEVE_EDGES[size]
    if shoulder <= row < shoulder + len(edges) and outside < edges[row - shoulder]:
        return "arm"
    return "collar" if row < layout(size).waist else "skirt"


def _artwork(size):
    cells = [[[] for _ in range(size)] for _ in range(size)]
    if size == 100:
        for name, image, offset in draw._large_layers():
            sprite = draw.Sprite(size)
            sprite.image.alpha_composite(image, (0, offset))
            mask = sprite.image.getchannel("A").tobytes()
            for index, color in enumerate(sprite.outline().get_flattened_data()):
                if not color[3]:
                    continue
                row, column = divmod(index, size)
                cell = cells[row][column]
                if not mask[index] and cell:
                    continue
                tail = name == "leg" and row < 90 and min(column, size - 1 - column) < 41
                cell.append(("tail" if tail else name, RGB[color[:3]]))
        return cells

    image = draw._small() if size == 25 else draw._medium()
    for index, color in enumerate(image.get_flattened_data()):
        if color[3]:
            row, column = divmod(index, size)
            cells[row][column].append((_small_part(size, column, row), RGB[color[:3]]))
    for part, left, top, pattern in UNDERLAYS[size]:
        for row, line in enumerate(pattern, top):
            for column, key in enumerate(line, left):
                if key != ".":
                    for side in {column, size - 1 - column}:
                        cells[row][side].insert(0, (part, key))
    return cells


@cache
def master(size):
    cells = _artwork(size)
    start, top, end = EYE_BOX[size]
    mouth, lip, pattern = MOUTH[size]
    eyes = [[], []]
    for row in range(top, layout(size).eye_bottom + 1):
        for side, left in enumerate((start, size - end)):
            eye = []
            for cell in cells[row][left : left + end - start]:
                color = cell[-1][1]
                if color in "#mxijkWpP":
                    eye.append(color)
                    cell[-1] = "hair", "f"
                else:
                    eye.append(".")
            eyes[side].append("".join(eye))
    for offset, line in enumerate(pattern.splitlines()):
        for index, key in enumerate(line):
            if key != ".":
                cells[lip + offset][mouth + index][-1] = "hair", "f"
    return cells, eyes


def _guides(grid, row):
    if row <= grid.chin:
        return grid.at(1, 5, 11), grid.at(4, 9, 18), grid.eye, grid.eye + grid.eye_width - 1, grid.axis2 / 2
    if row < grid.hem or row == grid.hem and grid.size <= 31:
        return grid.at(0, 6, 12), grid.at(4, 12, 23), grid.at(5, 14, 27), grid.at(9, 19, 38), grid.axis2 / 2
    return grid.at(5, 13, 24), grid.at(8, 17, 33), grid.at(9, 20, 41), grid.axis2 / 2


def _row_map(grid, source, row, original):
    target = _guides(grid, row)
    master_guides = _guides(source, original)
    if len(target) != len(master_guides):
        master_guides = _guides(source, source.hem - 1 if row < grid.hem else source.hem + 1)
    columns = []
    for column in range((grid.size + 1) // 2):
        if column < target[0]:
            columns.append(-1)
        else:
            columns.append(min((source.size - 1) // 2, pixel(project(column, target, master_guides))))
    return columns + [source.axis2 - column for column in reversed(columns[: grid.size // 2])]


def _detail_size(grid, row):
    if row < grid.eye_top - 2:
        return 25 if grid.size < 30 else 50 if grid.size < 64 else 100
    if row <= grid.chin:
        return 25 if grid.size < 32 else 50 if grid.size < 67 else 100
    if row < grid.hem:
        return 25 if grid.size < 33 else 50 if grid.size < 70 else 100
    return 25 if grid.size < 36 else 50 if grid.size < 73 else 100


def _compact_legs(mapped, grid, row):
    level = row - grid.hem
    start = grid.at(8, 19, 39)
    if level == 0:
        for column in range(start - 1, grid.size - start + 1):
            mapped[column] = "skirt", "#"
        mapped[start] = "skirt", "v"
        mapped[grid.axis2 - start] = "skirt", "p"
        return
    for column in range(grid.size):
        outside = min(column, grid.axis2 - column)
        center = abs(grid.axis2 - 2 * column)
        if outside < start or (row == grid.ground and (outside == start or center <= 1)):
            mapped[column] = "", "."
        elif row == grid.ground or outside == start:
            mapped[column] = "leg", "#"
        elif center <= 1:
            mapped[column] = "leg", "x"
        elif row == grid.ground - 1:
            mapped[column] = "leg", "P" if outside == start + 2 else "p"
        elif row == grid.ground - 2 and level > 1:
            mapped[column] = "leg", "W" if outside == start + 1 else "r"
        else:
            mapped[column] = "leg", "L" if center <= 3 else "W"


@cache
def components(grid):
    result = defaultdict(list)
    for row in range(grid.crown, grid.ground + 1):
        scale = _detail_size(grid, row)
        source = layout(scale)
        original = pixel(project(row, grid.rows, source.rows))
        line = master(scale)[0][original]
        columns = range(scale) if scale == grid.size else _row_map(grid, source, row, original)
        mapped = []
        for column, index in enumerate(columns):
            cell = line[index] if 0 <= index < scale else ()
            for part, key in cell[:-1]:
                result[part].append((row, column, column, key))
            mapped.append(cell[-1] if cell else ("", "."))
        if scale != grid.size:
            if row < grid.at(2, 4, 8) and pixel(project(row + 1, grid.rows, source.rows)) > original + 1:
                skipped = master(scale)[0][original + 1]
                for column, index in enumerate(columns):
                    if (
                        0 <= index < scale
                        and mapped[column][1] == "."
                        and skipped[index]
                        and skipped[index][-1][1] == "#"
                    ):
                        mapped[column] = skipped[index][-1]
            if grid.size < 36 and row >= grid.hem:
                _compact_legs(mapped, grid, row)
            for side in (0, 1):
                indexes = range(grid.size // 2) if not side else range(grid.axis2, grid.size // 2, -1)
                previous = "."
                for column in indexes:
                    part, color = mapped[column]
                    if (
                        previous == "."
                        and color != "."
                        and (row > grid.chin or column < grid.eye or column > grid.axis2 - grid.eye)
                    ):
                        mapped[column] = part, "#"
                    previous = color
        for (part, color), run in groupby(enumerate(mapped), key=lambda item: item[1]):
            if color != ".":
                positions = [column for column, _ in run]
                result[part].append((row, positions[0], positions[-1], color))
    return result


def _split(grid, start, end):
    if start < grid.size // 2:
        yield start, min(end, grid.size // 2 - 1), -1
    if end >= grid.size // 2:
        yield max(start, grid.size // 2), end, 1


def _rows(original, offset):
    previous = None
    previous_target = 0
    for row, start, end, key in original:
        if previous is None or row != previous:
            target = row + offset(row)
            first = previous_target + 1 if previous == row - 1 else target
            first = min(first, target)
            previous_target = target
            previous = row
        for level in range(first, target + 1):
            yield row, level, start, end, key


def _raised_arms(ink, grid, shoulder, spread):
    sleeves = Ink(grid.size)
    for sign, angle in ((-1, -84), (1, 64)):
        layer = Ink(grid.size)
        for row, start, end, key in components(grid)["arm"]:
            if (start < grid.size // 2) == (sign < 0):
                layer.span(key, start, end, row)
        pivot = PAD + grid.size * (0.5 + sign * 0.12), PAD + grid.at(14, 30, 60) + 0.5
        layer.image = layer.image.rotate(angle * spread, center=pivot)
        sleeves.paste(layer, (0, shoulder))
    ink.paste(sleeves)
    edge = grid.at(7, 15, 30)
    sleeves.image.paste(0, (PAD + edge, 0, PAD + grid.size - edge, sleeves.image.height))
    return sleeves


def front_body(ink, grid, pose, shoulder, waist, hem, drop):
    data = components(grid)
    size = grid.size
    center = grid.axis2 / 2
    stretch = pixel(pose.crouch * size * 0.032 + abs(pose.hem_swing) * size * 0.018)
    reach = pixel((pose.height * 0.50 - pose.crouch * 0.024) * size)
    if not pose.feet:

        def tail_offset(row):
            progress = max(0, row - grid.hem) / (grid.ground - grid.hem)
            return pixel(hem * (1 - progress) - size * progress * pose.ribbon_lift * 0.036)

        for row, level, start, end, key in _rows(data["tail"], tail_offset):
            progress = max(0, row - grid.hem) / (grid.ground - grid.hem)
            drift = pixel(size * progress * pose.ribbon_swing * 0.08)
            ink.span(key, start + drift, end + drift, level)
        for row, start, end, key in data["leg"]:
            progress = min(1, max(0, row - grid.hem) / (grid.ground - grid.hem) * 2)
            inward = pixel(pose.height * size * 0.09 * progress)
            for left, right, sign in _split(grid, start, end):
                shift = -sign * inward
                lift = 0
                if pose.gesture in ("swing", "mirror_out", "cheer", "reminisce"):
                    step, rise = (pose.right_step, pose.right_lift) if sign < 0 else (pose.left_step, pose.left_lift)
                    shift += pixel(step * size * progress)
                    lift = pixel(rise * size * progress)
                ink.span(key, left + shift, right + shift, row - lift)
    if pose.skirt:
        return

    chest = grid.at(14, 32, 63)
    collar = min(drop, max(shoulder, waist))

    def dress_offset(row):
        if row <= chest:
            return collar
        if row >= grid.hem:
            return hem
        return pixel(project(row, (chest, grid.waist, grid.hem), (collar, waist, hem)))

    def arm_progress(row):
        return min(1, max(0, (row - grid.chin) / (grid.at(18, 37, 75) - grid.chin)))

    def arm_offset(row):
        return shoulder - pixel(max(0, reach) * arm_progress(row) / 2)

    cuffs = None
    for part in ("skirt", "arm", "collar"):
        if part == "arm" and (
            pose.gesture in ("mirror_out", "swing", "summon", "sip_tea", "cheer", "reminisce")
            or (pose.gesture == "peek" and pose.gesture_weight == 1)
            or use_expression_arms(pose)
        ):
            if pose.gesture == "mirror_out" and pose.gesture_weight:
                cuffs = _raised_arms(ink, grid, shoulder, pose.gesture_weight)
            continue
        for row, level, start, end, key in _rows(data[part], arm_offset if part == "arm" else dress_offset):
            ratio = max(0, (row - grid.waist) / (grid.hem - grid.waist))
            for left, right, sign in _split(grid, start, end):
                if part == "arm":
                    shift = pixel(reach * arm_progress(row)) * sign
                    ink.span(key, left + shift, right + shift, level)
                    continue
                amount = stretch * ratio * 3.8 / size if part == "skirt" else 0
                first = pixel(left + (left - center - 0.5) * amount)
                last = pixel(right + (right - center + 0.5) * amount)
                ink.span(key, first, last, level)
    return cuffs


def front_ponies(ink, grid, pose, offset):
    data = components(grid)
    shift, drop = offset
    root = grid.at(14, 31, 63)
    curl = grid.at(18, 37, 73)
    margin = grid.at(0, 5, 11)

    def progress(row):
        return min(1, max(0, (row - root) / (curl - root)))

    def pony_offset(row):
        return drop - pixel(progress(row) * pose.hair_lift * grid.size * 0.038)

    for row, level, start, end, key in _rows(data["pony"], pony_offset):
        drift = min(margin, max(-margin, pixel(pose.hair_swing * progress(row) * grid.size * 0.04) + shift))
        ink.span(key, start + drift, end + drift, level)


def front_hair(ink, grid, offset):
    shift, drop = offset
    for row, start, end, key in components(grid)["hair"]:
        ink.span(key, start + shift, end + shift, row + drop)
