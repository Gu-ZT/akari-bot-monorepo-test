from draw import PALETTE
from pixel_actor.layout import pixel
from pixel_actor.model import CharacterSpec, Frame

from .costume import costume, direction, legs
from .features import EXPRESSIONS, front_face
from .front import front_body, front_hair, front_ponies
from .gestures import accents, behind_wall, book, gesture_pose
from .ink import Ink
from .stories import STORIES, stage_transition
from .views import hair_roots, head


def _figure(grid, pose):
    size = grid.size
    ink = Ink(size)
    if pose.gesture:
        pose = gesture_pose(pose)
    body = (pose.crouch * 0.038 - pose.bob * 0.02) * size
    waist = pixel(body * 0.75)
    hem = pixel(body * 0.52 + pose.hem_swing * size * 0.011)
    shoulder = pixel(body - pose.breath * max(1, size * 0.02))
    drop = max(-grid.crown, pixel(body - pose.inhale * min(1, size * 0.02) - pose.face.lift * size * 0.018))
    shift = pixel(pose.face.lean * size * 0.021)
    if pose.head in (1, 7):
        shift -= direction(pose.head) * grid.at(1, 1, 2)
    elif pose.head in (2, 6):
        shift -= direction(pose.head) * grid.at(1, 1, 3)
    offset = shift, drop
    if pose.head:
        hair_roots(ink, grid, pose, offset)
    else:
        front_ponies(ink, grid, pose, offset)
    if not pose.feet:
        soles = tuple((column, grid.ground) for column in grid.pair(grid.at(10, 22, 44), 1))
    else:
        soles = legs(ink, grid, pose)
    cuffs = None
    if not pose.feet or not pose.skirt:
        cuffs = front_body(ink, grid, pose, shoulder, waist, hem, drop)
    if pose.skirt:
        costume(ink, grid, pose, shoulder, waist, hem)
    if pose.head:
        head(ink, grid, pose, offset)
    else:
        front_hair(ink, grid, offset)
        front_face(ink, grid, pose.face, offset)
    if cuffs is not None:
        ink.paste(cuffs)
    if pose.gesture == "read":
        book(ink, grid, pose, shoulder)
    if pose.gesture != "peek" and pose.head in (0, 1, 2, 6, 7):
        accents(ink, grid, pose)
    image, overflow = ink.finish()
    if pose.gesture == "peek":
        image = behind_wall(image, grid, pose)
    return image, overflow, soles


def _paint(grid, pose):
    size = grid.size
    across, down = pixel(pose.position * size), -pixel(pose.height * size)
    if pose.gesture in STORIES:
        image, overflow, soles, (shift, drop) = STORIES[pose.gesture](grid, pose, _figure)
        across += shift
        down += drop
    else:
        image, overflow, soles = _figure(grid, pose)
        if pose.gesture in ("vanish", "appear"):
            stage_transition(grid, pose, image)
            soles = ()
    return Frame(image, (grid.axis2, grid.ground * 2), (across, down), overflow, soles)


akari = CharacterSpec(PALETTE, EXPRESSIONS, _paint)
