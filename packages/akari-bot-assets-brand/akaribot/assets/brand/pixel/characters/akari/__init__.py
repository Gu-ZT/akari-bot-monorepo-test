from draw import PALETTE
from pixel_actor.layout import pixel
from pixel_actor.model import CharacterSpec, Frame

from .arms import expression_arms, use_expression_arms
from .costume import costume, direction, legs
from .features import EXPRESSIONS, FACE_DURATIONS, NO_BLINK_FACES, animate_face, front_face
from .front import front_body, front_hair, front_ponies
from .gestures import accents, behind_wall, book, gesture_pose
from .ink import Ink
from .stories import STORIES, stage_transition
from .views import CHIN_UP_DEGREES, head_layers


def _figure(grid, pose, *, pitch=-CHIN_UP_DEGREES, head_lift=1, left_margin=0):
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
    level = drop
    if pose.head in (1, 2, 6, 7):
        lift = grid.at(0, 1, 2)
        shift -= direction(pose.head) * (grid.at(1, 1, 2) + lift)
        level -= pixel(lift * head_lift)
        if pose.head in (2, 6):
            level = max(-grid.crown, level)
    offset = shift, level
    if pose.head:
        head, offset = head_layers(ink, grid, pose, offset, pitch, left_margin)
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
        ink.paste(head, offset, outline=True)
    else:
        front_hair(ink, grid, offset)
        front_face(ink, grid, pose.face, offset)
    if cuffs is not None:
        ink.paste(cuffs)
    if use_expression_arms(pose):
        expression_arms(ink, grid, pose, shoulder)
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


akari = CharacterSpec(
    PALETTE,
    EXPRESSIONS,
    _paint,
    animate_face=animate_face,
    face_durations=FACE_DURATIONS,
    no_blink_faces=NO_BLINK_FACES,
)
