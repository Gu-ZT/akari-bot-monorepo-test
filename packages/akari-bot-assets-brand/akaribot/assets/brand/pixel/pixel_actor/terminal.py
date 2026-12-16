from .playback import IndexedFrame, Library


XTERM = (
    0,
    96,
    168,
    204,
    211,
    217,
    224,
    225,
    231,
    169,
    205,
    212,
    218,
    219,
    134,
    141,
    183,
    189,
    195,
    255,
    223,
    132,
    162,
    198,
    211,
    68,
    117,
    195,
    173,
    222,
    72,
    158,
)


def blocks(frame: IndexedFrame, size: int, box):
    left, top, right, bottom = box
    across = frame.offset[0] - frame.pivot2[0] // 2 - left
    down = frame.offset[1] - frame.pivot2[1] // 2 - top

    def color(column, row):
        if 0 <= column - across < size and 0 <= row - down < size and row < bottom - top:
            return frame.pixels[(row - down) * size + column - across]
        return 0

    for row in range(0, bottom - top, 2):
        cells = []
        for column in range(right - left):
            upper = color(column, row)
            lower = color(column, row + 1)
            if upper:
                cells.append(("▀", upper, lower))
            else:
                cells.append(("▄" if lower else " ", lower, 0))
        yield cells


def ansi_preview(library: Library, light=False, indexed=False):
    background = 255 if light else 235
    colors = [f"5;{background}"]
    for index, value in enumerate(library.palette[1:], 1):
        colors.append(f"5;{XTERM[index]}" if indexed else "2;" + ";".join(map(str, value[:3])))
    lines = []
    frame = library.at("idle", 0)
    for cells in blocks(frame, library.size, library.clips["idle"]["stage"]):
        line = ""
        previous = None
        for symbol, foreground, back in cells:
            if (foreground, back) != previous:
                line += f"\033[38;{colors[foreground]};48;{colors[back]}m"
                previous = foreground, back
            line += symbol
        lines.append(line + "\033[0m")
    return "\n".join(lines)
