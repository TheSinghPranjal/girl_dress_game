"""Cuts the master figure out of the supplied painting.

The body, camisole and shorts are the painted pixels themselves. Skin under the
clothes is filled in smoothly so the layers can come off, and is deliberately
plain. Every character shares this one silhouette, tinted to her own skin.
"""
import os

import numpy as np
from PIL import Image, ImageFilter

import faces
from engine import CX, H, Layer, W

HERE = os.path.dirname(__file__)
SOURCE = os.path.join(HERE, 'reference', 'body_source.png')
CACHE = os.path.join(HERE, '.cache', 'figure.npz')
# Where body_source.png was cropped from, in the original painting.
SOURCE_X, SOURCE_Y = 300, 85
SCALE = 2.24
SOLE_ROW = 890
SOLE_CANVAS = 2004
LARGE_PART = 3000
OUTLINE = np.array([98, 62, 50], dtype=np.float32) / 255
# Chest area above the neckline, smoothed so the skin stays plain.
CHEST_BOX = (196, 240, 118, 222)
CROTCH = 416
ARMPIT_RISE = 46
HIDE_MARGIN = 17
HIP_FILL = .55
HAIR_END = 330


def _parts(mask):
    found = []
    seen = np.zeros_like(mask)
    for y, x in zip(*np.nonzero(mask)):
        if seen[y, x]:
            continue
        part = faces._flood(mask & ~seen, (int(y), int(x)))
        seen |= part
        ys, xs = np.nonzero(part)
        found.append((part, int(part.sum()), int(ys.min()), int(xs.min()), int(xs.max())))
    return found


def _grow(mask, size):
    image = Image.fromarray((mask * 255).astype(np.uint8))
    return np.asarray(image.filter(ImageFilter.MaxFilter(size))) > 127


def _shrink(mask, size):
    image = Image.fromarray((mask * 255).astype(np.uint8))
    return np.asarray(image.filter(ImageFilter.MinFilter(size))) > 127


def _diffuse(colors, unknown, allowed, rounds=2600):
    """Fills unknown cells from the surrounding known skin."""
    out = colors.copy()
    out[unknown] = np.median(colors[allowed & ~unknown], axis=0)
    weight = allowed.astype(np.float32)
    for _ in range(rounds):
        total = np.zeros_like(out)
        count = np.zeros(weight.shape, dtype=np.float32)
        for axis, step in ((0, 1), (0, -1), (1, 1), (1, -1)):
            total += np.roll(out * weight[..., None], step, axis)
            count += np.roll(weight, step, axis)
        filled = count > 0
        update = unknown & filled
        out[update] = total[update] / count[update][..., None]
    return out


def cut():
    """Returns native-size masks and a clean skin plate."""
    image = np.asarray(Image.open(SOURCE).convert('RGB'), dtype=np.float32)
    h, w, _ = image.shape
    light = image.mean(axis=2)
    r, g, b = image[..., 0], image[..., 1], image[..., 2]
    open_paper = light > 195
    paper = np.zeros((h, w), dtype=bool)
    for corner in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)):
        paper |= faces._flood(open_paper, corner)
    skin = (r > 214) & (g > 150) & (g < 236) & (g - b > 11) & ~paper
    fabric = (r > 190) & (b - g > -7) & (g < 232) & ~paper

    keep = np.zeros((h, w), dtype=bool)
    for part, size, top, left, right in _parts(skin | fabric):
        fingers = size > 12 and top > 440 and top < 490 and (right < 85 or left > 255)
        if (size > LARGE_PART and top > 130) or fingers:
            keep |= part
    figure = faces._fill_holes(_shrink(_grow(keep, 5), 5))
    edge = _grow(figure, 5) & (light < 215) & ~paper
    # Beside the hair, take only the thin line so no painted strands come along.
    edge[:HAIR_END] &= _grow(figure, 3)[:HAIR_END]
    figure = figure | edge

    top_mask, bottom_mask = np.zeros((h, w), dtype=bool), np.zeros((h, w), dtype=bool)
    for part, size, top, _, _ in _parts(fabric & keep):
        if size > LARGE_PART:
            whole = faces._fill_holes(_shrink(_grow(part, 3), 3))
            if top < 300:
                top_mask |= whole
            else:
                bottom_mask |= whole
    top_mask = _grow(top_mask, 5) & figure
    bottom_mask = _grow(bottom_mask, 5) & figure

    figure = _reshape(figure, top_mask, bottom_mask)

    # Skin plate: replace everything the clothes covered, and their soft shadows.
    hidden = _grow(top_mask | bottom_mask, HIDE_MARGIN) & figure
    y0, y1, x0, x1 = CHEST_BOX
    hidden[y0:y1, x0:x1] |= figure[y0:y1, x0:x1]
    source_ok = figure & skin & ~hidden
    plate = _diffuse(image / 255, hidden, source_ok | hidden)
    # Redraw the body contour across the filled area.
    blurred = np.asarray(Image.fromarray((figure * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.3)), dtype=np.float32) / 255
    redraw = hidden.copy()
    redraw[:HAIR_END] = True
    rim = np.clip((.93 - blurred) / .3, 0, 1)[..., None] * redraw[..., None] * .8
    plate = plate * (1 - rim) + OUTLINE * rim
    return dict(figure=figure, top=top_mask, bottom=bottom_mask, plate=plate.astype(np.float32), image=(image / 255).astype(np.float32))


def _runs(row):
    """(start, end) of every True span in a row."""
    padded = np.concatenate([[False], row, [False]]).astype(np.int8)
    changes = np.nonzero(np.diff(padded))[0]
    return [(int(a), int(b)) for a, b in zip(changes[::2], changes[1::2] - 1)]


def _reshape(figure, top_mask, bottom_mask):
    """Gives the body its own waist, hips and inner thighs under the clothes."""
    out = figure.copy()
    centre = figure.shape[1] // 2
    hem = int(np.nonzero(top_mask.any(axis=1))[0].max()) + 5
    runs = _runs(figure[hem])
    middle = next(i for i, (a, b) in enumerate(runs) if a <= centre <= b)
    for inner, outer in ((runs[middle][1], runs[middle + 1][0]), (runs[middle - 1][1], runs[middle][0])):
        # The gap between arm and torso, continued up to the armpit.
        right = inner == runs[middle][1]
        for row in range(hem - ARMPIT_RISE, hem + 1):
            t = (row - (hem - ARMPIT_RISE)) / ARMPIT_RISE
            if right:
                out[row, int(outer - (outer - inner) * t):outer] = False
            else:
                out[row, inner:int(inner + (outer - inner) * t) + 1] = False

    rows = np.nonzero(bottom_mask.any(axis=1))[0]
    waist, leg = int(rows.min()) - 2, int(rows.max()) + 6
    def spans(row):
        return next(run for run in _runs(out[row]) if run[0] <= centre <= run[1])
    thigh = _runs(out[leg])
    thighs = sorted([run for run in thigh if run[1] - run[0] > 40], key=lambda run: run[0])[:2]
    top_left, top_right = spans(waist)
    gap_left, gap_right = thighs[0][1], thighs[1][0]
    for row in range(waist, leg):
        t = (row - waist) / (leg - waist)
        for side in (0, 1):
            start = top_left if side == 0 else top_right
            end = thighs[0][0] if side == 0 else thighs[1][1]
            line = start + (end - start) * t
            current = _runs(figure[row])
            mid_thigh = (thighs[side][0] + thighs[side][1]) // 2
            cover = next(run for run in current if run[0] <= mid_thigh <= run[1])
            shorts = cover[side]
            edge = line + HIP_FILL * (shorts - line) * np.sin(np.pi * t)
            if side == 0:
                out[row, cover[0]:max(int(edge), cover[0])] = False
            else:
                out[row, min(int(edge) + 1, cover[1] + 1):cover[1] + 1] = False
        if row >= CROTCH:
            k = (row - CROTCH) / (leg - CROTCH)
            mid = (gap_left + gap_right) / 2
            half = (gap_right - gap_left) / 2 * k
            out[row, int(mid - half):int(mid + half) + 1] = False
    return out


def prepare():
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    np.savez_compressed(CACHE, **cut())


_data = None


def data():
    global _data
    if _data is None:
        if not os.path.exists(CACHE):
            prepare()
        _data = dict(np.load(CACHE))
    return _data


def body_origin():
    """Canvas position of the source crop's top-left corner, as (x, y, face centre)."""
    rgba, x, y, _ = faces.load_face('mia')
    native_cx = (faces.face_centre('mia') + 370 - SOURCE_X)
    return int(round(CX - native_cx * SCALE)), int(round(SOLE_CANVAS - SOLE_ROW * SCALE))


def to_canvas(rgb, mask):
    """Enlarges a native-size rgb/mask pair onto a full canvas (rgb, alpha)."""
    h, w = mask.shape
    size = (int(round(w * SCALE)), int(round(h * SCALE)))
    colour = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).resize(size, Image.LANCZOS)
    colour = colour.filter(ImageFilter.UnsharpMask(radius=2.2, percent=70, threshold=2))
    alpha = Image.fromarray((mask * 255).astype(np.uint8)).resize(size, Image.BICUBIC).filter(ImageFilter.GaussianBlur(.9))
    x, y = body_origin()
    out_rgb = np.zeros((H, W, 3), dtype=np.float32)
    out_a = np.zeros((H, W), dtype=np.float32)
    top = max(-y, 0)
    bottom = min(size[1], H - y)
    left = max(-x, 0)
    right = min(size[0], W - x)
    out_rgb[y + top:y + bottom, x + left:x + right] = np.asarray(colour, dtype=np.float32)[top:bottom, left:right] / 255
    out_a[y + top:y + bottom, x + left:x + right] = np.asarray(alpha, dtype=np.float32)[top:bottom, left:right] / 255
    return out_rgb, out_a


def _layer(rgb, alpha, name):
    layer = Layer(name)
    layer.rgb = rgb * alpha[..., None]
    layer.alpha = alpha
    return layer


def body_layer(skin_hex):
    """The skin plate, tinted to one character's skin tone."""
    d = data()
    reference = np.array([int(faces.skin_of('mia')[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32)
    target = np.array([int(skin_hex[i:i + 2], 16) for i in (1, 3, 5)], dtype=np.float32)
    rgb, alpha = to_canvas(d['plate'] * (target / reference), d['figure'])
    return _layer(rgb, alpha, 'painted-body')


def top_layer():
    d = data()
    return _layer(*to_canvas(d['image'], d['top']), 'painted-top')


def bottom_layer():
    d = data()
    return _layer(*to_canvas(d['image'], d['bottom']), 'painted-bottom')


# ---- Eva's own camisole and shorts, fitted to the shared figure -------------

EVA_SOURCE = os.path.join(HERE, 'reference', 'eva_source.png')
EVA_SPLIT = 345
EVA_ENLARGE = 3
GAP_HALF = 9
HEM_HOLD = 12
EDGE_ROOM = 4


def _eva_masks():
    image = np.asarray(Image.open(EVA_SOURCE).convert('RGB'), dtype=np.float32)
    h, w, _ = image.shape
    light = image.mean(axis=2)
    r, g, b = image[..., 0], image[..., 1], image[..., 2]
    open_paper = light > 195
    paper = np.zeros((h, w), dtype=bool)
    for corner in ((0, 0), (0, w - 1), (h - 1, 0), (h - 1, w - 1)):
        paper |= faces._flood(open_paper, corner)
    fabric = (r > 190) & (b - g > -9) & (g < 238) & ~paper
    big = np.zeros((h, w), dtype=bool)
    for part, size, top, left, right in _parts(fabric):
        if size > 400 and 180 < top < 460 and left > 60 and right < 280:
            big |= part
    lace = (light > 205) & (g - b < 12) & ~paper
    bottom = big.copy()
    bottom[:EVA_SPLIT] = False
    rows = np.nonzero(bottom.any(axis=1))[0]
    xs = np.nonzero(bottom.any(axis=0))[0]
    # Only the frill directly under the hem, not the gap between the legs.
    hem = int(rows.max())
    lace[:hem - 8] = False
    lace[hem + 7:] = False
    lace[:, :int(xs.min()) - 3] = False
    lace[:, int(xs.max()) + 4:] = False
    middle = (int(xs.min()) + int(xs.max())) // 2
    lace[hem - 8:, middle - GAP_HALF:middle + GAP_HALF] = False
    bottom = faces._fill_holes(_shrink(_grow(bottom | lace, 3), 3))
    bottom[hem - 12:, middle - GAP_HALF:middle + GAP_HALF] &= big[hem - 12:, middle - GAP_HALF:middle + GAP_HALF]
    top = big.copy()
    top[EVA_SPLIT:] = False
    centre = int(round((np.nonzero(bottom.any(axis=0))[0].min() + np.nonzero(bottom.any(axis=0))[0].max()) / 2))
    # Hair lies across her left strap, so the clear right half is used for both.
    colour = image.copy()
    span = min(centre, w - centre - 1)
    colour[:, centre - span:centre] = image[:, centre + span:centre:-1]
    top[:, centre - span:centre] = top[:, centre + span:centre:-1]
    top[:, :centre - span] = False
    top = _grow(faces._fill_holes(_shrink(_grow(top, 3), 3)), 5) & ~paper
    top[:, centre - span:centre] = top[:, centre + span:centre:-1]
    bottom = _grow(bottom, 5) & ~paper
    return colour / 255, image / 255, top, bottom, centre


def _half_widths(mask, centre):
    """Distance from centre to the mask's edge per row, as (left, right), NaN when empty."""
    left, right = np.full(mask.shape[0], np.nan), np.full(mask.shape[0], np.nan)
    for row in np.nonzero(mask.any(axis=1))[0]:
        xs = np.nonzero(mask[row])[0]
        left[row], right[row] = centre - xs.min(), xs.max() - centre
    return left, right


def _fill_nan(values):
    known = np.nonzero(~np.isnan(values))[0]
    return np.interp(np.arange(len(values)), known, values[known])


def _soften(values, window=21):
    kernel = np.ones(window) / window
    return np.convolve(np.pad(values, window // 2, mode='edge'), kernel, mode='valid')


def _fit_piece(colour, mask, centre, source_rows, target_rows, target_left, target_right):
    """Resamples one garment so each row spans the target widths on the canvas."""
    h, w = mask.shape
    size = (w * EVA_ENLARGE, h * EVA_ENLARGE)
    big = np.asarray(Image.fromarray((np.clip(colour, 0, 1) * 255).astype(np.uint8)).resize(size, Image.LANCZOS)
                     .filter(ImageFilter.UnsharpMask(radius=2.5, percent=70, threshold=2)), dtype=np.float32) / 255
    big_alpha = np.asarray(Image.fromarray((mask * 255).astype(np.uint8)).resize(size, Image.BICUBIC), dtype=np.float32) / 255
    left, right = _half_widths(mask[source_rows[0]:source_rows[1] + 1], centre)
    left, right = _soften(_fill_nan(left), 41), _soften(_fill_nan(right), 41)
    # Straps are narrower than the garment, so they use the first full row's scale.
    full = int(np.argmax(right[:len(right) // 2]))
    rgb = np.zeros((H, W, 3), dtype=np.float32)
    alpha = np.zeros((H, W), dtype=np.float32)
    count = target_rows[1] - target_rows[0]
    xs = np.arange(W, dtype=np.float32)
    for index in range(count + 1):
        y = target_rows[0] + index
        t = index / max(count, 1)
        source_y = source_rows[0] + t * (source_rows[1] - source_rows[0])
        k = int(round(t * (len(left) - 1)))
        tk = int(round(t * (len(target_left) - 1)))
        last = len(left) - 1 - HEM_HOLD
        widest = min(max(k, full), last)
        held = min(max(tk, int(round(full / max(len(left) - 1, 1) * (len(target_left) - 1)))),
                   int(round(last / max(len(left) - 1, 1) * (len(target_left) - 1))))
        scale_left = target_left[held] / max(left[widest], 1)
        scale_right = target_right[held] / max(right[widest], 1)
        scale = np.where(xs < CX, scale_left, scale_right)
        sx = centre + (xs - CX) / scale
        ix = np.clip((sx * EVA_ENLARGE).astype(np.int32), 0, big.shape[1] - 1)
        iy = int(np.clip(source_y * EVA_ENLARGE, 0, big.shape[0] - 1))
        rgb[y] = big[iy, ix]
        alpha[y] = big_alpha[iy, ix]
        # Keep the outline smooth, and stop stray frill spreading past the body.
        reach = np.where(xs < CX, target_left[tk], target_right[tk]) + EDGE_ROOM
        alpha[y] *= np.clip(reach - np.abs(xs - CX), 0, 1)
    blurred = Image.fromarray((alpha * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.0))
    return _layer(rgb, np.asarray(blurred, dtype=np.float32) / 255, 'eva-piece')


def eva_base_layers():
    """Eva's camisole and shorts, shaped onto the shared body."""
    colour, plain, top, bottom, centre = _eva_masks()
    d = data()
    x0, y0 = body_origin()
    native_centre = (CX - x0) / SCALE
    fig = d['figure']
    mia_top, mia_bottom = d['top'], d['bottom']

    # Camisole runs from the strap tops down to the top of the shorts.
    top_rows = np.nonzero(top.any(axis=1))[0]
    mia_rows = np.nonzero(mia_top.any(axis=1))[0]
    shorts_rows = np.nonzero(mia_bottom.any(axis=1))[0]
    start, end = int(mia_rows.min()), int(shorts_rows.min()) + 6
    run_left, run_right = np.zeros(end - start + 1), np.zeros(end - start + 1)
    held = None
    for offset, row in enumerate(range(start, end + 1)):
        runs = _runs(fig[row])
        middle = next((run for run in runs if run[0] <= native_centre <= run[1]), None)
        two = len(runs) >= 3
        if two and middle is not None:
            held = (native_centre - middle[0], middle[1] - native_centre)
        run_left[offset], run_right[offset] = held if held else (np.nan, np.nan)
    run_left, run_right = _fill_nan(run_left), _fill_nan(run_right)
    target_top = (int(y0 + start * SCALE), int(y0 + end * SCALE))
    ease = 2.5
    camisole = _fit_piece(colour, top, centre, (int(top_rows.min()), int(top_rows.max())), target_top,
                          _soften((run_left + ease) * SCALE, 41), _soften((run_right + ease) * SCALE, 41))

    # Shorts take the shape of the shorts in the master painting.
    source = np.nonzero(bottom.any(axis=1))[0]
    target_b = (int(y0 + shorts_rows.min() * SCALE), int(y0 + shorts_rows.max() * SCALE))
    left, right = _half_widths(mia_bottom[shorts_rows.min():shorts_rows.max() + 1], native_centre)
    shorts = _fit_piece(plain, bottom, centre, (int(source.min()), int(source.max())), target_b,
                        _soften(_fill_nan(left)) * SCALE, _soften(_fill_nan(right)) * SCALE)
    return camisole, shorts
