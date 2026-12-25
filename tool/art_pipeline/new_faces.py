"""Girls who have no painting of their own.

Each starts from a painted face, whose features are then reshaped and recoloured,
so she has her own look but the same brushwork. Points are pixels of
body_source.png, like in painted_hair.py. Scales of 1 leave a feature alone.
"""
import numpy as np
from PIL import Image

# Painted landmarks: left iris, right iris, mouth.
MARKS = dict(
    mia=((143.3, 92.5), (184.5, 90), (166, 121.5)), emma=((143, 94), (183, 92), (166, 122.5)),
    lily=((138, 90), (182.5, 87.5), (163.5, 121.5)), sofia=((142.5, 93.5), (185.5, 90), (166.5, 122)),
    ava=((140, 96), (181.5, 91.5), (164, 122)), eva=((142.5, 96.5), (182.5, 92.5), (165.5, 125)))

RECIPES = dict(
    zara=dict(base='sofia', skin='#A86E4B', iris='#5B3115', lip='#B0484F', brow='#1D1310', hair=('#0E0A0B', '#2A1D1B', '#4E3831', '#9A7F72'),
              eye=(1.06, 1.16), tilt=5, spacing=1.5, brow_lift=-1.5, brow_size=1.25, mouth=(1.06, 1.32), nose=1.22, jaw=1.03, chin=0),
    ruby=dict(base='emma', skin='#FFE3D2', iris='#4E9A5B', lip='#E0705F', brow='#9A4A22', hair=('#6E2411', '#B4481F', '#E07A3C', '#FFC58F'),
              eye=(1.10, 1.18), tilt=-5, spacing=.5, brow_lift=-2, brow_size=.95, mouth=(.86, .95), nose=.86, jaw=1.09, chin=-3, freckles=True),
    aria=dict(base='ava', skin='#DDA273', iris='#A9742B', lip='#C2525C', brow='#2C1A12', hair=('#24130D', '#4A2A1C', '#74462E', '#BC8E6C'),
              eye=(1.12, .84), tilt=8, spacing=0, brow_lift=.5, brow_size=1.3, mouth=(1.12, 1.18), nose=1.0, jaw=.93, chin=2.5, mole=(181, 116)),
    chloe=dict(base='mia', skin='#FFE6D9', iris='#4C8FD0', lip='#E58095', brow='#A58A6A', hair=('#A9845C', '#E3C89E', '#F8E8C8', '#FFFBF0'),
               eye=(.94, 1.10), tilt=-2, spacing=2.5, brow_lift=-3, brow_size=.8, mouth=(.80, 1.22), nose=.8, jaw=.95, chin=-1),
    nina=dict(base='sofia', skin='#F3C8A8', iris='#8463B8', lip='#C94F7C', brow='#7A3A52', hair=('#8C3557', '#D0658C', '#F29DB8', '#FFDDE6'),
              eye=(.90, .88), tilt=6, spacing=-1.5, brow_lift=1, brow_size=1.1, mouth=(1.16, .90), nose=1.1, jaw=1.06, chin=1, mole=(150, 113)),
)


def rgb(value):
    return np.array([int(value[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32) / 255


def base_of(character_id):
    recipe = RECIPES.get(character_id)
    return recipe['base'] if recipe else character_id


def _sample(data, x, y):
    h, w = data.shape[:2]
    x, y = np.clip(x, 0, w - 1.01), np.clip(y, 0, h - 1.01)
    x0, y0 = x.astype(np.int32), y.astype(np.int32)
    fx, fy = (x - x0)[..., None], (y - y0)[..., None]
    return ((data[y0, x0] * (1 - fx) + data[y0, x0 + 1] * fx) * (1 - fy) + (data[y0 + 1, x0] * (1 - fx) + data[y0 + 1, x0 + 1] * fx) * fy)


def _near(x, y, cx, cy, rx, ry, flat=.55):
    """1 inside the feature, easing to 0 at the edge of its surroundings."""
    d = np.sqrt(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2)
    t = np.clip((1 - d) / (1 - flat), 0, 1)
    return t * t * (3 - 2 * t)


def _smooth(value, low, high):
    t = np.clip((value - low) / (high - low), 0, 1)
    return t * t * (3 - 2 * t)


def _brow(mark):
    return mark[0], mark[1] - 17


def apply(character_id, colour, alpha, origin, scale, base_skin):
    """Returns the face's colour and alpha with one recipe applied."""
    recipe = RECIPES[character_id]
    marks = MARKS[recipe['base']]
    h, w = alpha.shape
    # Work on the head only.
    x0, y0 = int(origin[0] + 100 * scale), int(origin[1] + 25 * scale)
    x1, y1 = min(int(origin[0] + 232 * scale), w), min(int(origin[1] + 160 * scale), h)
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    nx, ny = (xx - origin[0]) / scale - .5, (yy - origin[1]) / scale - .5
    centre = marks[2][0]
    crop = np.dstack([colour, alpha])[y0:y1, x0:x1]
    out = _recolour(recipe, marks, crop[..., :3], nx, ny, base_skin)
    data = np.dstack([out * crop[..., 3:], crop[..., 3:]])

    # Where each finished pixel is read from: big shapes first, then features.
    sx, sy = nx.copy(), ny.copy()
    low = _smooth(ny, 100, 124)
    sx = centre + (sx - centre) / (1 + (recipe['jaw'] - 1) * low)
    sy = sy - recipe['chin'] * _smooth(ny, 122, 141)
    dx, dy = np.zeros_like(sx), np.zeros_like(sy)
    for side, mark in ((-1, marks[0]), (1, marks[1])):
        cx, cy = mark[0] + side * recipe['spacing'], mark[1]
        k = _near(sx, sy, cx, cy, 24, 14.5)
        a = np.radians(recipe['tilt']) * side
        rx, ry = sx - cx, sy - cy
        ux, uy = rx * np.cos(a) - ry * np.sin(a), rx * np.sin(a) + ry * np.cos(a)
        dx += k * (mark[0] + ux / recipe['eye'][0] - sx)
        dy += k * (mark[1] + uy / recipe['eye'][1] - sy)
        bx, by = _brow(mark)
        k = _near(sx, sy, bx, by + recipe['brow_lift'], 22, 8, .35) * (1 - k)
        dy += k * (by + (sy - by - recipe['brow_lift']) / recipe['brow_size'] - sy)
    mx, my = marks[2]
    k = _near(sx, sy, mx, my, 26, 11)
    dx += k * (mx + (sx - mx) / recipe['mouth'][0] - sx)
    dy += k * (my + (sy - my) / recipe['mouth'][1] - sy)
    k = _near(sx, sy, mx - 1, my - 12, 12, 7, .4) * (1 - k)
    dx += k * (mx - 1 + (sx - mx + 1) / recipe['nose'] - sx)
    warped = _sample(data, (sx + dx + .5) * scale + origin[0] - x0, (sy + dy + .5) * scale + origin[1] - y0)
    a = np.clip(warped[..., 3], 0, 1)
    face = np.clip(warped[..., :3] / np.maximum(a, 1e-3)[..., None], 0, 1)
    _marks_on_skin(recipe, face, nx, ny, centre, character_id)
    colour, alpha = colour.copy(), alpha.copy()
    colour[y0:y1, x0:x1], alpha[y0:y1, x0:x1] = face, a
    return colour, alpha


def _recolour(recipe, marks, face, nx, ny, base_skin):
    light = face.mean(axis=2)
    spread = face.max(axis=2) - face.min(axis=2)
    skin = rgb(recipe['skin'])
    out = face * (skin / base_skin)
    for side, mark in ((-1, marks[0]), (1, marks[1])):
        eye = _near(nx, ny, mark[0], mark[1], 14, 9, .7)
        white = eye * _smooth(light, .55, .72) * (1 - _smooth(spread, .10, .19))
        out = out * (1 - white[..., None]) + face * white[..., None]
        iris = _near(nx, ny, mark[0], mark[1] + .8, 7.6, 7.2, .8) * _smooth(light, .10, .24) * (1 - _smooth(light, .72, .85))
        iris = iris * (1 - white)
        tint = np.clip(rgb(recipe['iris']) * (light / .40)[..., None], 0, 1)
        out = out * (1 - iris[..., None]) + tint * iris[..., None]
        bx, by = _brow(mark)
        brow = _near(nx, ny, bx, by, 21, 5.5, .75) * _smooth(base_skin.mean() - light, .26, .5)
        out = out * (1 - brow[..., None]) + rgb(recipe['brow']) * brow[..., None]
    mx, my = marks[2]
    mouth = _near(nx, ny, mx, my, 15, 9, .8)
    teeth = mouth * _smooth(light, .72, .82) * (1 - _smooth(spread, .10, .19))
    out = out * (1 - teeth[..., None]) + face * teeth[..., None]
    rosy = (face[..., 0] - face[..., 1]) - (base_skin[0] - base_skin[1])
    lips = mouth * _smooth(rosy, .08, .2) * _smooth(light, .28, .42) * (1 - teeth)
    tint = np.clip(rgb(recipe['lip']) * (light / .62)[..., None], 0, 1)
    return np.clip(out * (1 - lips[..., None]) + tint * lips[..., None], 0, 1)


def _marks_on_skin(recipe, face, nx, ny, centre, seed):
    skin = rgb(recipe['skin'])
    if recipe.get('freckles'):
        rng = np.random.default_rng(sum(map(ord, seed)))
        for _ in range(34):
            side = rng.choice([-1, 1])
            fx, fy = centre + side * rng.uniform(3, 27), 107 + rng.normal(0, 3)
            size, strength = rng.uniform(.45, .85), rng.uniform(.3, .6)
            k = np.clip(1.4 - np.hypot(nx - fx, ny - fy) / size, 0, 1)[..., None] * strength
            face[:] = face * (1 - k) + skin * np.array([.80, .56, .44]) * k
    if recipe.get('mole'):
        k = np.clip(1.6 - np.hypot(nx - recipe['mole'][0], ny - recipe['mole'][1]) / .75, 0, 1)[..., None] * .85
        face[:] = face * (1 - k) + np.array([.25, .13, .10]) * k


def shades(character_id, axis):
    """Hair colours from darkest to lightest, spaced like Mia's painted ones."""
    stops = np.array([rgb(v) for v in RECIPES[character_id]['hair']])
    light = (axis - axis[0]) / (axis[-1] - axis[0])
    return np.stack([np.interp(light, [0, .4, .75, 1], stops[:, i]) for i in range(3)], axis=1).astype(np.float32)
