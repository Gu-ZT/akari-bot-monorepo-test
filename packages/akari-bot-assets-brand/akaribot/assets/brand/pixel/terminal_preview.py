import argparse
from pathlib import Path

from pixel_actor.playback import Library
from pixel_actor.terminal import ansi_preview


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--size", type=int, default=25)
    parser.add_argument("--light", action="store_true")
    parser.add_argument("--256", dest="indexed", action="store_true")
    args = parser.parse_args()
    resources = Library(Path(__file__).parent / "review" / str(args.size))
    print(ansi_preview(resources, args.light, args.indexed))
