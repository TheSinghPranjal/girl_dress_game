"""Shared figure template. Every character uses exactly these proportions."""
import math

import faces
import fit
from engine import CX, INK, Layer, R, W, flip, mix, poly_mask, ribbon, rgb, spline, symmetric

# Arm centreline on the viewer's right. Mirrored for the other arm.
ARM = [(668, 498), (694, 640), (724, 836), (752, 984), (778, 1122)]
ARM_HW = [40, 38, 33, 30, 21]

TORSO = R((38, 346), (39, 404), (52, 442), (112, 462), (150, 474), (152, 560), (126, 622),
          (124, 680), (110, 760), (97, 834), (112, 926), (150, 1000), (164, 1064), (160, 1126))
LEG_OUT = [(164, 1064), (161, 1200), (146, 1350), (128, 1470), (136, 1600), (124, 1740), (124, 1866)]
LEG_IN = [(72, 1866), (64, 1740), (44, 1600), (30, 1470), (20, 1350), (7, 1210), (0, 1120)]
FOOT = R((126, 1866), (138, 1920), (150, 1962), (140, 1990), (98, 2000), (62, 1990), (50, 1960), (62, 1920), (72, 1866))
SCALP = R((0, 112), (56, 118), (82, 170), (82, 262), (0, 262))
HEAD = R((0, 112), (60, 116), (90, 165), (92, 232), (78, 292), (47, 336), (17, 357), (0, 360))


def _leg(side):
    pts = R(*LEG_OUT) + R(*LEG_IN)
    pts = spline(pts, closed=False)
    return pts if side > 0 else flip(pts)


def _hand(side):
    """Palm and fingers as a single set of polygons."""
    polys = [ribbon([(778, 1118), (792, 1172), (798, 1212)], [21, 28, 26])]
    fingers = [
        [(783, 1205), (781, 1240), (778, 1268)],
        [(795, 1212), (796, 1250), (796, 1284)],
        [(807, 1208), (811, 1244), (813, 1272)],
        [(818, 1198), (825, 1226), (829, 1248)],
    ]
    for finger in fingers:
        polys.append(ribbon(finger, [7.5, 7, 5], steps=12))
    polys.append(ribbon([(770, 1160), (754, 1196), (748, 1226)], [10, 8.5, 5], steps=12))
    return polys if side > 0 else [flip(p) for p in polys]


def circle(x, y, r, count=28):
    return [(x + math.cos(a / count * 6.283) * r, y + math.sin(a / count * 6.283) * r) for a in range(count)]


def _arm(side):
    polys = [ribbon(ARM, ARM_HW), circle(ARM[0][0] - 8, ARM[0][1] + 14, 38)]
    return polys if side > 0 else [flip(p) for p in polys]


def figure_mask():
    """Silhouette of the proportions every garment was drawn against."""
    limbs = [_leg(1), _leg(-1), spline(FOOT, closed=True), flip(spline(FOOT, closed=True))] + _arm(1) + _arm(-1)
    for side in (1, -1):
        limbs.extend(_hand(side))
    return poly_mask(limbs + [symmetric(spline(TORSO))])


def draw_face(layer, look):
    """Places the character's own painted face from the reference art."""
    # Plain skin behind the face. Hair always covers its edge.
    backing = Layer('head-backing')
    backing.fill([spline(SCALP + flip(SCALP)[::-1], closed=True), R((-30, 262), (30, 262), (30, 340), (-30, 340))],
                 look['skin'], shade=0, edge=0, bleed=0, line=0)
    layer.stamp(fit.apply(backing))
    faces.stamp_face(layer, look['id'], fit.PAINTED_SCALE, fit.painted_chin())


def _eyes(layer, look):
    iris = look['iris']
    lash = look.get('lash', '#2E211C')
    brow = look['brow']
    rise = look.get('eye_lift', 0)
    width = look.get('eye_w', 28)
    height = look.get('eye_h', 19)
    for side in (1, -1):
        def s(pts):
            return pts if side > 0 else flip(pts)
        cx, cy = 46, 238
        eye = s(R((cx - width, cy + 3), (cx - width * .4, cy - height * .9), (cx + width * .4, cy - height + rise * -1),
                  (cx + width, cy - 2 - rise), (cx + width * .35, cy + height * .72), (cx - width * .45, cy + height * .7)))
        mask = layer.fill([spline(eye, closed=True)], '#FFFDF8', shade=0.1, edge=0.03, bleed=0, line=0, volume=8)
        ix = CX + side * (cx + (-1 if side > 0 else -1) * 1)
        r = height * 1.02
        iris_mask = poly_mask([[(ix + math.cos(a / 24 * 6.283) * r, cy + 1 + math.sin(a / 24 * 6.283) * r) for a in range(24)]])
        layer.wash(iris_mask.times(mask), iris, shade=0.55, edge=0.2, bleed=0.03, line=0, volume=6)
        pupil = poly_mask([[(ix + math.cos(a / 18 * 6.283) * r * .5, cy + 1 + math.sin(a / 18 * 6.283) * r * .5) for a in range(18)]])
        layer.wash(pupil.times(mask), '#241813', shade=0, edge=0, bleed=0, line=0)
        layer.soft(ix - 6, cy - 7, 6, 6, '#FFFFFF', 1.0, clip=mask)
        layer.soft(ix + 7, cy + 7, 3, 3, '#FFFFFF', 0.85, clip=mask)
        upper = s(R((cx - width - 2, cy + 5), (cx - width * .45, cy - height), (cx + width * .4, cy - height - 1 - rise),
                    (cx + width + 8, cy - 8 - rise)))
        layer.pencil(upper, lash, 5.0, 0.98, solid=True)
        layer.pencil(s(R((cx + width - 2, cy - 5 - rise), (cx + width + 10, cy - 12 - rise), (cx + width + 16, cy - 20 - rise))), lash, 2.8, 0.9, solid=True)
        layer.pencil(s(R((cx + width * .6, cy - height + 2 - rise), (cx + width * .85, cy - height - 10 - rise))), lash, 2.0, 0.75, curve=False, solid=True)
        layer.pencil(s(R((cx - width * .7, cy + height * .72), (cx, cy + height * .95), (cx + width * .8, cy + height * .5))), line_soft(look), 1.6, 0.55)
        layer.pencil(s(R((cx - width * .85, cy - height * 1.42), (cx, cy - height * 1.72), (cx + width * .86, cy - height * 1.42))), line_soft(look), 1.6, 0.42)
        brow_arc = R((cx - width - 1, cy - 45 + look.get('brow_drop', 0)), (cx + width * .25, cy - 54), (cx + width + 8, cy - 41 - rise))
        layer.fill([ribbon(s(brow_arc), [3.6, 4.6, 1.2], steps=24)], brow, shade=0.1, edge=0, bleed=0.02, line=0, alpha=0.82, volume=4)


def line_soft(look):
    return mix(INK, look['skin'], 0.3)


def _lips(layer, look):
    lip = look['lip']
    width = look.get('lip_w', 22)
    top = R((-width, 319), (-10, 316), (0, 319), (10, 316), (width, 319), (9, 325), (-9, 325))
    bottom = R((-width, 319), (-9, 325), (9, 325), (width, 319), (12, 334), (0, 338), (-12, 334))
    layer.fill([spline(top, closed=True)], mix(lip, '#8E3B50', 0.25), shade=0.12, edge=0, bleed=0.02, line=0, volume=6)
    layer.fill([spline(bottom, closed=True)], lip, shade=0.2, edge=0, bleed=0.02, line=0, volume=6)
    layer.pencil(R((-width - 3, 316), (-10, 325), (0, 324), (10, 325), (width + 3, 316)), '#7A3644', 2.2, 0.82, solid=True)
    layer.soft(CX + 3, 331, 7, 3, '#FFFFFF', 0.42)


def _bow(layer, x, y, s, color):
    left = [(x, y), (x - s * 1.5, y - s * .9), (x - s * 1.6, y + s * .9)]
    layer.fill([spline(left + [(x, y)], closed=True), spline(flip_about(left, x) + [(x, y)], closed=True)], color,
               shade=0.2, edge=0.05, bleed=0.02, line=0.75, volume=6)
    circle = [(x + math.cos(a / 10 * 6.283) * s * .32, y + math.sin(a / 10 * 6.283) * s * .32) for a in range(10)]
    layer.fill([circle], mix(color, '#C46A82', 0.5), shade=0.1, edge=0, line=0.5, volume=4)


def flip_about(points, x):
    return [(2 * x - px, py) for px, py in points]
