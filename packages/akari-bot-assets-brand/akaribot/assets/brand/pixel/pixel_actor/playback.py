import json
import zlib
from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate
from pathlib import Path


@dataclass(frozen=True)
class IndexedFrame:
    pixels: bytes
    pivot2: tuple[int, int]
    offset: tuple[int, int]
    next_ms: int | None
    reference: int


class Library:
    def __init__(self, folder):
        folder = Path(folder)
        data = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        if data["format_version"] != 1:
            raise ValueError(data["format_version"])
        self.size = data["size"]
        self.palette = tuple(bytes.fromhex(value) for value in data["palette"])
        self.clips = data["clips"]
        self.pixels = zlib.decompress((folder / data["indices"]).read_bytes())
        if len(self.pixels) != len(data["rectangles"]) * self.size**2 or max(self.pixels) >= len(self.palette):
            raise ValueError("indices")
        self.ends = {
            name: tuple(accumulate(item["duration_ms"] for item in clip["frames"])) for name, clip in self.clips.items()
        }

    def at(self, name, time_ms):
        if time_ms < 0:
            raise ValueError(time_ms)
        clip = self.clips[name]
        duration = clip["duration_ms"]
        local = time_ms % duration if clip["loop"] else min(time_ms, duration - 1)
        index = bisect_right(self.ends[name], local)
        item = clip["frames"][index]
        length = self.size**2
        start = length * item["image"]
        deadline = time_ms - local + self.ends[name][index] if clip["loop"] or time_ms < duration else None
        return IndexedFrame(
            self.pixels[start : start + length], tuple(item["pivot2"]), tuple(item["offset"]), deadline, item["image"]
        )


class Player:
    def __init__(self, library, name="idle"):
        self.library = library
        self.name = name
        self.pending = []
        self.start = 0
        self.time_ms = -1
        self.origin = (0, 0)

    def queue(self, name):
        previous = self.pending[-1] if self.pending else self.name
        if self.library.clips[previous]["exit"] != self.library.clips[name]["entry"]:
            raise ValueError((previous, name))
        self.pending.append(name)

    def advance_to(self, time_ms):
        if time_ms < self.time_ms or time_ms < 0:
            raise ValueError(time_ms)
        events = []
        while True:
            clip = self.library.clips[self.name]
            end = self.start + clip["duration_ms"]
            for item in clip["frames"]:
                for event in item["events"]:
                    moment = self.start + event["time_ms"]
                    if self.time_ms < moment <= time_ms:
                        events.append(dict(event, time_ms=moment))
            if time_ms < end or not (self.pending or clip["loop"]):
                break
            self.origin = tuple(value + delta for value, delta in zip(self.origin, clip["travel"]))
            self.start = max(end, self.time_ms) if not clip["loop"] else end
            if self.pending:
                self.name = self.pending.pop(0)
        self.time_ms = time_ms
        frame = self.library.at(self.name, time_ms - self.start)
        deadline = None if frame.next_ms is None else frame.next_ms + self.start
        offset = tuple(value + delta for value, delta in zip(self.origin, frame.offset))
        return IndexedFrame(frame.pixels, frame.pivot2, offset, deadline, frame.reference), tuple(events)
