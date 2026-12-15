from PIL import Image, ImageDraw

from draw import COLORS
from pixel_actor.layout import pixel


RGB = {color: key for key, color in reversed(tuple(COLORS.items()))}
RGBA = [(*COLORS[chr(code)], 255) if chr(code) in COLORS else (0, 0, 0, 0) for code in range(256)]
PAD = 12


class Ink:
    def __init__(self, size):
        self.size = size
        self.image = Image.new("L", (size + 2 * PAD,) * 2)
        self.draw = ImageDraw.Draw(self.image)

    def line(self, key, *points, width=1):
        self.draw.line([(pixel(col) + PAD, pixel(row) + PAD) for col, row in points], ord(key), width)

    def fill(self, key, *points):
        self.draw.polygon([(pixel(col) + PAD, pixel(row) + PAD) for col, row in points], ord(key))

    def span(self, key, start, end, row):
        if end >= start:
            self.draw.line((start + PAD, row + PAD, end + PAD, row + PAD), ord(key))

    def edge(self, row, sign):
        left, _, right, _ = self.image.crop((PAD, row + PAD, self.size + PAD, row + PAD + 1)).getbbox()
        return right - 1 if sign > 0 else left

    def stamp(self, left, top, pattern):
        for index, row in enumerate(pattern):
            for column, key in enumerate(row):
                if key != ".":
                    self.draw.point((left + column + PAD, top + index + PAD), ord(key))

    def paste(self, layer, offset=(0, 0), outline=False):
        mask = layer.image.point([0] + [255] * 255)
        if outline:
            for delta, rise in ((0, -1), (-1, 0), (1, 0), (0, 1)):
                self.image.paste(ord("#"), (offset[0] + delta, offset[1] + rise), mask)
        self.image.paste(layer.image, offset, mask)

    def finish(self):
        mask = self.image.point([0] + [255] * 255)
        bounds = (PAD, PAD, PAD + self.size, PAD + self.size)
        output = self.image.crop(bounds)
        mask.paste(0, bounds)
        image = Image.new("RGBA", output.size)
        image.putdata([RGBA[code] for code in output.tobytes()])
        return image, mask.histogram()[255]
