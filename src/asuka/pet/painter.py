import math
import os
from typing import Dict, List, Tuple

import moderngl
import numpy as np
from PIL import Image

from asuka import ROOT
from asuka.pet import motion

Part = Tuple[int, int, np.ndarray]

ART_DIR = os.path.join(ROOT, 'assets', 'pet')
SHADER_DIR = os.path.dirname(os.path.abspath(__file__))
# The drawing is this wide and tall, everything below is in its pixels
ART = 1024
# What the window shows of it, with room around it for her hair and hops
VIEW_LEFT, VIEW_TOP, VIEW_WIDTH, VIEW_HEIGHT = -40, -110, 1124, 1134
ATLAS = 2048
# Space around each layer, the smaller mipmaps would mix neighbours without it
GAP = 16
GRID = 14
MASK = 128
PIVOT = (532.0, 372.0)
FACE = (motion.FACE_X, 245.0)
EYES = {'left': (449.0, 254.0), 'right': (559.0, 226.0)}
BROWS = {'left': (434.0, 202.0), 'right': (552.0, 174.0)}
MOUTH = (515.0, 298.0)
# Her face leans a little in the drawing
FACE_LEAN = -0.21
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

STILL = (0.0, 0.0, 0.0, 0.0)
ON_FACE = (1.0, 12.0, 0.0, 0.0)
# Back to front: follows her head, shifts when she turns, swings like hair, hangs from
LAYERS = {
    'back_hair': (1.0, -9.0, 0.9, 260.0),
    'neck': (0.12, 0.0, 0.0, 0.0),
    'shoulders': STILL,
    'pleated_skirt': STILL,
    'hoodie_body': STILL,
    'sailor_collar': STILL,
    'left_sleeve_hand': STILL,
    'right_sleeve_hand': STILL,
    'hoodie_drawstrings': (0.0, 0.0, 0.25, 480.0),
    'chest_bow_ribbon': (0.0, 0.0, 0.2, 520.0),
    'face_ears': (1.0, 4.0, 0.0, 0.0),
    'blush': ON_FACE,
    'mouth_interior_tongue': ON_FACE,
    'upper_lip_line': ON_FACE,
    'mouth_smile': ON_FACE,
    'mouth_smirk': ON_FACE,
    'mouth_pout': ON_FACE,
    'mouth_wobble': ON_FACE,
    'left_eye': ON_FACE,
    'right_eye': ON_FACE,
    'left_lid': ON_FACE,
    'right_lid': ON_FACE,
    'left_joy': ON_FACE,
    'right_joy': ON_FACE,
    'left_eyebrow': ON_FACE,
    'right_eyebrow': ON_FACE,
    'left_side_hair': (1.0, 8.0, 1.0, 200.0),
    'right_side_hair': (1.0, 2.0, 1.0, 200.0),
    'front_bangs': (1.0, 16.0, 0.35, 90.0),
    'braided_side_lock': (1.0, 5.0, 0.0, 0.0),
    'hair_ribbon': (1.0, 5.0, 0.8, 160.0),
    'star_hair_clip': (1.0, 6.0, 0.0, 0.0),
    'zzz': STILL,
    'muted': STILL,
}
NAMES = list(LAYERS)


def _shader(name: str) -> str:
    with open(os.path.join(SHADER_DIR, name), encoding='utf-8') as file:
        return file.read().replace('LAYERS', str(len(NAMES)))


def _premultiplied(image: Image.Image) -> np.ndarray:
    pixels = np.asarray(image).astype(np.uint16)
    pixels[..., :3] = (pixels[..., :3] * pixels[..., 3:] + 127) // 255
    return pixels.astype(np.uint8)


def _load() -> Tuple[Dict[str, Part], np.ndarray]:
    parts = {}
    mask = np.zeros((MASK, MASK), dtype=np.uint8)
    for name in NAMES:
        with Image.open(os.path.join(ART_DIR, f'{name}.png')) as image:
            left, top, right, bottom = image.getbbox()
            parts[name] = left, top, _premultiplied(image.crop((left, top, right, bottom)))
            if name not in ('zzz', 'muted'):
                mask = np.maximum(mask, np.asarray(image.getchannel('A').resize((MASK, MASK), Image.BOX)))
    return parts, mask > 60


# Puts all layers in one texture, tall ones first, in rows from left to right
def _pack(parts: Dict[str, Part]) -> Tuple[np.ndarray, Dict[str, Tuple[int, int]]]:
    atlas = np.zeros((ATLAS, ATLAS, 4), dtype=np.uint8)
    places = {}
    x = y = GAP
    row = 0
    for name, (_, _, pixels) in sorted(parts.items(), key=lambda part: -part[1][2].shape[0]):
        height, width = pixels.shape[:2]
        if x + width + GAP > ATLAS:
            x, y, row = GAP, y + row + GAP, 0
        atlas[y:y + height, x:x + width] = pixels
        places[name] = x, y
        x += width + GAP
        row = max(row, height)
    return atlas, places


def _mesh(parts: Dict[str, Part], places: Dict[str, Tuple[int, int]]) -> Tuple[np.ndarray, np.ndarray]:
    steps = np.linspace(0, 1, GRID + 1)
    grid = np.stack(np.meshgrid(steps, steps), axis=-1).reshape(-1, 2)
    corners = (np.arange(GRID) + np.arange(GRID)[:, None] * (GRID + 1)).reshape(-1, 1)
    triangles = (corners + [0, 1, GRID + 1, 1, GRID + 2, GRID + 1]).reshape(-1)
    vertices, indices = [], []
    for index, name in enumerate(NAMES):
        left, top, pixels = parts[name]
        size = np.array(pixels.shape[1::-1])
        place = grid * size + (left, top)
        eye = np.full_like(place, 9.0)
        if name in ('left_eye', 'right_eye'):
            eye = (place - EYES[name.split('_')[0]]) / (27.0, 29.0)
        vertices.append(np.hstack((place, (grid * size + places[name]) / ATLAS, np.tile(LAYERS[name], (len(grid), 1)),
                                   eye, np.full((len(grid), 1), index))))
        indices.append(triangles + len(grid) * index)
    return np.vstack(vertices).astype('f4'), np.concatenate(indices).astype('i4')


# Stretches, turns and shifts a layer around a point, along her leaning face
def _bend(center: Tuple[float, float], wide: float = 1.0, tall: float = 1.0, angle: float = 0.0,
          down: float = 0.0) -> Tuple[float, ...]:
    c, s = math.cos(FACE_LEAN), math.sin(FACE_LEAN)
    turned_c, turned_s = math.cos(FACE_LEAN + math.radians(angle)), math.sin(FACE_LEAN + math.radians(angle))
    xx, xy = turned_c * wide * c + turned_s * tall * s, turned_c * wide * s - turned_s * tall * c
    yx, yy = turned_s * wide * c - turned_c * tall * s, turned_s * wide * s + turned_c * tall * c
    x, y = center
    # OpenGL reads it column by column
    return xx, yx, xy, yy, x - xx * x - xy * y - s * down, y - yx * x - yy * y + c * down


class Painter:
    def __init__(self, context: moderngl.Context):
        self.context = context
        parts, self.mask = _load()
        atlas, places = _pack(parts)
        self.texture = context.texture((ATLAS, ATLAS), 4, atlas.tobytes())
        self.texture.build_mipmaps(max_level=3)
        self.texture.filter = moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR
        self.program = context.program(vertex_shader=_shader('pet.vert'), fragment_shader=_shader('pet.frag'))
        vertices, indices = _mesh(parts, places)
        self.mesh = context.vertex_array(
            self.program, [(context.buffer(vertices.tobytes()), '2f 2f 4f 2f 1f', 'place', 'uv', 'kind', 'eye', 'layer')],
            index_buffer=context.buffer(indices.tobytes()))
        context.enable(moderngl.BLEND)
        context.blend_func = moderngl.ONE, moderngl.ONE_MINUS_SRC_ALPHA
        self.program['view'] = VIEW_LEFT, VIEW_TOP, VIEW_WIDTH, VIEW_HEIGHT
        self.program['pivot'] = PIVOT
        self.program['face'] = FACE

    def draw(self, body: motion.Motion) -> None:
        values = body.values
        program = self.program
        moves, alphas = self._layers(body)
        program['moves'].write(np.array(moves, dtype='f4').tobytes())
        program['alphas'].write(np.array(alphas, dtype='f4').tobytes())
        program['turn'] = values['turn'], values['nod']
        program['pose'] = (math.radians(values['tilt']), math.radians(values['lean'] + values['swing']),
                           body.chest, values['squash'])
        program['hair'] = values['hair'], 6.0 * values['energy'], body.mind.time * 1.3 % math.tau
        program['height'] = body.height
        program['gaze'] = values['gaze_x'] * 4.5 / ATLAS, values['gaze_y'] * 3.0 / ATLAS
        self.context.clear(0.0, 0.0, 0.0, 0.0)
        self.texture.use()
        self.mesh.render()

    def _layers(self, body: motion.Motion) -> Tuple[List[Tuple[float, ...]], List[float]]:
        moves = dict.fromkeys(NAMES, IDENTITY)
        alphas = dict.fromkeys(NAMES, 1.0)
        self._eyes(body, moves, alphas)
        self._mouth(body, moves, alphas)
        self._signs(body, moves, alphas)
        alphas['blush'] = max(0.0, min(1.0, body.values['blush']))
        return list(moves.values()), list(alphas.values())

    def _eyes(self, body: motion.Motion, moves: Dict, alphas: Dict) -> None:
        joy = body.values['joy']
        laughing = joy > 0.5 and body.values['eyes'] > 0.3
        # Squints on the way to laughing eyes and back
        eyes = max(0.0, body.values['eyes'] * (1 - 1.5 * max(0.0, min(0.5, joy))))
        shut = eyes < 0.22 and not laughing
        for side, sign in (('left', 1), ('right', -1)):
            x, y = EYES[side]
            # Closes towards the lower lid
            moves[f'{side}_eye'] = _bend((x, y + 12), 1 + (1 - min(eyes, 1.0)) * 0.06, eyes)
            alphas[f'{side}_eye'] = float(not laughing and not shut)
            alphas[f'{side}_lid'] = float(shut)
            alphas[f'{side}_joy'] = float(laughing)
            down, angle = body.brow(sign)
            moves[f'{side}_eyebrow'] = _bend(BROWS[side], angle=angle, down=down)

    def _mouth(self, body: motion.Motion, moves: Dict, alphas: Dict) -> None:
        is_open = body.mouth > 0.1
        for name in ('mouth_interior_tongue', 'upper_lip_line'):
            moves[name] = _bend(MOUTH, 0.72 + 0.3 * body.mouth, 0.25 + 0.9 * body.mouth)
            alphas[name] = float(is_open)
        for shape, shown in body.lips.items():
            alphas[f'mouth_{shape}'] = 0.0 if is_open else shown

    def _signs(self, body: motion.Motion, moves: Dict, alphas: Dict) -> None:
        alphas['muted'] = float(body.mind.state == 'muted')
        # Drifts up and fades, then starts over
        rise = body.mind.time * 0.35 % 1
        size = 0.5 + 0.7 * rise
        alphas['zzz'] = math.sin(rise * math.pi) if body.mind.sleeping else 0.0
        moves['zzz'] = size, 0.0, 0.0, size, 735 * (1 - size) + 30 * rise, 120 * (1 - size) + 60 - 130 * rise
