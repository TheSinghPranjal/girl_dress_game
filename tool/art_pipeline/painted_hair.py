"""Hair and heads cut from the supplied paintings.

The crown, curtain bangs and long waves are Mia's painted pixels, and the bob is
Lily's. They are recoloured by matching shades against each character's own
painting. Lengths no painting shows (tails, braid, buns, curls, straight hair)
are drawn as glossy locks using those same painted shades.

Points named "native" are pixels of body_source.png; the rest are canvas pixels.
"""
import functools
import math
import os
import random

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import faces
import new_faces
import painted
from engine import CX, H, Layer, W, flip, resample, ribbon, spline

HERE = os.path.dirname(__file__)
SCALE = painted.SCALE
# Where the head crops sit in body_source.png.
HEAD_X, HEAD_Y = 370 - painted.SOURCE_X, 90 - painted.SOURCE_Y
CHIN_ROW = 140

# Inner edge of the painted bangs, from the parting outwards and down (native).
EDGE_LEFT = [(163, 48.5), (152, 49), (148, 51), (146, 55), (144.5, 60), (143, 64), (140, 70), (137, 75), (134, 80), (130, 85), (127, 89),
             (122, 94), (116, 97), (108, 101)]
EDGE_RIGHT = [(163, 48.5), (168, 48), (174, 49), (177, 52), (179, 56), (179.5, 62), (181.5, 68), (184, 72), (188, 75), (192, 79), (196, 84),
              (201, 88), (207, 91), (213, 94), (222, 98)]
EAR_LEFT = [(120, 101), (120.5, 98), (122, 95.5), (125, 95), (127, 98), (129, 103), (131, 110), (133, 115), (131, 116.5), (128, 114), (124, 111), (121.5, 106)]
EAR_RIGHT = [(200, 109), (201, 103), (202.5, 96), (204, 91), (207, 91), (210, 94), (210.5, 99), (209, 104), (206, 107), (202, 109.5)]
FACE = [(163, 48), (127, 89), (128, 97), (130, 107), (135, 118), (141, 125), (150, 132), (158, 138), (167, 141.5), (176, 138), (186, 131),
        (194, 122), (198, 112), (200, 103), (201, 88)]
# Painted hoops, removed so earrings stay a wardrobe choice.
HOOPS = [(130, 124.5, 10.5, 13), (203, 118.5, 9, 13)]
# First row of each eyebrow (left, right); hair above it is cleaned off the forehead.
BROW_TOP = dict(mia=(75, 71.5), emma=(76, 73), lily=(71.5, 68.5), sofia=(74, 71), ava=(75.5, 72), eva=(76.5, 74))
UPDO_EDGE = [(163, 8), (113, 24), (106, 40), (104.5, 56), (106, 70), (111, 82), (117, 91), (122, 97)]
# The painted neck, which the body plate leaves open under the chin.
NECK = [(153.5, 128), (183, 128), (183.5, 162), (152.5, 162)]


STYLES = {
    'long_straight': 'Long Straight',
    'long_wavy': 'Long Wavy',
    'high_ponytail': 'High Ponytail',
    'low_ponytail': 'Low Ponytail',
    'double_ponytail': 'Double Ponytail',
    'braided': 'Side Braid',
    'messy_bun': 'Messy Bun',
    'high_bun': 'High Bun',
    'short_bob': 'Short Bob',
    'shoulder_wavy': 'Shoulder Wavy',
    'half_up': 'Half-Up',
    'curly': 'Curly',
}


def to_canvas(points):
    x, y = painted.body_origin()
    return [(x + (px + .5) * SCALE, y + (py + .5) * SCALE) for px, py in points]


def _poly(points, size, blur=0.0, up=4):
    image = Image.new('L', (size[0] * up, size[1] * up), 0)
    ImageDraw.Draw(image).polygon([((x + .5) * up, (y + .5) * up) for x, y in points], fill=255)
    image = image.resize(size, Image.BOX)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    return np.asarray(image, dtype=np.float32) / 255


def _place(image, x, y, scale):
    """Resamples an array onto the canvas with its origin at x, y."""
    image = np.atleast_3d(image).astype(np.float32)
    bands = [np.asarray(Image.fromarray(image[..., i], 'F').transform((W, H), Image.AFFINE, (1 / scale, 0, -x / scale, 0, 1 / scale, -y / scale),
                                                                      Image.BICUBIC)) for i in range(image.shape[2])]
    return np.clip(np.dstack(bands), 0, 1)


def _place_photo(image, x, y, scale):
    """Like _place, but leaves white rather than black outside the picture."""
    return 1 - _place(1 - image, x, y, scale)


def _sharpen(rgb):
    image = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
    return np.asarray(image, dtype=np.float32) / 255


def _blur(mask, radius):
    image = Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(radius))
    return np.asarray(image, dtype=np.float32) / 255


def _spread(rgb, known, rounds=8):
    """Carries known colours outwards, so soft edges never pick up paper."""
    out, have = rgb * known[..., None], known.astype(np.float32)
    for _ in range(rounds):
        total, count = np.zeros_like(out), np.zeros_like(have)
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            total += np.roll(out, step, axis)
            count += np.roll(have, step, axis)
        new = (have == 0) & (count > 0)
        out[new] = total[new] / count[new][:, None]
        have[new] = 1
    return out


def _read(name):
    return np.asarray(Image.open(os.path.join(HERE, 'reference', name)).convert('RGB'), dtype=np.float32) / 255


def _head_shift(character_id):
    """Offset that lines a head crop up with body_source.png."""
    _, _, y, _ = faces.load_face(character_id)
    chin = (faces.CHIN_Y - y) / faces.SCALE
    centre = faces.face_centre('mia') + HEAD_X
    return centre - faces.face_centre(character_id), CHIN_ROW - chin


# ---- Heads -----------------------------------------------------------------

def _ellipse(shape, x, y, rx, ry):
    yy, xx = np.mgrid[:shape[0], :shape[1]]
    return ((xx - x) / rx) ** 2 + ((yy - y) / ry) ** 2 < 1


def skin_of(character_id):
    recipe = new_faces.RECIPES.get(character_id)
    return recipe['skin'] if recipe else faces.skin_of(character_id)


def stamp_head(layer, person):
    """Ears, a clean forehead, and the character's own painted features."""
    character_id = new_faces.base_of(person)
    x0, y0 = painted.body_origin()
    source = _read(character_id + '_head.png')
    dx, dy = _head_shift(character_id)
    skin = np.array([int(faces.skin_of(character_id)[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255
    mia_skin = np.array([int(faces.skin_of('mia')[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255

    master = _read('body_source.png')
    size = (master.shape[1], master.shape[0])
    # Shorter chins show more neck, so Mia's own jaw line is taken off it.
    neck = master.copy()
    neck[124:146, 150:187] = master[147, 150:187]
    for outline in (NECK, spline(EAR_LEFT, closed=True), spline(EAR_RIGHT, closed=True)):
        shape = _place(_poly(outline, size), x0, y0, SCALE)[..., 0]
        grown = shape if outline is NECK else np.clip(_blur(shape, 1.8) * 2.6, 0, 1)
        layer._over(0, 0, np.clip(_sharpen(_place(neck if outline is NECK else master, x0, y0, SCALE)) * new_faces.rgb(skin_of(person)) / mia_skin, 0, 1), grown)

    if character_id == 'eva':
        # Strands cross her left brow in the painting, so her clear right one is mirrored.
        h, w, _ = source.shape
        rows = np.clip(np.arange(h) - 4, 0, h - 1)
        cols = np.clip(np.rint(325 - 2 * dx - np.arange(w)).astype(int), 0, w - 1)
        patch = _blur(_ellipse((h, w), 139 - dx, 80 - dy, 16, 7.5).astype(np.float32), 1.2)[..., None]
        source = source * (1 - patch) + source[rows][:, cols] * patch
    # Forehead first, at native size: anything there that is not skin is hair.
    h, w, _ = source.shape
    yy, xx = np.mgrid[:h, :w].astype(np.float32)
    left, right = BROW_TOP[character_id]
    centre = faces.face_centre(character_id)
    brow = np.where(xx < centre, left, right) - dy
    # Lily's fringe hangs lower than her brows, in the space between them.
    gap = (149.5, 170.5) if character_id == 'lily' else (154, 168)
    above = yy < np.where((xx + dx > gap[0]) & (xx + dx < gap[1]), 82 - dy, brow)
    flesh = np.linalg.norm(source - skin, axis=2) < .13
    flesh &= ~painted._grow(~flesh, 3)
    dirty = above & ~flesh
    known = (above & flesh).astype(np.float32)
    weight = _blur(known, 7)[..., None] + .05
    soft = np.dstack([_blur(source[..., i] * known, 7) for i in range(3)]) + skin * .05
    soft = soft / weight
    clean = source.copy()
    feather = _blur(dirty.astype(np.float32), .7)[..., None] * above[..., None]
    clean = source * (1 - feather) + clean * feather
    clean[dirty] = soft[dirty]

    rgba, _, _, _ = faces.load_face(character_id)
    ratio = SCALE / faces.SCALE
    fx, fy = x0 + dx * SCALE, y0 + dy * SCALE
    face_alpha = _place(rgba[..., 3], fx, fy, ratio)[..., 0]
    # Above the cheeks follow the bangs, tucked slightly underneath them.
    opening = EDGE_LEFT[:11][::-1] + EDGE_RIGHT[1:12] + [(200, 104), (129, 104)]
    opening = [(x, y - 11) if y < 50 and 150 < x < 176 else (x, y) for x, y in opening]
    plate = _poly(opening, size)
    upper = _place(plate, x0, y0, SCALE)[..., 0]
    upper = np.clip(_blur(upper, 3) * 3, 0, 1)
    rows = np.arange(H, dtype=np.float32)[:, None]
    brow_row = y0 + 86 * SCALE
    low = np.clip((rows - brow_row) / 6, 0, 1)
    alpha = upper * (1 - low) + face_alpha * low
    colour = _sharpen(_place(clean, fx, fy, SCALE))
    # Soft shadow the bangs cast on the forehead.
    hair = crown()[1]
    shade = np.clip(_blur(np.roll(hair, 5, axis=0), 5) - .12, 0, 1)[..., None] * (1 - np.clip((rows - y0 - 60 * SCALE) / 40, 0, 1))[..., None]
    colour = colour * (1 - shade * np.array([.05, .3, .42], dtype=np.float32) * .8)
    colour = np.clip(colour, 0, 1)
    if person in new_faces.RECIPES:
        colour, alpha = new_faces.apply(person, colour, alpha, (x0, y0), SCALE, skin)
    layer._over(0, 0, colour, alpha)


# ---- Painted hair ----------------------------------------------------------

@functools.lru_cache(None)
def _mia_cut():
    """Mia's hair at native size: colour, soft alpha and the part above the bangs' edge."""
    image = _read('body_source.png')[:330]
    h, w, _ = image.shape
    light = image.mean(axis=2)
    size = (w, h)
    figure = painted.data()['figure'][:h].copy()
    face = _poly(FACE, size) > .5
    ears = (_poly(EAR_LEFT, size) + _poly(EAR_RIGHT, size)) > .4
    above = _poly(EDGE_LEFT[::-1] + EDGE_RIGHT[1:] + [(260, 98), (260, 0), (60, 0), (60, 101)], size)
    body = figure | ((face | ears) & (above < .5))
    # Brown to near-black; paper, skin and pink cloth are all lighter.
    dark = (light < .70) & (image[..., 0] - image[..., 2] > -.02) & ~body
    dark[:14] = False
    # Highlights are light but fully enclosed by hair.
    solid = faces._fill_holes(dark | body) & ~body & (dark | (light < .84))
    solid[:14] = False
    grown = np.zeros_like(solid)
    for part, count, _, _, _ in painted._parts(solid):
        # The arch and the hearts behind her are separate shapes further out.
        touches = part[:, 45:284].any() and np.nonzero(part.any(axis=1))[0].max() > 32
        if count > 14 and touches:
            grown |= part
    # Keep only what sits near the hair, not the hearts or the arch behind it.
    grown[:, :40] = False
    grown[:, 286:] = False
    alpha = np.where(grown, np.clip((.93 - light) / .3, 0, 1), 0)
    inner = painted._shrink(grown, 3)
    alpha[inner] = 1
    fringe = painted._grow(grown, 3) & ~grown & ~body
    alpha[fringe] = np.clip((.9 - light[fringe]) / .45, 0, 1)
    alpha[:14] = 0

    colour = _spread(image, grown & (light < .8), 10)
    for x, y, rx, ry in HOOPS:
        # Cover each hoop with the hair painted just below it.
        patch = _blur(_ellipse((h, w), x, y, rx + 2, ry + 2).astype(np.float32), 1.2)
        patch *= ~body
        moved = np.roll(colour, -(int(2 * ry) + 3), axis=0) * .88
        colour = colour * (1 - patch[..., None]) + moved * patch[..., None]
        alpha = np.maximum(alpha, (patch > .4).astype(np.float32))

    # Continue the hair behind the head, neck and shoulders.
    behind = body.copy()
    behind[232:] = False
    spans = np.zeros_like(behind)
    for y in range(20, 232):
        xs = np.nonzero(grown[y])[0]
        if len(xs):
            spans[y, xs.min():xs.max() + 1] = True
    behind &= spans
    near = _spread(colour, (alpha > .9) & (light < .6), 6)
    under = np.array([.27, .15, .09], dtype=np.float32)
    colour[behind] = np.where(near[behind].sum(axis=1, keepdims=True) > 0, near[behind] * .5 + under * .5, under)
    alpha[behind] = 1
    return colour, alpha, above


@functools.lru_cache(None)
def lengths():
    """All of Mia's painted hair, as the layer behind the body."""
    colour, alpha, _ = _mia_cut()
    x, y = painted.body_origin()
    return _sharpen(_place(colour, x, y, SCALE)), _blur(_place(alpha, x, y, SCALE)[..., 0], .8)


@functools.lru_cache(None)
def crown():
    """The painted crown and curtain bangs, as the layer in front of the face."""
    image = _read('body_source.png')[:330]
    colour, alpha, _ = _mia_cut()
    x, y = painted.body_origin()
    light = _place_photo(image.mean(axis=2), x, y, SCALE)[..., 0]
    edge = to_canvas(spline(EDGE_LEFT)[::-1] + spline(EDGE_RIGHT)[1:] + [(300, 98), (300, 0), (40, 0), (40, 101)])
    big = Image.new('L', (W * 2, H * 2), 0)
    ImageDraw.Draw(big).polygon([(a * 2, b * 2) for a, b in edge], fill=255)
    region = _blur(np.asarray(big.resize((W, H), Image.LANCZOS), dtype=np.float32) / 255, .7)
    # Fine strands lying on the forehead just inside the edge.
    rows = np.arange(H, dtype=np.float32)[:, None]
    cols = np.arange(W, dtype=np.float32)[None, :]
    left_x, right_x = x + 150 * SCALE, x + 178 * SCALE
    strands = np.clip((.70 - light) / .3, 0, 1)
    strands = strands * np.where(cols < CX, rows < y + 75 * SCALE, rows < y + 71 * SCALE) * ((cols < left_x) | (cols > right_x) | (rows < y + 52 * SCALE))
    near = np.clip(_blur(region, 9) * 4, 0, 1)
    strands = strands * near * (rows > y + 45 * SCALE) * (np.abs(cols - CX) < 80)
    full = _blur(_place(alpha, x, y, SCALE)[..., 0], .8)
    out = np.maximum(region * full, strands * (region < 1))
    # Outside the bangs the lengths behind carry on, so end softly.
    out = out * np.clip((y + 102 * SCALE - rows) / 14, 0, 1)
    rgb = _sharpen(_place(_spread(image, image.mean(axis=2) < .5, 1) * 0 + colour, x, y, SCALE))
    raw = _sharpen(_place_photo(image, x, y, SCALE))
    inside = np.clip(1 - region, 0, 1)[..., None]
    rgb = rgb * (1 - inside) + np.minimum(raw, [.55, .33, .22]) * inside
    return rgb, out


def _onto(character_id, image):
    """Places a head crop on the canvas, lined up with the shared face."""
    x, y = painted.body_origin()
    dx, dy = _head_shift(character_id)
    place = _place_photo if image.ndim == 3 else _place
    return place(image, x + dx * SCALE, y + dy * SCALE, SCALE)


def _mask(points):
    big = Image.new('L', (W * 2, H * 2), 0)
    ImageDraw.Draw(big).polygon([(a * 2, b * 2) for a, b in points], fill=255)
    return np.asarray(big.resize((W, H), Image.LANCZOS), dtype=np.float32) / 255


@functools.lru_cache(None)
def bob():
    """Lily's painted bob as ((rgb, alpha) behind, (rgb, alpha) in front)."""
    image = _read('lily_head.png')
    light = image.mean(axis=2)
    spread = image.max(axis=2) - image.min(axis=2)
    dx, dy = _head_shift('lily')
    size = (image.shape[1], image.shape[0])

    def local(points):
        return [(x - dx, y - dy) for x, y in points]

    dark = (light < .62) & (spread < .16)
    yy = np.mgrid[:size[1], :size[0]][0]
    dark &= (yy > 9) & (yy < 164)
    dark &= _poly(local([(148, 146), (188, 146), (194, 190), (142, 190)]), size) < .3
    inside = faces._fill_holes(dark) & (light < .97)
    face = _poly(local(FACE), size) > .5
    ears = (_poly(local(EAR_LEFT), size) + _poly(local(EAR_RIGHT), size)) > .3
    above = _poly(local(EDGE_LEFT[::-1] + EDGE_RIGHT[1:] + [(260, 98), (260, 0), (60, 0), (60, 101)]), size) > .5
    # Clips, hoops and ears become plain hair. The neck is hidden by the body.
    skinny = _poly(local([(150, 132), (186, 132), (190, 166), (146, 166)]), size) > .5
    skinny &= yy + dy < 150
    foreign = painted._grow(inside & (spread > .09) & (light > .22), 7) & inside
    head = painted._grow(face | ears, 7)
    cover = (inside | head | skinny) & (yy < 160)
    unknown = (foreign | (head & ~dark & ~above) | ((face | ears) & ~above) | (skinny & ~dark)) & cover
    known = dark & ~unknown
    clean = painted._diffuse(image, unknown, known | unknown, rounds=300)
    solid = known | unknown
    alpha = np.where(solid, 1, 0).astype(np.float32)
    rim = painted._grow(solid, 3) & ~solid
    alpha[rim] = np.clip((.92 - light[rim]) / .5, 0, 1)
    # Under the clips, use the same spot from the other side of her parting.
    centre = int(round(faces.face_centre('lily')))
    across = np.clip(2 * centre - np.arange(size[0]), 0, size[0] - 1)
    swap = _blur(_poly([(127, 50), (150, 44), (161, 58), (159, 76), (132, 76)], size), 1.5)[..., None]
    clean = clean * (1 - swap) + clean[:, across] * swap
    colour = _spread(clean, known & (light < .5) | unknown, 6)
    back = (_sharpen(_onto('lily', colour)), _blur(_onto('lily', alpha)[..., 0], .8))

    # Fringe strands are matted against the forehead by how dark they are.
    x, y = painted.body_origin()
    raw = _onto('lily', image)
    region = _blur(_mask(to_canvas(spline(EDGE_LEFT)[::-1] + spline(EDGE_RIGHT)[1:] + [(300, 98), (300, 0), (40, 0), (40, 101)])), .7)
    rows = np.arange(H, dtype=np.float32)[:, None]
    cols = np.arange(W, dtype=np.float32)[None, :]
    strands = np.clip((.74 - raw.mean(axis=2)) / .42, 0, 1)
    strands *= np.clip((np.where(cols < CX, y + 72 * SCALE, y + 69 * SCALE) - rows) / 14, 0, 1)
    skin_near = _blur(np.clip((raw[..., 0] - raw[..., 2] - .1) * 8, 0, 1) * (rows > y + 38 * SCALE), 6)
    solid_front = np.where(skin_near > .12, np.clip((.74 - raw.mean(axis=2)) / .42, 0, 1), back[1])
    clips = _onto('lily', foreign.astype(np.float32))[..., 0]
    solid_front = np.maximum(solid_front, np.clip(clips * 2, 0, 1) * (np.abs(cols - CX) > 70))
    front_alpha = np.maximum(region * solid_front, strands) * np.clip((y + 102 * SCALE - rows) / 14, 0, 1)
    ink = np.minimum(raw, [.24, .22, .23])
    front_rgb = np.where((skin_near > .12)[..., None] & (clips < .1)[..., None], ink, back[0])
    return back, (front_rgb.astype(np.float32), front_alpha.astype(np.float32))


@functools.lru_cache(None)
def curls():
    """Sofia's painted curls. Her clear side is mirrored and given a curly outline."""
    raw = _onto('sofia', _read('sofia_head.png'))
    half = W // 2
    raw[:, :half] = raw[:, half:][:, ::-1]
    light = raw.mean(axis=2)
    hair = np.clip((.80 - light) / .3, 0, 1)
    solid = faces._fill_holes(hair[::2, ::2] > .5).repeat(2, axis=0).repeat(2, axis=1)
    x, y = painted.body_origin()
    # Her painting is cropped at the sides and below, so those edges are drawn as waves.
    edge = [(0, 0), (228, 0), (228, 190)]
    edge += [(222 + 9 * math.sin(k / 15) - max(k - 200, 0) * .5, 200 + k) for k in range(0, 262, 4)]
    tips = [(math.sin(k / 3.2) * 10, k) for k in range(0, 181, 4)]
    edge += [(edge[-1][0] - k, 474 + dy) for dy, k in tips] + [(0, 474)]
    shape = _mask([(CX + a, b) for a, b in edge] + [(CX - a, b) for a, b in edge[::-1]])
    whole = shape.copy()
    # Her sunglasses sit where the crown layer goes, so nothing is taken there.
    shape *= 1 - _blur(_mask(_at((-160, 0), (160, 0), (146, 98), (114, 124), (-114, 124), (-146, 98))), 4)
    shape[:46] = 0
    for side in (1, -1):
        shape *= 1 - _blur(_ellipse((H, W), CX + side * 124, 118, 17, 15).astype(np.float32), 3)
    # Behind her head and neck, plain shaded hair stands in for skin.
    core = _mask(_at((-104, 110), (104, 110), (150, 300), (150, 420), (-150, 420), (-150, 300)))
    skinlike = np.clip((light - .52) / .12, 0, 1) * _blur(_mask(_at((-104, 110), (104, 110), (100, 300), (56, 320), (66, 400), (170, 400), (170, 520), (-170, 520),
                                                                      (-170, 400), (-66, 400), (-56, 320), (-100, 300))), 2)
    # Everything her painted neck and shoulders touch is hidden by the body anyway.
    figure = painted._grow(painted.data()['figure'], 7).astype(np.float32)
    skinlike = np.maximum(skinlike, np.clip(_place(figure, x, y, SCALE)[..., 0], 0, 1))
    dark = np.array([.30, .16, .09], dtype=np.float32)
    rgb = raw * (1 - skinlike[..., None]) + dark * skinlike[..., None]
    for side in (1, -1):
        patch = _blur(_ellipse((H, W), CX + side * 96, 276, 31, 40).astype(np.float32), 3)[..., None]
        rgb = rgb * (1 - patch) + np.roll(raw, -84, axis=0) * .8 * patch
    alpha = np.maximum(hair * (light < .95), _blur(solid.astype(np.float32), .8) * (light < .78))
    # Grey is what is left of her sunglasses' frame; stray specks go too.
    grey = _blur(((raw[..., 0] - raw[..., 2] < .09) & (light > .25) & (light < .9)).astype(np.float32), 2)
    alpha *= np.where(np.arange(H)[:, None] < 150, np.clip(1 - grey * 4, 0, 1), 1)
    alpha = np.maximum(alpha, core) * shape
    coarse = alpha[::4, ::4] > .2
    kept = np.zeros_like(coarse)
    for part, count, _, _, _ in painted._parts(coarse):
        if count > 150:
            kept |= part
    alpha *= _blur(painted._grow(kept, 3).repeat(4, axis=0).repeat(4, axis=1).astype(np.float32), 1.5)
    ink = np.clip((.95 - _blur(whole, 2.4)) / .4, 0, 1)[..., None] * .85
    return (rgb * (1 - ink) + np.array([.13, .07, .05]) * ink).astype(np.float32), alpha.astype(np.float32)


# ---- Recolouring -----------------------------------------------------------

SAMPLES = [[(112, 60), (134, 46), (138, 60), (130, 76), (108, 90)], [(190, 48), (212, 62), (218, 84), (204, 82), (190, 66)],
           [(100, 104), (116, 104), (116, 160), (96, 160)], [(214, 104), (230, 104), (234, 160), (216, 160)]]
STEPS = 48


@functools.lru_cache(None)
def shades(character_id):
    """Painted hair colours from darkest to lightest."""
    if character_id in new_faces.RECIPES:
        return new_faces.shades(character_id, shades('mia').mean(axis=1))
    image = _read(character_id + '_head.png')
    dx, dy = _head_shift(character_id)
    h, w, _ = image.shape
    pick = np.zeros((h, w), dtype=bool)
    # Eva's far side has pale paint patches, so it is not sampled.
    for poly in SAMPLES[:3] if character_id == 'eva' else SAMPLES:
        pick |= _poly([(x - dx, y - dy) for x, y in poly], (w, h)) > .9
    r, b = image[..., 0], image[..., 2]
    pick &= (b - r < .06) & (image.mean(axis=2) < .93)
    pixels = image[pick]
    if character_id in ('lily', 'ava'):
        # Skip the pink and gold clips in black hair.
        pixels = pixels[(pixels.max(axis=1) - pixels.min(axis=1)) < .14]
    light = pixels.mean(axis=1)
    pixels = pixels[np.argsort(light)]
    chunks = np.array_split(pixels, STEPS)
    ramp = np.array([c.mean(axis=0) for c in chunks])
    kernel = np.array([1, 2, 3, 2, 1]) / 9
    padded = np.pad(ramp, ((2, 2), (0, 0)), mode='edge')
    return np.stack([np.convolve(padded[:, i], kernel, mode='valid') for i in range(3)], axis=1).astype(np.float32)


def recolour(rgb, source, target):
    if source == target:
        return rgb
    a, b = shades(source), shades(target)
    light, axis = rgb.mean(axis=2), a.mean(axis=1)
    out = np.dstack([np.interp(light, axis, b[:, i]) for i in range(3)])
    # Beyond the sampled range keep the painted ink lines and highlights.
    low = np.clip(light / max(axis[0], 1e-3), 0, 1)[..., None]
    high = np.clip((light - axis[-1]) / (1 - axis[-1]), 0, 1)[..., None]
    out = out * low + np.array([.10, .06, .05]) * (1 - low)
    return (out + (1 - out) * high * .8).astype(np.float32)


# ---- Drawn lengths ---------------------------------------------------------

class Canvas:
    """Collects painted pieces and glossy locks in Mia's colours."""

    def __init__(self):
        self.rgb = np.zeros((H, W, 3), dtype=np.float32)
        self.alpha = np.zeros((H, W), dtype=np.float32)

    def over(self, rgb, alpha, x=0, y=0):
        h, w = alpha.shape
        a = alpha[..., None]
        self.rgb[y:y + h, x:x + w] = rgb * a + self.rgb[y:y + h, x:x + w] * (1 - a)
        self.alpha[y:y + h, x:x + w] = alpha + self.alpha[y:y + h, x:x + w] * (1 - alpha)

    def lock(self, line, widths, rng, tone=.5, shine=(.3,), ink=2.2):
        """One tapered lock: ink outline, strands along its length, bands of shine."""
        line = spline(line) if len(line) < 8 else line
        count = max(int(sum(math.dist(line[i], line[i + 1]) for i in range(len(line) - 1)) / 1.2), 12)
        line = np.array(resample(line, count), dtype=np.float32)
        half = np.interp(np.linspace(0, 1, count), np.linspace(0, 1, len(widths)), widths)
        tangent = np.gradient(line, axis=0)
        tangent /= np.maximum(np.linalg.norm(tangent, axis=1, keepdims=True), 1e-4)
        normal = np.stack([-tangent[:, 1], tangent[:, 0]], axis=1)
        pad = int(half.max() + 6)
        x0, y0 = np.maximum(np.floor(line.min(axis=0)).astype(int) - pad, 0)
        x1, y1 = np.minimum(np.ceil(line.max(axis=0)).astype(int) + pad, (W, H))
        if x1 <= x0 or y1 <= y0:
            return
        best = np.full((y1 - y0, x1 - x0), 1e9, dtype=np.float32)
        across, along = np.zeros_like(best), np.zeros_like(best)
        for i in range(count):
            cx, cy = line[i]
            reach = int(half[i] + 5)
            ax, bx = max(int(cx) - reach, x0), min(int(cx) + reach + 1, x1)
            ay, by = max(int(cy) - reach, y0), min(int(cy) + reach + 1, y1)
            if bx <= ax or by <= ay:
                continue
            yy, xx = np.mgrid[ay:by, ax:bx].astype(np.float32)
            rx, ry = xx - cx, yy - cy
            distance = np.hypot(rx, ry)
            view = (slice(ay - y0, by - y0), slice(ax - x0, bx - x0))
            closer = distance < best[view]
            side = rx * normal[i, 0] + ry * normal[i, 1]
            best[view][closer] = distance[closer]
            across[view][closer] = side[closer]
            along[view][closer] = i / (count - 1)
        width = np.interp(along, np.linspace(0, 1, count), half)
        gap = width - best
        alpha = np.clip(gap + .5, 0, 1)
        u = np.clip(across / np.maximum(width, 1), -1, 1)
        value = tone - .42 * np.abs(u + .15) ** 2 + .08 * np.sin(along * 7 + tone * 20)
        for _ in range(5):
            centre, thin = rng.uniform(-.8, .8), rng.uniform(.05, .12)
            value += rng.uniform(-.2, .13) * np.exp(-((u - centre) / thin) ** 2) * np.maximum(np.sin(np.clip(along * 1.15, 0, 1) * math.pi), 0) ** .5
        for spot in shine:
            jag = .025 * np.sin(u * 17 + spot * 40)
            value += .5 * np.exp(-((along - spot + jag) / .055) ** 2) * np.clip(1 - np.abs(u + .1) * 1.15, 0, 1)
        ramp = shades('mia')
        at = np.clip(value, 0, 1) * (STEPS - 1)
        rgb = np.dstack([np.interp(at, np.arange(STEPS), ramp[:, i]) for i in range(3)])
        line_mix = np.clip((ink - gap) / 1.2, 0, 1)[..., None] * .85
        rgb = rgb * (1 - line_mix) + np.array([.13, .07, .05]) * line_mix
        self.over(rgb.astype(np.float32), alpha, x0, y0)

    def tie(self, x, y, rx, ry):
        layer = Layer('tie')
        ring = [(x + math.cos(k / 24 * 6.283) * rx, y + math.sin(k / 24 * 6.283) * ry) for k in range(24)]
        layer.fill([ring], '#F09AB2', shade=.25, edge=.08, line=.9, volume=5)
        self.ties = getattr(self, 'ties', []) + [layer]


def _side(points, side):
    return points if side > 0 else flip(points)


def _wave(points, amp, period, phase, start=0):
    line = resample(spline(points), 90)
    out = []
    for x, y in line:
        k = min(max((y - start) / 120, 0), 1)
        out.append((x + amp * k * math.sin((y - start) / period * 6.283 + phase), y))
    return out


def _at(*dxy):
    return [(CX + dx, y) for dx, y in dxy]


def _fall(canvas, rng, count, end, width):
    """Long straight locks from under the bangs down past the shoulders."""
    for side in (1, -1):
        for i in sorted(range(count), key=lambda k: (k % 3 == 1, k)):
            u = i / (count - 1)
            root, tip = 48 + 104 * u, 66 + 112 * u + rng.uniform(-6, 6)
            sway = rng.uniform(4, 9)
            ey = end - 46 * u ** 2 + rng.uniform(-22, 16)
            line = spline(_at((root * .8, 196), (root + 2, 280), (root + 22 * u + sway, 440), (tip + 4, 610), (tip - 10, ey)))
            w = width * rng.uniform(.65, 1.25)
            canvas.lock(_side(line, side), [w * .8, w, w * 1.05, w, w * .6, 1.2], rng, tone=.2 + .42 * u + rng.uniform(-.06, .14),
                        shine=(.2 + rng.uniform(-.01, .01), .56 + .03 * math.sin(u * 5)), ink=1.7)


def _scalp(canvas, reach=106, bottom=300):
    """Dark hair behind the face and neck."""
    layer = Layer('scalp')
    shape = _at((0, 60), (82, 90), (reach, 170), (reach + 2, 240), (reach - 14, bottom - 20), (40, bottom))
    layer.fill([spline(shape) + flip(spline(shape))[::-1]], '#44260F', shade=.1, edge=0, bleed=.02, line=.6, volume=20, side=0)
    image = layer.to_image()
    data = np.asarray(image, dtype=np.float32) / 255
    canvas.over(data[..., :3], data[..., 3])


@functools.lru_cache(None)
def _updo_crown():
    """The crown with its bangs tucked behind the ears instead of flowing down."""
    rgb, alpha = crown()
    left = spline(UPDO_EDGE)
    right = spline([(163, 8), (206, 18), (215, 36), (218.5, 54), (218, 68), (215.5, 79), (211, 87), (206, 92)])
    outline = to_canvas(left + [(163, 97)] + right[::-1])
    big = Image.new('L', (W * 2, H * 2), 0)
    ImageDraw.Draw(big).polygon([(x * 2, y * 2) for x, y in outline], fill=255)
    keep = _blur(np.asarray(big.resize((W, H), Image.LANCZOS), dtype=np.float32) / 255, .7)
    depth = _blur(keep, 2.2)
    # Ink where the new edge crosses hair; the painting has its own elsewhere.
    line = np.clip((.86 - depth) / .3, 0, 1)[..., None]
    return rgb * (1 - line * .85) + np.array([.13, .07, .05], dtype=np.float32) * line * .85, alpha * keep


@functools.lru_cache(None)
def _soft_crown():
    """The crown without its outer ink and wisps, for laying over drawn hair."""
    rgb, alpha = crown()
    left = [(163, 2), (108, 2), (109, 30), (106, 44), (103, 58), (100, 70), (94, 82), (84, 92), (72, 104), (72, 112), (163, 112)]
    keep = np.maximum(_mask(to_canvas(left)), _mask(to_canvas([(322 - x if x < 163 else x, y) for x, y in left])))
    return rgb, alpha * _blur(keep, 2.5)


def _crown_on(front, updo=True):
    front.over(*(_updo_crown() if updo else crown()))


def long_wavy(back, front, rng):
    back.over(*lengths())
    _crown_on(front, False)


def _squeezed(end_scale, narrow, knee=120):
    """Mia's painted lengths, shortened below the ears."""
    rgb, alpha = lengths()
    start = painted.body_origin()[1] + knee * SCALE
    rows = np.arange(H, dtype=np.float32)
    t = np.maximum(rows - start, 0)
    # Ease into the shorter scale so waves stay smooth.
    source = np.where(rows < start, rows, start + t / end_scale - (1 / end_scale - 1) * 60 * (1 - np.exp(-t / 60)))
    pull = 1 + (1 / narrow - 1) * np.clip(t / 120, 0, 1)
    yy = np.repeat(np.clip(source, 0, H - 2)[:, None], W, axis=1)
    xx = np.clip(CX + (np.arange(W)[None, :] - CX) * pull[:, None], 0, W - 2)
    data = np.dstack([rgb * alpha[..., None], alpha])
    y0, x0 = yy.astype(int), xx.astype(int)
    fy, fx = (yy - y0)[..., None], (xx - x0)[..., None]
    out = (data[y0, x0] * (1 - fx) + data[y0, x0 + 1] * fx) * (1 - fy) + (data[y0 + 1, x0] * (1 - fx) + data[y0 + 1, x0 + 1] * fx) * fy
    a = out[..., 3]
    return (out[..., :3] / np.maximum(a, 1e-3)[..., None]).astype(np.float32), a.astype(np.float32)


def shoulder_wavy(back, front, rng):
    back.over(*_squeezed(.42, .96, 176))
    _crown_on(front, False)


def long_straight(back, front, rng):
    _scalp(back, bottom=420)
    _fall(back, rng, 11, 760, 19)
    front.over(*_soft_crown())


def short_bob(back, front, rng):
    behind, ahead = bob()
    _scalp(back, 98, 330)
    back.over(recolour(behind[0], 'lily', 'mia'), behind[1])
    front.over(recolour(ahead[0], 'lily', 'mia'), ahead[1])


def curly(back, front, rng):
    rgb, alpha = curls()
    back.over(recolour(rgb, 'sofia', 'mia'), alpha)
    front.over(*_soft_crown())


def _tail(canvas, rng, points, width, amp, period, spread=1.0, phase=0.0):
    base = _wave(points, amp, period, phase, points[0][1])
    n = len(base)
    for offset, tone in ((-1, .2), (1, .3), (-.5, .46), (.62, .56), (.05, .7)):
        line = [(x + offset * width * spread * math.sin(min(k / n * 1.5, 1) * math.pi * .5) * (1 - .55 * k / n), y) for k, (x, y) in enumerate(base)]
        cut = int(n * rng.uniform(.88, 1))
        canvas.lock(line[:cut], [width * .4, width * .8, width * .85, width * .7, width * .45, 1.2], rng, tone=tone,
                    shine=(rng.uniform(.18, .26), rng.uniform(.55, .65)))


def high_ponytail(back, front, rng):
    _nape(back, rng)
    _tail(back, rng, _at((10, 52), (92, 40), (150, 130), (172, 330), (160, 640)), 32, 13, 210)
    _crown_on(front)
    front.tie(CX + 34, 48, 17, 13)


def low_ponytail(back, front, rng):
    _nape(back, rng)
    _gather(back, rng, 1, (98, 320))
    _crown_on(front)
    _tail(front, rng, _at((98, 318), (128, 380), (134, 500), (118, 700)), 22, 9, 170)
    front.tie(CX + 100, 326, 14, 12)


def double_ponytail(back, front, rng):
    _nape(back, rng)
    for side in (1, -1):
        _gather(back, rng, side, (112, 296))
    _crown_on(front)
    for side in (1, -1):
        _tail(front, rng, _side(_at((112, 292), (152, 350), (162, 480), (146, 650)), side), 21, 9, 160, phase=0 if side > 0 else math.pi)
        front.tie(CX + side * 114, 298, 14, 12)


def braided(back, front, rng):
    _nape(back, rng)
    _gather(back, rng, 1, (98, 320))
    _crown_on(front)
    path = resample(spline(_at((94, 316), (124, 390), (128, 520), (112, 690))), 17)
    end = path[-1]
    _tail(front, rng, [end, (end[0] - 3, end[1] + 36), (end[0] - 8, end[1] + 84)], 11, 2, 120)
    for i, (x, y) in enumerate(path):
        s = 1 if i % 2 else -1
        w = 25 - i * .55
        front.lock([(x + s * w * .95, y - 22), (x + s * w * .55, y + 4), (x - s * w * .35, y + 24)], [3, w * .56, w * .6, 3], rng,
                   tone=rng.uniform(.46, .64), shine=(.42,))
    front.tie(end[0], end[1] + 14, 11, 9)


def _bun(canvas, rng, y, r, loose):
    ring = 9 if loose else 7
    canvas.lock([(CX - r * .5, y), (CX + r * .5, y)], [r * .8, r * .85, r * .8], rng, tone=.3, shine=())
    for i in range(ring):
        a = i / ring * 6.283 + .4
        size = r * (rng.uniform(.75, 1.02) if loose else .82)
        arc = [(CX + math.cos(a + k * .32) * size * (1.08 - k * .1), y + math.sin(a + k * .32) * size * (.88 - k * .08)) for k in range(6)]
        canvas.lock(arc, [3, r * .3, r * .36, r * .28, 3], rng, tone=rng.uniform(.42, .66), shine=(.45,))
    canvas.lock([(CX - r * .36, y + r * .1), (CX - r * .04, y - r * .3), (CX + r * .34, y + r * .08), (CX + r * .02, y + r * .3)],
                [3, r * .26, r * .28, 3], rng, tone=.6, shine=(.45,))


def _nape(back, rng, target=(44, 318)):
    """Hair combed from the temples, behind the ears, towards a tie."""
    _scalp(back, 98, target[1] + 14)
    for side in (1, -1):
        for i in range(5):
            line = spline(_at((70 + i * 6.5, 150), (74 + i * 6.5, 226), (62 + i * 7, 290), (target[0] - 24 + i * 6, target[1])))
            back.lock(_side(line, side), [9, 11, 10, 5], rng, tone=.26 + i * .06, shine=(.62,), ink=1.5)


def _gather(back, rng, side, tie):
    """Hair pulled from behind the ear into a tie."""
    for i in range(4):
        line = spline(_at((84 + i * 5, 190), (94 + i * 5, 240), (tie[0] - 9 + i * 4, tie[1] - 26), tie))
        back.lock(_side(line, side), [8, 11, 9, 5], rng, tone=.3 + i * .08, shine=(.55,), ink=1.5)


def _wisps(front, rng):
    for side in (1, -1):
        for start, end in (((101, 214), (112, 338)), ((108, 206), (124, 306))):
            line = _at(start, (start[0] + 10, start[1] + 50), (end[0] - 8, end[1] - 34), end)
            front.lock(_side(spline(line), side), [1, 2.6, 2.4, 1], rng, tone=.4, shine=(), ink=.7)


def high_bun(back, front, rng):
    _nape(back, rng)
    _bun(back, rng, 34, 42, False)
    _crown_on(front)


def messy_bun(back, front, rng):
    _nape(back, rng)
    _bun(back, rng, 36, 46, True)
    _crown_on(front)
    _wisps(front, rng)


def half_up(back, front, rng):
    back.over(*lengths())
    _crown_on(front, False)
    _bun(front, rng, 40, 27, False)


def eva_waves(back, front, rng):
    """The painted waves, worn a little longer."""
    back.over(*_squeezed(1.14, 1.0, 190))
    _crown_on(front, False)


DRAWERS = dict(eva_waves=eva_waves, long_straight=long_straight, long_wavy=long_wavy, high_ponytail=high_ponytail, low_ponytail=low_ponytail,
               double_ponytail=double_ponytail, braided=braided, messy_bun=messy_bun, high_bun=high_bun, short_bob=short_bob,
               shoulder_wavy=shoulder_wavy, half_up=half_up, curly=curly)


@functools.lru_cache(1)
def _style(style):
    back, front = Canvas(), Canvas()
    DRAWERS[style](back, front, random.Random('painted-' + style))
    return back, front


def hair_layers(style, character_id):
    """(back, front) layers of a hairstyle in one character's colours."""
    out = []
    for canvas, name in zip(_style(style), ('back', 'front')):
        layer = Layer(name)
        rgb = canvas.rgb / np.maximum(canvas.alpha, 1e-3)[..., None]
        layer.rgb = recolour(np.clip(rgb, 0, 1), 'mia', character_id) * canvas.alpha[..., None]
        layer.alpha = canvas.alpha.copy()
        for tie in getattr(canvas, 'ties', []):
            layer.stamp(tie)
        out.append(layer)
    return out
