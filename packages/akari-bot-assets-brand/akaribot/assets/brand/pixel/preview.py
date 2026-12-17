import argparse
import json
from base64 import b64encode
from dataclasses import asdict
from functools import lru_cache
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from io import BytesIO
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from PIL import Image

from characters.akari import akari
from characters.akari.scenes import SCENES, preview_scene
from pixel_actor.export import animation, gif_animation, pack_library
from pixel_actor.layout import layout, pixel
from pixel_actor.model import DIRECTIONS, Pose
from pixel_actor.render import Renderer


ROOT = Path(__file__).parent / "review"
ICON = Path(__file__).parent / "akari_50.png"
_RENDERER = Renderer(akari)


@lru_cache(maxsize=32)
def _cached_preview_scene(name, face, seed):
    return preview_scene(name, face, seed)


@lru_cache(maxsize=8)
def _cached_timeline(name, face, seed):
    scene, markers = _cached_preview_scene(name, face, seed)
    poses = []
    events = []
    for pose, _, emitted in scene.poses():
        poses.append(pose)
        events.extend(emitted)
    return scene, markers, tuple(poses), tuple(events)


def _json(data):
    return "application/json", json.dumps(data, separators=(",", ":")).encode()


def _png_url(image):
    output = BytesIO()
    image.save(output, format="PNG", compress_level=2)
    return "data:image/png;base64," + b64encode(output.getvalue()).decode("ascii")


def _frame(name, face, seed, size, time_ms):
    scene, markers = _cached_preview_scene(name, face, seed)
    if not 0 <= time_ms < scene.duration:
        raise ValueError(time_ms)
    if time_ms % 40 == 0:
        _, _, poses, all_events = _cached_timeline(name, face, seed)
        pose = poses[time_ms // 40]
        recent_events = [asdict(event) for event in all_events if time_ms - 180 < event.time_ms <= time_ms]
    else:
        pose, _, events = next(scene.poses(start_ms=time_ms))
        recent_events = [asdict(event) for event in events if event.time_ms > time_ms - 180]
    sizes = tuple(dict.fromkeys((size, 25, 50, 100)))
    strip = Image.new("RGBA", (sum(sizes), max(sizes)))
    samples = {}
    left = 0
    for number in sizes:
        frame = _RENDERER.render(pose, number)
        strip.paste(frame.image, (left, 0))
        samples[number] = {
            "rect": (left, 0, number, number),
            "offset": frame.offset,
            "travel_x": pixel(pose.position * number),
            "ground": frame.pivot2[1] // 2,
        }
        left += number
    return _json(
        {
            "size": size,
            "time_ms": time_ms,
            "duration_ms": scene.duration,
            "markers": markers,
            "events": recent_events,
            "samples": samples,
            "atlas": _png_url(strip),
        }
    )


def render_request(path, params):
    if path == "/api/catalog":
        return _json({"clips": [*SCENES, "random"], "faces": list(akari.expressions), "step_ms": 40})
    size = int(params.get("size", "50"))
    layout(size)
    output = BytesIO()
    if path == "/api/angles.png":
        angles = [params["direction"]] if "direction" in params else DIRECTIONS
        strip = Image.new("RGBA", (size * len(angles), size))
        for index, direction in enumerate(angles):
            strip.paste(_RENDERER.render(Pose.standing(direction), size).image, (size * index, 0))
        strip.save(output, format="PNG")
        return "image/png", output.getvalue()
    name = params.get("clip", "read")
    face = params.get("face", "auto")
    seed = int(params.get("seed", "0"))
    if name != "random" and name not in SCENES:
        raise ValueError(name)
    if face != "auto" and (name == "random" or face not in akari.expressions):
        raise ValueError(face)
    if not 0 <= seed <= 2**32 - 1:
        raise ValueError(seed)
    if path == "/api/frame":
        return _frame(name, face, seed, size, int(params.get("time_ms", "0")))
    scene, markers = _cached_preview_scene(name, face, seed)
    clip = scene.clip(size)
    one_shot = "empty" in (clip.entry, clip.exit)
    if path == "/api/animation.gif":
        gif_animation(output, akari, clip.samples, loop=not one_shot)
        return "image/gif", output.getvalue()
    if path == "/api/animation.apng":
        animation(output, clip.samples, plays=1 if one_shot else 0)
        return "image/apng", output.getvalue()
    data, atlas, _ = pack_library(akari, {name: clip})
    return _json(
        {
            "size": size,
            "seed": seed,
            "markers": markers,
            "rectangles": data["rectangles"],
            "clip": data["clips"][name],
            "atlas": _png_url(atlas),
        }
    )


class PreviewHandler(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    disable_nagle_algorithm = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def log_request(self, code="-", size="-"):
        if code != 200 or not self.path.startswith("/api/frame?"):
            super().log_request(code, size)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store" if self.path.startswith("/api/") else "no-cache")
        super().end_headers()

    def _send_bytes(self, content_type, data):
        try:
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        except (BrokenPipeError, ConnectionResetError):
            return

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/icon.png":
            self._send_bytes("image/png", ICON.read_bytes())
            return
        if not url.path.startswith("/api/"):
            return super().do_GET()
        if url.path not in (
            "/api/catalog",
            "/api/frame",
            "/api/frames",
            "/api/angles.png",
            "/api/animation.apng",
            "/api/animation.gif",
        ):
            self.send_error(404)
            return
        try:
            params = {key: values[0] for key, values in parse_qs(url.query, keep_blank_values=True).items()}
            content_type, data = render_request(url.path, params)
        except ValueError:
            self.send_error(400, "Invalid preview parameters")
            return
        self._send_bytes(content_type, data)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), PreviewHandler) as server:
        print(f"http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
