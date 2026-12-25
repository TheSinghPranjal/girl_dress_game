#!/usr/bin/env python3
"""Regenerates every illustration and assets/data/catalog.json.

Run from the repository root:  python3 tool/art_pipeline/build.py
Add --figures to redraw only the faces, bodies and hairstyles, or --clothes for
only the clothes and shoes (name categories to narrow it: --clothes bottoms).
Art is deterministic: the same recipe always produces the same file.
"""
import functools
import json
import multiprocessing as mp
import os
import shutil
import subprocess
import sys

import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(__file__))
import catalog as C  # noqa: E402
import decor as D  # noqa: E402
import fit  # noqa: E402
import painted as P  # noqa: E402
import painted_hair as PH  # noqa: E402
import tailor  # noqa: E402
from engine import H, Layer, W  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
ASSETS = os.path.join(ROOT, 'assets')
QUALITY = 84
THUMB = 240
CATEGORY_DIR = dict(tops='tops', bottoms='bottoms', dresses='dresses', jackets='jackets', shoes='shoes', accessories='accessories')


def rel(path):
    return os.path.relpath(path, ROOT).replace(os.sep, '/')


def bbox_of(layer, pad=3):
    ys, xs = np.where(layer.alpha > .012)
    if len(xs) == 0:
        return (0, 0, 1, 1)
    return (max(int(xs.min()) - pad, 0), max(int(ys.min()) - pad, 0), min(int(xs.max()) + pad + 1, W), min(int(ys.max()) + pad + 1, H))


def placement(box):
    x0, y0, x1, y1 = box
    return dict(anchorX=round(x0 / W, 5), anchorY=round(y0 / H, 5), width=round((x1 - x0) / W, 5), height=round((y1 - y0) / H, 5))


def save_crop(layer, box, path, quality=QUALITY):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    layer.to_image().crop(box).save(path, 'WEBP', quality=quality, alpha_quality=92, method=4)


def save_thumb(images, box, path):
    canvas = Image.new('RGBA', (box[2] - box[0], box[3] - box[1]), (0, 0, 0, 0))
    for image in images:
        canvas.alpha_composite(image.crop(box))
    canvas.thumbnail((THUMB - 16, THUMB - 16), Image.LANCZOS)
    out = Image.new('RGBA', (THUMB, THUMB), (0, 0, 0, 0))
    out.alpha_composite(canvas, ((THUMB - canvas.width) // 2, (THUMB - canvas.height) // 2))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    out.save(path, 'WEBP', quality=86, method=4)


def union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def fit_item(item, layer):
    if item.category == 'accessories':
        return fit.apply(layer)
    options = getattr(item.draw, 'keywords', {})
    drawn_by = getattr(item.draw, 'func', item.draw)
    puffed = options.get('sleeve', 'puff' if drawn_by is C.G.blouse_top else '') == 'puff'
    return tailor.apply(layer, item.category, item.id, puffed)


def build_item(index):
    item = C.ALL[index]
    folder = os.path.join(ASSETS, 'clothing', CATEGORY_DIR[item.category])
    variants = []
    box = None
    extra_meta = []
    for key, label, hex_value in item.variants:
        layer = Layer(item.id)
        item.draw(layer, hex_value)
        fit_item(item, layer)
        if box is None:
            box = bbox_of(layer)
        path = os.path.join(folder, f'{item.id}__{key}.webp')
        save_crop(layer, box, path)
        images = [layer.to_image()]
        extra_paths = {}
        for slot, fn in item.extra:
            extra = Layer(item.id + slot)
            fn(extra, hex_value)
            fit.apply(extra)
            extra_box = bbox_of(extra)
            extra_path = os.path.join(folder, f'{item.id}__{key}__{slot}.webp')
            save_crop(extra, extra_box, extra_path)
            images.insert(0, extra.to_image())
            extra_paths[slot] = (rel(extra_path), extra_box)
        full = box
        for _, ebox in extra_paths.values():
            full = union(full, ebox)
        thumb = os.path.join(folder, 'thumbs', f'{item.id}__{key}.webp')
        save_thumb(images, full, thumb)
        variants.append(dict(id=key, name=label, swatch=hex_value, assetPath=rel(path), thumbnailPath=rel(thumb),
                             extraAssetPaths=[v[0] for v in extra_paths.values()]))
        if not extra_meta:
            extra_meta = [dict(layerIndex=C.LAYER[slot], **placement(extra_paths[slot][1])) for slot, _ in item.extra]
    data = dict(id=item.id, name=item.name, category=item.category, subgroup=item.subgroup, assetPath=variants[0]['assetPath'],
                thumbnailPath=variants[0]['thumbnailPath'], layerIndex=item.layer, premium=item.premium, compatibleCharacters=[],
                colorVariants=variants if len(variants) > 1 or item.variants[0][0] != 'default' else variants, conflictsWith=item.conflicts,
                extraLayers=extra_meta, **placement(box))
    return data


@functools.lru_cache(None)
def thumbnail_bust():
    """A plain head and shoulders for hair thumbnails, and where loose hair behind it fades."""
    figure = P.body_layer(PH.skin_of('mia'))
    PH.stamp_head(figure, 'mia')
    rows, cols = np.mgrid[:H, :W].astype(np.float32)
    fade = np.clip((530 - rows) / 90, 0, 1)
    alpha = Image.fromarray((np.clip(figure.alpha, 0, 1) * fade * 255).astype(np.uint8))
    bust = Image.new('RGBA', (W, H), (246, 222, 208, 255))
    bust.putalpha(alpha)
    # Hair glimpsed between the arms and the body makes no sense without them.
    inner = np.clip((165 - np.abs(cols - W / 2)) / 20, 0, 1) * np.clip((rows - 430) / 60, 0, 1)
    # Nor should hair hidden by the shoulders show through as they fade.
    hidden = np.clip(figure.alpha, 0, 1) * np.clip((rows - 425) / 10, 0, 1)
    return bust, (1 - inner) * (1 - hidden)


def save_hair_thumb(back, front, box, path):
    bust, keep = thumbnail_bust()
    behind = back.to_image()
    behind.putalpha(Image.fromarray((np.asarray(behind.getchannel('A'), dtype=np.float32) * keep).astype(np.uint8)))
    save_thumb([behind, bust, front.to_image()], box, path)


def build_hair(style):
    folder = os.path.join(ASSETS, 'clothing', 'hairstyles', style)
    os.makedirs(folder, exist_ok=True)
    meta = None
    for ch in C.CHARACTERS:
        back, front = PH.hair_layers(style, ch['id'])
        bb, fb = bbox_of(back), bbox_of(front)
        save_crop(back, bb, os.path.join(folder, f"{ch['id']}_back.webp"))
        save_crop(front, fb, os.path.join(folder, f"{ch['id']}_front.webp"))
        box = union(bb, fb)
        save_hair_thumb(back, front, box, os.path.join(folder, f"{ch['id']}_thumb.webp"))
        meta = meta or dict(front=placement(fb), back=placement(bb))
    prefix = f'assets/clothing/hairstyles/{style}/{{character}}'
    return dict(id=f'hair_{style}', name=PH.STYLES[style], category='hair', subgroup=None, assetPath=f'{prefix}_front.webp',
                thumbnailPath=f'{prefix}_thumb.webp', layerIndex=C.LAYER['front_hair'], premium=style in ('braided', 'messy_bun'),
                compatibleCharacters=[], colorVariants=[], conflictsWith=[],
                extraLayers=[dict(assetPath=f'{prefix}_back.webp', layerIndex=C.LAYER['back_hair'], **meta['back'])], **meta['front'])


def build_character(index):
    ch = C.CHARACTERS[index]
    folder = os.path.join(ASSETS, 'characters', ch['id'])
    os.makedirs(folder, exist_ok=True)
    # The body takes its skin tone from the character's painted face.
    figure = P.body_layer(PH.skin_of(ch['id']))
    PH.stamp_head(figure, ch['id'])
    top, bottom = P.eva_base_layers() if ch.get('painted') else (P.top_layer(), P.bottom_layer())
    layers = {}
    for name, layer in (('body', figure), ('base_top', top), ('base_bottom', bottom)):
        box = bbox_of(layer)
        path = os.path.join(folder, name + '.webp')
        save_crop(layer, box, path, 90)
        layers[name] = dict(assetPath=rel(path), **placement(box))
    if not ch.get('painted'):
        write_preview(ch, figure, top, bottom, folder)
    painting = os.path.join(os.path.dirname(__file__), 'reference', ch['id'] + '_portrait.png')
    portrait = Image.open(painting).convert('RGBA') if os.path.exists(painting) else drawn_portrait(folder)
    portrait = portrait.resize((320, 320), Image.LANCZOS)
    portrait.save(os.path.join(folder, 'portrait.webp'), 'WEBP', quality=88, method=4)
    return dict(id=ch['id'], name=ch['name'], order=index + 1, tagline=ch['tagline'], portraitPath=f'assets/characters/{ch["id"]}/portrait.webp',
                previewPath=f'assets/characters/{ch["id"]}/preview.webp', defaultHairstyleId='hair_' + ch['style'],
                defaultAccessoryIds=ch['accessories'], body=layers['body'], baseTop=dict(layerIndex=C.LAYER['base_top'], **layers['base_top']),
                baseBottom=dict(layerIndex=C.LAYER['base_bottom'], **layers['base_bottom']), bodyLayerIndex=C.LAYER['body'])


def drawn_portrait(folder):
    """Head and shoulders from the preview, for girls without a painted portrait."""
    preview = Image.open(os.path.join(folder, 'preview.webp')).convert('RGBA').crop((126, 2, 386, 262))
    portrait = Image.new('RGBA', preview.size, (251, 232, 219, 255))
    portrait.alpha_composite(preview)
    return portrait


def write_preview(ch, figure, top, bottom, folder):
    back, front = PH.hair_layers(ch['style'], ch['id'])
    composed = Layer('c')
    composed.stamp(back)
    composed.stamp(figure)
    composed.stamp(bottom)
    composed.stamp(top)
    composed.stamp(front)
    for acc_id in ch['accessories']:
        item = C._by_id[acc_id]
        acc = Layer(item.id)
        item.draw(acc, item.variants[0][2])
        fit.apply(acc)
        composed.stamp(acc)
    composed.to_image().resize((512, 1024), Image.LANCZOS).save(os.path.join(folder, 'preview.webp'), 'WEBP', quality=88, method=4)


_placed = {}
PAINTED_CACHE = os.path.join(os.path.dirname(__file__), '.cache', 'painted')
FULL_CANVAS = dict(anchorX=0, anchorY=0, width=1, height=1)


def painted_png(name):
    return Image.open(os.path.join(PAINTED_CACHE, name + '.png')).convert('RGBA')


def alpha_box(images):
    canvas = Image.new('RGBA', images[0].size, (0, 0, 0, 0))
    for image in images:
        canvas.alpha_composite(image)
    return canvas.getchannel('A').point(lambda v: 255 if v > 3 else 0).getbbox()


def painted_item(id, name, layer, thumb, asset, images, subgroup=None, compatible=(), conflicts=(), extra=()):
    os.makedirs(os.path.dirname(thumb), exist_ok=True)
    save_thumb(images, alpha_box(images), thumb)
    variant = dict(id='default', name='Original', swatch='#CDB6F0', assetPath=asset, thumbnailPath=rel(thumb), extraAssetPaths=[])
    return dict(id=id, name=name, category='hair' if id.startswith('hair_') else 'accessories', subgroup=subgroup, assetPath=asset,
                thumbnailPath=rel(thumb), layerIndex=layer, premium=False, compatibleCharacters=list(compatible), colorVariants=[variant],
                conflictsWith=list(conflicts), extraLayers=list(extra), **FULL_CANVAS)


def build_eva_hair():
    """Eva's own hairstyle, which no other girl wears."""
    folder = os.path.join(ASSETS, 'clothing', 'hairstyles', 'eva_waves')
    os.makedirs(folder, exist_ok=True)
    back, front = PH.hair_layers('eva_waves', 'eva')
    bb, fb = bbox_of(back), bbox_of(front)
    paths = {name: os.path.join(folder, name + '.webp') for name in ('back', 'front', 'thumb')}
    save_crop(back, bb, paths['back'])
    save_crop(front, fb, paths['front'])
    images = [back.to_image(), front.to_image()]
    save_hair_thumb(back, front, union(bb, fb), paths['thumb'])
    variant = dict(id='default', name='Original', swatch='#8A5A3A', assetPath=rel(paths['front']), thumbnailPath=rel(paths['thumb']), extraAssetPaths=[])
    item = dict(id='hair_eva_waves', name='Eva Long Waves', category='hair', subgroup=None, assetPath=rel(paths['front']),
                thumbnailPath=rel(paths['thumb']), layerIndex=C.LAYER['front_hair'], premium=False, compatibleCharacters=['eva'],
                colorVariants=[variant], conflictsWith=[],
                extraLayers=[dict(assetPath=rel(paths['back']), layerIndex=C.LAYER['back_hair'], **placement(bb))], **placement(fb))
    return item, images


def build_painted():
    """Renders the code-painted layers, then makes their thumbnails and previews."""
    subprocess.run(['flutter', 'test', 'tool/painted_art/render_painted_test.dart'], cwd=ROOT, check=True, stdout=subprocess.DEVNULL)
    band, hearts = painted_png('headband_lilac'), painted_png('earrings_heart')
    accessories = os.path.join(ASSETS, 'clothing', 'accessories', 'thumbs')
    earrings = [i.id for i in C.ALL if i.group == 'earrings']
    head_top = [i.id for i in C.ALL if i.group == 'headwear']
    eva_hair, (back, front) = build_eva_hair()
    items = [
        eva_hair,
        painted_item('acc_headband_lilac', 'Lilac Bow Headband', C.LAYER['hair_acc'], os.path.join(accessories, 'acc_headband_lilac.webp'),
                     'painted://headband_lilac', [band], conflicts=head_top),
        painted_item('acc_earrings_heart', 'Pink Heart Earrings', C.LAYER['hair_acc'], os.path.join(accessories, 'acc_earrings_heart.webp'),
                     'painted://earrings_heart', [hearts], subgroup='jewellery', conflicts=earrings),
    ]
    for ch in C.CHARACTERS:
        if not ch.get('painted'):
            continue
        folder = os.path.join(ASSETS, 'characters', ch['id'])
        canvas = Image.new('RGBA', (W, H), (0, 0, 0, 0))
        canvas.alpha_composite(back)
        for name in ('body', 'base_bottom', 'base_top'):
            layer = Image.open(os.path.join(folder, name + '.webp')).convert('RGBA')
            placed = _placed[(ch['id'], name)]
            canvas.alpha_composite(layer, (round(placed['anchorX'] * W), round(placed['anchorY'] * H)))
        for image in (front, hearts, band):
            canvas.alpha_composite(image)
        canvas.resize((512, 1024), Image.LANCZOS).save(os.path.join(folder, 'preview.webp'), 'WEBP', quality=88, method=4)
    return items


def build_decor():
    out = os.path.join(ASSETS, 'decorations')
    os.makedirs(out, exist_ok=True)
    os.makedirs(os.path.join(ASSETS, 'backgrounds'), exist_ok=True)
    D.sketchbook(os.path.join(ASSETS, 'backgrounds', 'sketchbook.webp'))
    pieces = dict(mannequin=D.mannequin, polaroid=D.polaroid, vase=D.vase_flowers, room=D.window_vanity,
                  sprig=lambda l: D.sprig(l, 200, 460, 400, .7, 2, seed=3), hearts=D.hearts_doodle)
    for name, fn in pieces.items():
        layer = Layer(name)
        fn(layer)
        box = bbox_of(layer, 6)
        layer.to_image().crop(box).save(os.path.join(out, name + '.webp'), 'WEBP', quality=86, alpha_quality=90, method=4)
    banner = D.banner()
    banner.to_image().crop(bbox_of(banner, 4)).save(os.path.join(out, 'banner.webp'), 'WEBP', quality=86, alpha_quality=90, method=4)


def rebuild_figures():
    """Redraws only the bodies, faces and hairstyles, leaving the wardrobe alone."""
    path = os.path.join(ASSETS, 'data', 'catalog.json')
    with open(path) as fp:
        data = json.load(fp)
    with mp.Pool(max(os.cpu_count() - 1, 2)) as pool:
        figures = pool.map_async(build_character, range(len(C.CHARACTERS)), chunksize=1)
        hair = pool.map(build_hair, list(PH.STYLES), chunksize=1)
        characters = figures.get()
    remember_placements(characters)
    fresh = {item['id']: item for item in hair + build_painted()}
    data['characters'] = characters
    data['items'] = [fresh.get(item['id'], item) for item in data['items']]
    with open(path, 'w') as fp:
        json.dump(data, fp, indent=1)
    print(f'Redrew {len(characters)} characters and {len(hair)} hairstyles')


def rebuild_clothes():
    """Redraws only the clothes and shoes."""
    path = os.path.join(ASSETS, 'data', 'catalog.json')
    with open(path) as fp:
        data = json.load(fp)
    kinds = ('tops', 'bottoms', 'dresses', 'jackets', 'shoes')
    kinds = [k for k in kinds if k in sys.argv] or kinds
    chosen = [i for i, item in enumerate(C.ALL) if item.category in kinds]
    tailor.body()
    with mp.Pool(max(os.cpu_count() - 1, 2)) as pool:
        fresh = {item['id']: item for item in pool.map(build_item, chosen, chunksize=2)}
    data['items'] = [fresh.get(item['id'], item) for item in data['items']]
    with open(path, 'w') as fp:
        json.dump(data, fp, indent=1)
    print(f'Redrew {len(fresh)} clothes')


def remember_placements(characters):
    for character in characters:
        for key, name in (('body', 'body'), ('baseTop', 'base_top'), ('baseBottom', 'base_bottom')):
            _placed[(character['id'], name)] = character[key]


def main():
    if '--figures' in sys.argv or '--clothes' in sys.argv:
        if '--figures' in sys.argv:
            rebuild_figures()
        if '--clothes' in sys.argv:
            rebuild_clothes()
        return
    for sub in ('characters', 'clothing'):
        shutil.rmtree(os.path.join(ASSETS, sub), ignore_errors=True)
    os.makedirs(os.path.join(ASSETS, 'data'), exist_ok=True)
    build_decor()
    P.prepare()
    with mp.Pool(max(os.cpu_count() - 1, 2)) as pool:
        characters = pool.map(build_character, range(len(C.CHARACTERS)))
        items = pool.map(build_item, range(len(C.ALL)), chunksize=4)
        hair = pool.map(build_hair, list(PH.STYLES))
    remember_placements(characters)
    data = dict(canvas=dict(width=W, height=H), characters=characters, items=items + hair + build_painted())
    with open(os.path.join(ASSETS, 'data', 'catalog.json'), 'w') as fp:
        json.dump(data, fp, indent=1)
    print(f'Wrote {len(items)} items, {len(hair)} hairstyles, {len(characters)} characters')


if __name__ == '__main__':
    main()
