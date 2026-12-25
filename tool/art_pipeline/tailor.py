"""Fits clothes to the painted body.

fit.py places jewellery, bags and hats. Clothes need more care: trouser legs
follow each painted leg, skirts hang evenly from the hips, sleeves follow the
shoulders, and no skin shows at a seam. Every character shares one body, so a
garment that fits here fits everyone.
"""
import functools

import numpy as np
from PIL import Image, ImageFilter

import fit
import painted
from engine import CX as CENTRE, H, W

CX = int(CENTRE)
SCRIPT_WAIST = 834
WAIST = 690
HIP = 1000
# Where sleeves are looked for: a point on each upper arm.
ARM_Y, ARM_X = 440, 150
SHOULDER_TOP, ARMPIT = 372, 560
MAX_DISTANCE = 60


@functools.lru_cache(None)
def body():
    """(script silhouette, painted silhouette) as boolean canvases."""
    import body as script_body  # Imported here: it shares this module's engine.
    m = script_body.figure_mask()
    script = np.zeros((H, W), dtype=bool)
    arr = m.arr > .5
    script[m.y:m.y + arr.shape[0], m.x:m.x + arr.shape[1]] = arr
    d = painted.data()
    return script, painted.to_canvas(d['plate'], d['figure'])[1] > .5


def _leg_edges(mask, crotch, side, hanging=True):
    """Inner and outer edge of one leg, as smooth distances from the centre."""
    half = mask[:, CX:] if side > 0 else mask[:, CX - 1::-1]
    rows, inner, outer = [], [], []
    for y in range(crotch + 24, 1990):
        runs = [run for run in fit._row_runs(half[y]) if run[1] - run[0] > 30]
        if runs:
            rows.append(y)
            inner.append(runs[0][0])
            outer.append(runs[0][1])
    every = np.arange(H)
    inner = np.interp(every, [0, crotch] + rows, [2, 3] + inner)
    outer = np.interp(every, rows, outer)
    if not hanging:
        return fit._smooth(inner, 41), fit._smooth(outer, 41)
    # Cloth hangs from the hip to the calf rather than following every bend.
    ankle = 1800
    hull = [crotch]
    for y in range(crotch + 1, ankle):
        while len(hull) > 1 and (outer[hull[-1]] - outer[hull[-2]]) * (y - hull[-1]) <= (outer[y] - outer[hull[-1]]) * (hull[-1] - hull[-2]):
            hull.pop()
        hull.append(y)
    outer = np.interp(every, hull, outer[hull])
    return fit._smooth(inner, 61), fit._smooth(outer, 151)


@functools.lru_cache(None)
def _map(cut):
    """Canvas position every finished pixel is read from."""
    script, target = body()
    chin = fit.painted_chin()
    origin = painted.body_origin()[1]

    def row(n):
        return origin + n * painted.SCALE

    shoulder, crotch = int(row(fit.SHOULDER_ROW)), int(row(painted.CROTCH))
    script_armpit, _ = fit._landmarks(script, fit.SCRIPT_ARMPIT_FROM, fit.SCRIPT_CROTCH)
    armpit, _ = fit._landmarks(target, shoulder, crotch)
    source = [0, fit.SCRIPT_CHIN, fit.SCRIPT_SHOULDER, SCRIPT_WAIST, fit.SCRIPT_CROTCH, fit.SCRIPT_KNEE, fit.SCRIPT_ANKLE, fit.SCRIPT_SOLE, H + 200]
    wanted = [chin - fit.SCRIPT_CHIN * fit.HEAD_RATIO, chin, shoulder, WAIST, crotch, row(fit.KNEE_ROW), row(fit.ANKLE_ROW), row(painted.SOLE_ROW)]
    wanted.append(wanted[-1] + 200 + H - fit.SCRIPT_SOLE)
    y_of = np.interp(np.arange(H), wanted, source)
    xs = np.arange(W, dtype=np.float32)
    src_x = np.zeros((H, W), dtype=np.float32)
    for side in (1, -1):
        sk = fit._knots(script, script_armpit, fit.SCRIPT_CROTCH, fit.SCRIPT_SHOULDER, fit.SCRIPT_CHIN, fit.SCRIPT_WRIST, 1.0, side)
        tk = fit._knots(target, armpit, crotch, shoulder, chin, int(row(fit.WRIST_ROW)), fit.HEAD_RATIO, side)
        hanging = cut == 'trousers'
        script_leg = _leg_edges(script, fit.SCRIPT_CROTCH, side, hanging)
        leg = _leg_edges(target, crotch, side, hanging)
        # The painted feet stand left of centre, so shoes divide between them.
        middle = CX - 45 if cut == 'shoes' else CX
        cols = xs >= middle if side > 0 else xs < middle
        distance = (xs[cols] - CX) * side
        hip_source = int(np.interp(HIP, wanted, source))
        ratio = tk[HIP][0] / sk[hip_source][0]
        for y in range(H):
            at = int(np.clip(round(y_of[y]), 0, H - 1))
            s, t = sk[at], tk[y]
            upper = np.interp(distance, np.r_[0, t, fit.FAR + t[-1] - s[-1]], np.r_[0, s, fit.FAR])
            if cut != 'skirt':
                si, so, ti, to = script_leg[0][at], script_leg[1][at], leg[0][y], leg[1][y]
                if hanging:
                    ti = max(ti - np.interp(y, [crotch, crotch + 400], [1, 7]), 2)
                # Shoes keep their overhang inside the foot; trousers may stretch there.
                near = [0, ti] if hanging else [ti - 50, ti]
                lower = np.interp(distance, near + [to, to + fit.FAR], ([0, si] if hanging else [si - 50, si]) + [so, so + fit.FAR])
                blend = np.clip((y - (crotch - 110)) / 100, 0, 1)
            else:
                # A skirt falls straight from the hips, whatever the legs do.
                lower = distance / ratio
                blend = np.clip((y - (HIP - 90)) / 90, 0, 1)
            blend = blend * blend * (3 - 2 * blend)
            src_x[y, cols] = CX + side * (upper * (1 - blend) + lower * blend)
    # Soften the bend where the hips meet the legs.
    reach = 35
    total = np.cumsum(np.pad(src_x.astype(np.float64), ((reach + 1, reach), (0, 0)), mode='edge'), axis=0)
    soft = (total[2 * reach + 1:] - total[:-2 * reach - 1]) / (2 * reach + 1)
    weight = np.clip((np.arange(H) - 780) / 60, 0, 1)[:, None]
    if cut != 'shoes':
        src_x = (src_x * (1 - weight) + soft * weight).astype(np.float32)
    return src_x, np.repeat(y_of[:, None].astype(np.float32), W, axis=1)


@functools.lru_cache(None)
def _distance():
    """How far each pixel lies outside the painted body, up to MAX_DISTANCE."""
    mask = Image.fromarray((body()[1][:900] * 255).astype(np.uint8))
    out = np.full((900, W), MAX_DISTANCE, dtype=np.float32)
    out[np.asarray(mask) > 127] = 0
    for step in range(1, MAX_DISTANCE):
        if step % 3:
            mask = mask.filter(ImageFilter.MaxFilter(3))
        else:
            # A plain cross every third step keeps corners round.
            a = np.asarray(mask)
            mask = Image.fromarray(np.maximum.reduce([a, np.roll(a, 1, 0), np.roll(a, -1, 0), np.roll(a, 1, 1), np.roll(a, -1, 1)]))
        out[(np.asarray(mask) > 127) & (out == MAX_DISTANCE)] = step
    full = np.full((H, W), MAX_DISTANCE, dtype=np.float32)
    full[:900] = out
    return full


def _resample(layer, cut):
    src_x, src_y = _map(cut)
    x0 = np.clip(np.floor(src_x).astype(np.int32), 0, W - 2)
    y0 = np.clip(np.floor(src_y).astype(np.int32), 0, H - 2)
    fx, fy = (src_x - x0)[..., None], (src_y - y0)[..., None]
    data = np.dstack([layer.rgb, layer.alpha])
    top = data[y0, x0] * (1 - fx) + data[y0, x0 + 1] * fx
    bottom = data[y0 + 1, x0] * (1 - fx) + data[y0 + 1, x0 + 1] * fx
    out = top * (1 - fy) + bottom * fy
    layer.rgb, layer.alpha = out[..., :3], out[..., 3]


def _blur(mask, radius):
    image = Image.fromarray((np.clip(mask, 0, 1) * 255).astype(np.uint8))
    return np.asarray(image.filter(ImageFilter.GaussianBlur(radius)), dtype=np.float32) / 255


def _reshape(layer, add, drop):
    """Extends cloth over add, cuts it from drop, and inks the new edge."""
    if not add.any() and not drop.any():
        return
    changed = _blur((add | drop).astype(np.float32), 5) > .02
    colour = layer.rgb / np.maximum(layer.alpha, 1e-3)[..., None]
    # Cloth well inside the old edge, so its ink line is not smeared outwards.
    solid = (layer.alpha > .97).astype(np.float32)
    inside = (_blur(solid, 3) > .985) & ~drop
    fill = (add | (changed & ~inside)) & ~drop
    cols = np.arange(W)[None, :]
    left = np.maximum.accumulate(np.where(inside, cols, -9999), axis=1)
    right = np.minimum.accumulate(np.where(inside, cols, 9999)[:, ::-1], axis=1)[:, ::-1]
    nearest = np.where(cols - left <= right - cols, left, right)
    found = (nearest >= 0) & (nearest < W) & (np.abs(nearest - cols) < 90)
    fill &= found
    rows = np.arange(H)[:, None]
    colour = np.where(fill[..., None], colour[rows, np.clip(nearest, 0, W - 1)], colour)
    shape = ((layer.alpha > .5) | (add & found)) & ~drop
    alpha = np.where(changed, np.clip((_blur(shape.astype(np.float32), 1.6) - .5) * 2.4 + .5, 0, 1), layer.alpha)
    edge = np.clip(1 - np.abs(_blur(shape.astype(np.float32), 1.4) - .62) / .3, 0, 1) * _blur(changed.astype(np.float32), 2) * .8
    colour = colour * (1 - edge[..., None] * .62)
    layer.rgb, layer.alpha = np.clip(colour, 0, 1) * alpha[..., None], alpha.astype(np.float32)


def _shoulders(layer, room, straps):
    """Keeps cloth close to the shoulders, and covers them when there are sleeves."""
    rows, cols = np.mgrid[:H, :W]
    off = np.abs(cols - CX)
    away = _distance()
    cloth = layer.alpha > .5
    sleeved = all(cloth[ARM_Y, CX + side * ARM_X] for side in (1, -1))
    limit = np.interp(np.arange(H), [SHOULDER_TOP, 470, ARMPIT, 650], [room, room + 2, room + 14, 200])[:, None]
    if not sleeved and not straps:
        return
    if not sleeved:
        limit = np.interp(np.arange(H), [SHOULDER_TOP, 470, 500], [3, 3, 200])[:, None]
    beyond = (rows < 650) & (off > (122 if sleeved else 52)) & (away > limit) & (layer.alpha > 0)
    add = np.zeros((H, W), dtype=bool)
    if sleeved:
        sleeve_end = min(np.nonzero(cloth[ARM_Y:, CX + side * ARM_X] == 0)[0][0] for side in (1, -1)) + ARM_Y
        add = (rows > SHOULDER_TOP) & (rows < min(ARMPIT, sleeve_end - 14)) & (off > 104) & (away <= 4) & (layer.alpha < .97)
    _reshape(layer, add, beyond)


def _legs(layer):
    """Covers any leg left showing between the crotch and the hem."""
    target = body()[1]
    crotch = int(painted.body_origin()[1] + painted.CROTCH * painted.SCALE)
    cols = np.arange(W)
    add = np.zeros((H, W), dtype=bool)
    for side in (1, -1):
        edges = _leg_edges(target, crotch, side)
        off = (cols - CX) * side
        within = (off[None, :] >= -2) & (off[None, :] <= edges[1][:, None] + 6)
        leg = within & target
        wearing = (leg & (layer.alpha > .5)).sum(axis=1) / np.maximum(leg.sum(axis=1), 1)
        covered = np.nonzero(wearing > .5)[0]
        hem = int(covered.max()) - 3
        zone = np.zeros((H, 1), dtype=bool)
        zone[crotch - 30:hem] = True
        grown = np.asarray(Image.fromarray((leg * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(7))) > 127
        add |= grown & zone & (layer.alpha < .97)
    _reshape(layer, add, np.zeros((H, W), dtype=bool))


def apply(layer, category, name='', puffed=False):
    trousers = category == 'bottoms' and 'skirt' not in name
    _resample(layer, 'shoes' if category == 'shoes' else 'trousers' if trousers else 'skirt')
    if trousers:
        _legs(layer)
    elif category in ('tops', 'dresses', 'jackets'):
        _shoulders(layer, 40 if puffed else 28, category == 'dresses')
    return layer
