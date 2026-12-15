from dataclasses import dataclass
from functools import cache
from math import floor


def pixel(value: float) -> int:
    return floor(value + 0.5)


def interpolate(size, small, medium, large):
    if size <= 50:
        return small + (medium - small) * (size - 25) / 25
    return medium + (large - medium) * (size - 50) / 50


@dataclass(frozen=True)
class Layout:
    size: int
    eye: int
    eye_width: int
    eye_top: int
    eye_bottom: int
    crown: int
    chin: int
    waist: int
    hem: int
    ground: int

    @property
    def axis2(self):
        return self.size - 1

    def pair(self, start, width):
        return start, self.size - start - width

    def at(self, small, medium, large):
        return pixel(interpolate(self.size, small, medium, large))

    def center_width(self, small, medium, large):
        return self.size - 2 * pixel((self.size - interpolate(self.size, small, medium, large)) / 2)

    @property
    def rows(self):
        return self.crown, self.eye_top, self.eye_bottom, self.chin, self.waist, self.hem, self.ground


@cache
def layout(size: int) -> Layout:
    if type(size) is not int or not 25 <= size <= 100:
        raise ValueError(size)
    width = pixel(interpolate(size, 2, 6, 11))
    distance = interpolate(size, 5, 10, 21)
    eye = pixel((size - width - distance) / 2)
    if size > 25:
        previous = layout(size - 1)
        eye = max(previous.eye, min(eye, previous.eye + previous.eye_width + 1 - width))
    anchors = ((9, 20, 40), (10, 24, 49), (0, 1, 3), (13, 29, 58), (16, 34, 68), (21, 42, 84), (24, 49, 98))
    return Layout(size, eye, width, *(pixel(interpolate(size, *values)) for values in anchors))


def project(value, source, target):
    for index in range(1, len(source)):
        if value <= source[index] or index == len(source) - 1:
            ratio = (value - source[index - 1]) / (source[index] - source[index - 1])
            return target[index - 1] + (target[index] - target[index - 1]) * ratio
