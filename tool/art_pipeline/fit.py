"""Moves script-drawn art onto the painted figure's proportions.

Garments, hair and accessories were drawn against one set of body measurements.
This maps those measurements row by row onto the painted body, so everything
sits on its waist, hips, arms and legs without being redrawn.
"""
import numpy as np

import faces
import painted
from engine import H, W

CX = W // 2

PAINTED_SCALE = painted.SCALE
# How much bigger heads were when hair and accessories were drawn.
HEAD_RATIO = painted.SCALE / faces.SCALE
SCRIPT_CHIN = 360
SCRIPT_SHOULDER = 474
SCRIPT_ARMPIT_FROM = 560
SCRIPT_CROTCH = 1120
SCRIPT_KNEE = 1470
SCRIPT_ANKLE = 1866
SCRIPT_SOLE = 2000
# Rows of body_source.png.
SHOULDER_ROW = 176
KNEE_ROW = 585
ANKLE_ROW = 832
SMOOTH = 71
SCRIPT_WRIST = 1122
WRIST_ROW = 440
FAR = 640


def painted_chin():
    """Canvas row of the painted chin."""
    _, top = painted.body_origin()
    rgba, _, y, _ = faces.load_face('mia')
    return int(round(top + (_mia_chin_row() - painted.SOURCE_Y) * painted.SCALE))


def _mia_chin_row():
    """Chin row in the original painting, from Mia's head crop."""
    _, _, y, _ = faces.load_face('mia')
    return 90 + (faces.CHIN_Y - y) / faces.SCALE


def _row_runs(row):
    padded = np.concatenate([[False], row, [False]]).astype(np.int8)
    changes = np.nonzero(np.diff(padded))[0]
    return [(int(a), int(b)) for a, b in zip(changes[::2], changes[1::2] - 1)]


def _landmarks(mask, shoulder, crotch):
    """Finds the armpit and narrowest waist rows of a silhouette."""
    right = mask[:, CX:]
    armpit = next(y for y in range(shoulder + 10, crotch) if len(_row_runs(right[y])) >= 2)
    torso = {y: _row_runs(right[y])[0][1] for y in range(armpit, crotch)}
    waist = min((y for y in torso if armpit + 40 < y < crotch - 60), key=lambda y: torso[y])
    return armpit, waist


def _smooth(values, window):
    kernel = np.hanning(window + 2)[1:-1]
    kernel /= kernel.sum()
    padded = np.pad(values, window // 2, mode='edge')
    return np.convolve(padded, kernel, mode='valid')


def _knots(mask, armpit, crotch, shoulder, chin, wrist, head_scale, side):
    """Three smooth distances per row: body edge, arm inner edge, arm outer edge."""
    half = mask[:, CX:] if side > 0 else mask[:, CX - 1::-1]
    core = np.zeros(H, dtype=np.float32)
    last = 0.0
    for y in range(armpit, H):
        runs = _row_runs(half[y])
        if runs:
            longest = max(runs, key=lambda run: run[1] - run[0])
            last = float(longest[1])
        core[y] = last
    core[:armpit] = core[armpit]

    rows, inner, outer = [], [], []
    for y in range(armpit + 8, wrist):
        runs = _row_runs(half[y])
        if len(runs) >= 2:
            rows.append(y)
            inner.append(runs[-1][0])
            outer.append(runs[-1][1])
    in_fit, out_fit = np.polyfit(rows, inner, 2), np.polyfit(rows, outer, 2)
    every = np.arange(H, dtype=np.float32)
    held = np.clip(every, shoulder, wrist)
    arm_in, arm_out = np.polyval(in_fit, held), np.polyval(out_fit, held)
    # Above the armpit the arm joins the torso, so keep the armpit's proportions.
    core[:armpit] = core[armpit] / arm_out[armpit] * arm_out[:armpit]
    arm_in[:armpit] = arm_in[armpit] / arm_out[armpit] * arm_out[:armpit]

    # Head rows use the head's own scale, blending out towards the shoulders.
    head = np.array([60, 100, 150], dtype=np.float32) * head_scale
    blend = np.clip((every - chin) / max(shoulder - chin, 1), 0, 1)
    knots = np.stack([core, arm_in, arm_out], axis=1)
    knots = knots * blend[:, None] + head * (1 - blend[:, None])
    smooth = np.stack([_smooth(knots[:, i], SMOOTH) for i in range(3)], axis=1)
    smooth = np.maximum.accumulate(smooth, axis=1)
    return smooth + np.arange(3) * 2.0


_map = None


def _build():
    global _map
    import body as script_body  # Imported here: body imports this module.

    m = script_body.figure_mask()
    script = np.zeros((H, W), dtype=bool)
    arr = m.arr > .5
    script[m.y:m.y + arr.shape[0], m.x:m.x + arr.shape[1]] = arr

    data = painted.data()
    native = data['figure']
    x0, y0 = painted.body_origin()
    size = (int(round(native.shape[1] * painted.SCALE)), int(round(native.shape[0] * painted.SCALE)))
    from PIL import Image
    big = np.asarray(Image.fromarray((native * 255).astype(np.uint8)).resize(size, Image.BILINEAR)) > 127
    target = np.zeros((H, W), dtype=bool)
    target[y0:y0 + min(size[1], H - y0), x0:x0 + size[0]] = big[:H - y0]

    def row(n):
        return y0 + n * painted.SCALE

    chin = painted_chin()
    shoulder, crotch = int(row(SHOULDER_ROW)), int(row(painted.CROTCH))
    sa, sw = _landmarks(script, SCRIPT_ARMPIT_FROM, SCRIPT_CROTCH)
    ta, tw = _landmarks(target, shoulder, crotch)
    source_rows = [SCRIPT_CHIN, SCRIPT_SHOULDER, sa, sw, SCRIPT_CROTCH, SCRIPT_KNEE, SCRIPT_ANKLE, SCRIPT_SOLE]
    target_rows = [chin, shoulder, ta, tw, crotch, row(KNEE_ROW), row(ANKLE_ROW), row(painted.SOLE_ROW)]
    top_target = chin - SCRIPT_CHIN * HEAD_RATIO
    source_rows = [0.0] + source_rows + [H + 200.0]
    target_rows = [top_target] + target_rows + [target_rows[-1] + 200.0 + H - SCRIPT_SOLE]
    rows = np.arange(H, dtype=np.float32)
    y_of = np.interp(rows, target_rows, source_rows)

    sides = {}
    for side in (1, -1):
        script_knots = _knots(script, sa, SCRIPT_CROTCH, SCRIPT_SHOULDER, SCRIPT_CHIN, SCRIPT_WRIST, 1.0, side)
        target_knots = _knots(target, ta, crotch, shoulder, chin, int(row(WRIST_ROW)), HEAD_RATIO, side)
        sides[side] = (script_knots, target_knots)

    xs = np.arange(W, dtype=np.float32)
    src_x = np.zeros((H, W), dtype=np.float32)
    for y in range(H):
        source_row = int(np.clip(round(float(y_of[y])), 0, H - 1))
        for side in (1, -1):
            sk, tk = sides[side]
            s_points = np.concatenate([[0], sk[source_row], [FAR]])
            t_points = np.concatenate([[0], tk[y], [FAR + tk[y][-1] - sk[source_row][-1]]])
            cols = xs >= CX if side > 0 else xs < CX
            distance = np.abs(xs[cols] - CX)
            src_x[y, cols] = CX + side * np.interp(distance, t_points, s_points)
    _map = (src_x, np.repeat(y_of[:, None], W, axis=1))
    return _map


def apply(layer):
    """Returns the layer, resampled onto the painted proportions."""
    src_x, src_y = _map or _build()
    x0 = np.clip(np.floor(src_x).astype(np.int32), 0, W - 2)
    y0 = np.clip(np.floor(src_y).astype(np.int32), 0, H - 2)
    fx, fy = (src_x - x0)[..., None], (src_y - y0)[..., None]
    data = np.dstack([layer.rgb, layer.alpha])
    top = data[y0, x0] * (1 - fx) + data[y0, x0 + 1] * fx
    bottom = data[y0 + 1, x0] * (1 - fx) + data[y0 + 1, x0 + 1] * fx
    out = top * (1 - fy) + bottom * fy
    layer.rgb, layer.alpha = out[..., :3], out[..., 3]
    return layer
