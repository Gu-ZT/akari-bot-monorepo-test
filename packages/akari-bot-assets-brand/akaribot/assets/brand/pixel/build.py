import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw

from characters.akari import akari
from characters.akari.scenes import SCENES, Scene, clips, compact_jump
from pixel_actor.export import animation, export_library, save_animation
from pixel_actor.layout import layout, pixel
from pixel_actor.model import DIRECTIONS, Pose
from pixel_actor.motion import Animator
from pixel_actor.playback import Library
from pixel_actor.render import Renderer
from pixel_actor.terminal import XTERM, blocks


OUTPUT = Path(__file__).parent / "review"
LIGHT = "#f6f3fc"
DARK = "#332b47"
RENDERER = Renderer(akari)


def _paste(sheet, image, center, bottom, scale, ground=None):
    ground = layout(image.width).ground if ground is None else ground
    target = (
        image if scale == 1 else image.resize((image.width * scale, image.height * scale), Image.Resampling.NEAREST)
    )
    sheet.paste(target, (center - target.width // 2, bottom - (ground + 1) * scale), target)


def _sizes():
    atlas = Image.new("RGBA", (8 * 100, sum(range(25, 101))))
    offset = 0
    frames = []
    for size in range(25, 101):
        for index, direction in enumerate(DIRECTIONS):
            frame = RENDERER.render(Pose.standing(direction), size)
            if frame.overflow:
                raise ValueError((direction, size))
            atlas.paste(frame.image, (index * 100, offset))
            if not index:
                frame.image.save(OUTPUT / "front" / f"{size}.png")
                stage = Image.new("RGBA", (100, 100))
                _paste(stage, frame.image, 50, 99, 1)
                frames.append(stage)
        offset += size
    atlas.save(OUTPUT / "sizes.png")
    save_animation(OUTPUT / "zoom.apng", frames + frames[-2:0:-1], [65] * 150)


def _adjacent():
    adjacent = (25, 26, 27, 31, 32, 37, 38, 49, 50, 51, 54, 55, 68, 69, 74, 75, 76, 98, 99, 100)
    sheet = Image.new("RGB", (1200, 1232), LIGHT)
    pen = ImageDraw.Draw(sheet)
    for index, size in enumerate(adjacent):
        column, row = index % 5 * 240 + 120, index // 5 * 308
        pen.rectangle((column - 120, row + 200, column + 119, row + 307), fill=DARK)
        image = RENDERER.render(Pose(), size).image
        grid = layout(size)
        body = image.crop((0, grid.crown, size, grid.ground + 1))
        enlarged = body.resize((pixel(size * 164 / body.height), 164), Image.Resampling.NEAREST)
        _paste(sheet, enlarged, column, row + 177, 1, ground=enlarged.height - 1)
        _paste(sheet, image, column, row + 303, 1)
        pen.text((column, row + 188), f"{size} px", anchor="mm", fill=DARK, font_size=13)
    sheet.save(OUTPUT / "adjacent.png")


def _gallery(filename, poses):
    sheet = Image.new("RGB", (len(poses) * 200, 640), LIGHT)
    pen = ImageDraw.Draw(sheet)
    pen.rectangle((0, 210, sheet.width - 1, 419), fill=DARK)
    for index, pose in enumerate(poses):
        for row, size in enumerate((100, 50, 25)):
            frame = RENDERER.render(pose, size)
            _paste(sheet, frame.image, index * 200 + 100, row * 210 + 205, 200 // size)
    sheet.save(OUTPUT / filename)


def _expression(name):
    actor = Animator(akari, automatic=False)
    actor.express(name)
    return actor.advance_to(240)[0]


def _synchronized(name):
    frames = []
    times = []
    for pose, duration, _ in SCENES[name].poses():
        sheet = Image.new("RGB", (840, 480), LIGHT)
        pen = ImageDraw.Draw(sheet)
        pen.rectangle((0, 330, 839, 479), fill=DARK)
        for column, size in enumerate((25, 50, 100)):
            frame = RENDERER.render(pose, size)
            for bottom, scale in ((272, 200 // size), (458, 1)):
                across, down = frame.offset
                center = column * 280 + 140 + scale * (across - pixel(size * 0.07 if name == "walk_jump" else 0))
                _paste(sheet, frame.image, center, bottom + scale * down, scale)
            pen.text((column * 280 + 140, 304), f"{size} x {size}", fill=DARK, anchor="mm", font_size=16)
        frames.append(sheet)
        times.append(duration)
    save_animation(OUTPUT / f"{name}.apng", frames, times)


def _showcase():
    scene = Scene(
        6400,
        (
            (240, "blink"),
            (640, "turn", "back"),
            (1300, "turn", "front"),
            (1840, "jump"),
            (2760, "move", "right"),
            (3760, "move", "left"),
            (5240, "stop"),
            (5920, "express", "wink"),
        ),
    )
    frames = []
    for pose, _, _ in scene.poses():
        sheet = Image.new("RGB", (888, 436), LIGHT)
        pen = ImageDraw.Draw(sheet)
        pen.rectangle((0, 296, 887, 435), fill=DARK)
        for column, size in enumerate((25, 50, 100)):
            frame = RENDERER.render(pose, size)
            across, down = frame.offset
            for bottom, scale in ((246, 200 // size), (416, 1)):
                center = column * 296 + 148 + (across - pixel(size * 0.12)) * scale
                _paste(sheet, frame.image, center, bottom + scale * down, scale)
            pen.text((column * 296 + 148, 270), f"{size} x {size}", fill=DARK, anchor="mm", font_size=16)
        frames.append(sheet.convert("P", palette=Image.Palette.ADAPTIVE, dither=Image.Dither.NONE))
    frames[0].save(OUTPUT / "showcase.gif", save_all=True, append_images=frames[1:], loop=0, duration=40)


def _stories():
    frames = []
    actions = [list(SCENES[name].poses()) for name in ("water", "mirror_in", "mirror_out", "swing")]
    length = max(map(len, actions))
    for moment in range(length):
        sheet = Image.new("RGB", (372 * len(actions), 348), LIGHT)
        sheet.paste(DARK, (372, 0, 1116, 348))
        for index, samples in enumerate(actions):
            local = moment - (length - len(samples)) // 2
            pose, _, _ = samples[max(0, min(local, len(samples) - 1))]
            frame = RENDERER.render(pose, 100)
            across, down = frame.offset
            _paste(sheet, frame.image, 186 + 372 * index + 3 * across, 333 + 3 * down, 3)
        frames.append(sheet.convert("P", palette=Image.Palette.ADAPTIVE, dither=Image.Dither.NONE))
    frames[0].save(OUTPUT / "stories.gif", save_all=True, append_images=frames[1:], loop=0, duration=40)


def _library(size):
    folder = OUTPUT / str(size)
    samples = clips(size)
    data = export_library(folder, akari, samples)
    for name, clip in samples.items():
        animation(folder / f"{name}.apng", clip.samples, plays=0 if clip.loop else 1)
    frames, durations = zip(*compact_jump(size))
    save_animation(folder / "compact_jump.apng", frames, durations)
    return data


def _terminal():
    library = Library(OUTPUT / "25")
    frame = library.at("idle", 0)
    cells = list(blocks(frame, 25, library.clips["idle"]["stage"]))
    sheet = Image.new("RGB", (1120, 322), DARK)
    pen = ImageDraw.Draw(sheet)
    levels = (0, 95, 135, 175, 215, 255)
    for index in range(4):
        background, text = ("#eeeeee", DARK) if index >= 2 else ("#262626", LIGHT)
        left = index * 280
        pen.rectangle((left, 0, left + 279, 321), fill=background)
        palette = [background]
        for position, color in enumerate(library.palette[1:], 1):
            code = XTERM[position]
            if not index % 2:
                palette.append(tuple(color[:3]))
            elif code >= 232:
                palette.append((8 + (code - 232) * 10,) * 3)
            else:
                palette.append(tuple(levels[(code - 16) // step % 6] for step in (36, 6, 1)))
        for row, line in enumerate(cells):
            for column, (key, foreground, back) in enumerate(line):
                for half, symbol in enumerate(("▀", "▄")):
                    across = left + 15 + 10 * column
                    top = 20 + 20 * row + 10 * half
                    pen.rectangle((across, top, across + 9, top + 9), palette[foreground if symbol == key else back])
        caption = "xterm-256" if index % 2 else "True color"
        pen.text((left + 140, 295), f"{caption}  ·  25 x 13", anchor="mm", fill=text, font_size=16)
    sheet.save(OUTPUT / "terminal.png")


def build():
    (OUTPUT / "front").mkdir(exist_ok=True, parents=True)
    _sizes()
    _adjacent()
    _gallery("directions.png", [Pose.standing(direction) for direction in DIRECTIONS])
    _gallery("expressions.png", [_expression(name) for name in akari.expressions])
    for name in ("walk_jump", "breathe_blink", "turn", "double_jump"):
        _synchronized(name)
    _showcase()
    _stories()
    data = {size: _library(size) for size in (25, 32, 50, 100)}
    _terminal()
    (OUTPUT / "data.js").write_text(
        "const libraries = " + json.dumps(data, separators=(",", ":")) + ";\n", encoding="utf-8"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int)
    args = parser.parse_args()
    if args.size is not None:
        layout(args.size)
        _library(args.size)
    else:
        build()
