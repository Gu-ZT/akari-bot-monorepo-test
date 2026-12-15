from .layout import layout
from .model import CharacterSpec, Frame, Pose


class Renderer:
    def __init__(self, character: CharacterSpec):
        self.character = character

    def render(self, pose: Pose, size: int) -> Frame:
        return self.character.paint(layout(size), pose)
