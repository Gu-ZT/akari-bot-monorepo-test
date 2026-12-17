import json
import zlib
from dataclasses import asdict, dataclass
from itertools import groupby
from math import ceil, sqrt
from pathlib import Path

from PIL import GifImagePlugin, Image, ImageChops

from .layout import pixel
from .model import Event, Frame


@dataclass(frozen=True)
class Sample:
    frame: Frame
    duration_ms: int
    events: tuple[Event, ...] = ()


@dataclass(frozen=True)
class Clip:
    samples: tuple[Sample, ...]
    entry: str = "front"
    exit: str = "front"
    loop: bool = False
    travel: tuple[int, int] = (0, 0)


def origin(frame):
    return tuple(pixel(value - pivot / 2) for value, pivot in zip(frame.offset, frame.pivot2))


def bounds(samples, visible=False):
    boxes = []
    for sample in samples:
        frame = sample.frame
        across, down = origin(frame)
        box = frame.image.getbbox() if visible else (0, 0, *frame.image.size)
        if box is None:
            continue
        left, top, right, bottom = box
        boxes.append((left + across, top + down, right + across, bottom + down))
    if not boxes:
        return 0, 0, 0, 0
    return tuple(fn(edge) for fn, edge in zip((min, min, max, max), zip(*boxes)))


def stage(frame, box):
    left, top, right, bottom = box
    image = Image.new("RGBA", (right - left, bottom - top))
    across, down = origin(frame)
    image.paste(frame.image, (across - left, down - top))
    return image


def animation(path, samples, square=False, plays=0):
    box = bounds(samples)
    if square:
        left, top, right, bottom = box
        size = max(right - left, bottom - top)
        left -= (size - (right - left)) // 2
        box = left, bottom - size, left + size, bottom
    images = [stage(sample.frame, box) for sample in samples]
    save_animation(path, images, [sample.duration_ms for sample in samples], plays)


def save_animation(path, images, durations, plays=0):
    images[0].save(
        path, format="PNG", save_all=True, append_images=images[1:], duration=durations, loop=plays, disposal=0, blend=0
    )


def webp_animation(path, samples, square=False, plays=0):
    box = bounds(samples)
    if square:
        left, top, right, bottom = box
        size = max(right - left, bottom - top)
        left -= (size - (right - left)) // 2
        box = left, bottom - size, left + size, bottom
    images = []
    durations = []
    for frame, repeated in groupby(samples, key=lambda sample: sample.frame):
        images.append(stage(frame, box))
        durations.append(sum(sample.duration_ms for sample in repeated))
    save_webp_animation(path, images, durations, plays)


def save_webp_animation(path, images, durations, plays=0):
    images[0].save(
        path,
        format="WEBP",
        save_all=True,
        append_images=images[1:],
        duration=durations,
        loop=plays,
        lossless=True,
        quality=75,
        method=4,
        minimize_size=False,
        background=(0, 0, 0, 0),
    )


def gif_animation(output, character, samples, *, loop=True):
    box = bounds(samples)
    left, top, right, bottom = box
    palette = Image.new("P", (right - left, bottom - top))
    transparent = len(character.palette)
    palette.putpalette(bytes.fromhex("".join(character.palette.values()) + "000000"))
    info = {"background": transparent, "transparency": transparent}
    if loop:
        info["loop"] = 0
    header, _ = GifImagePlugin.getheader(palette, info=info)
    output.writelines(header)
    for frame, repeated in groupby(samples, key=lambda sample: sample.frame):
        duration = sum(sample.duration_ms for sample in repeated)
        image = stage(frame, box)
        indexed = image.convert("RGB").quantize(palette=palette, dither=Image.Dither.NONE)
        indexed.paste(transparent, mask=ImageChops.invert(image.getchannel("A")))
        output.writelines(GifImagePlugin.getdata(indexed, duration=duration, transparency=transparent, disposal=2))
    output.write(b";")


def pack_library(character, clips, *, indexed=False):
    palette = ["00000000", *(value + "ff" for value in character.palette.values())]
    codes = {bytes.fromhex(value): index for index, value in enumerate(palette)}
    size = next(iter(clips.values())).samples[0].frame.image.width
    images = {}
    data = {
        "format_version": 1,
        "size": size,
        "palette": palette,
        "atlas": "atlas.png",
        "indices": "frames.idx.zlib",
        "clips": {},
    }
    for name, clip in clips.items():
        frames = []
        elapsed = 0
        for sample in clip.samples:
            frame = sample.frame
            if frame.overflow or frame.image.size != (size, size) or sample.duration_ms <= 0:
                raise ValueError((name, size, elapsed, frame.overflow))
            reference = images.setdefault(frame.image.tobytes(), len(images))
            item = {"image": reference, "pivot2": frame.pivot2, "offset": frame.offset}
            if frames and not sample.events and all(frames[-1][key] == value for key, value in item.items()):
                frames[-1]["duration_ms"] += sample.duration_ms
            else:
                frames.append(
                    dict(item, duration_ms=sample.duration_ms, events=[asdict(event) for event in sample.events])
                )
            elapsed += sample.duration_ms
        data["clips"][name] = {
            "entry": clip.entry,
            "travel": clip.travel,
            "exit": clip.exit,
            "duration_ms": elapsed,
            "loop": [0, elapsed] if clip.loop else None,
            "bounds": bounds(clip.samples, True),
            "stage": bounds(clip.samples),
            "frames": frames,
        }
    columns = ceil(sqrt(len(images)))
    atlas = Image.new("RGBA", (size * columns, size * ceil(len(images) / columns)))
    indices = bytearray()
    rectangles = []
    for raw, index in images.items():
        start = index % columns * size, index // columns * size
        atlas.paste(Image.frombytes("RGBA", (size, size), raw), start)
        rectangles.append((*start, size, size))
        if indexed:
            indices.extend(codes[raw[offset : offset + 4]] for offset in range(0, len(raw), 4))
    data["rectangles"] = rectangles
    return data, atlas, indices


def export_library(folder, character, clips):
    folder = Path(folder)
    folder.mkdir(exist_ok=True, parents=True)
    data, atlas, indices = pack_library(character, clips, indexed=True)
    atlas.save(folder / data["atlas"])
    (folder / data["indices"]).write_bytes(zlib.compress(indices, 9))
    (folder / "manifest.json").write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    return data
