"""The asset library of this project for the sancho renderer, made from nothing but this script.

Everything is original: the characters are R6 dolls with a head mesh, box hair, drawn faces and drawn clothes; the
places are sets of plain parts. Nothing is exported from a game and no third-party picture or model is used.

    python make_library.py OUT_DIR [--font Montserrat-Black.ttf]

Writes OUT_DIR in the layout the renderer reads (library.json, zones/, characters/, images/, meshes/, props/,
lighting/) and three files of this project next to them: rigs.json (body metrics for the engine's core),
zones.json (marks for the autoplan) and world.json (boxes for the solver and the gates).
"""
import json
import math
import os
import shutil
import sys

from PIL import Image, ImageDraw

OUT = os.path.abspath(sys.argv[1])
FONT = sys.argv[sys.argv.index('--font') + 1] if '--font' in sys.argv else None


# ---------------------------------------------------------------- small helpers

def cf(x, y, z, yaw=0.0):
    """Roblox CFrame as 12 numbers: position, then the rotation by rows; yaw in degrees about Y."""
    a = math.radians(yaw)
    c, s = round(math.cos(a), 6), round(math.sin(a), 6)
    return [x, y, z, c, 0, s, 0, 1, 0, -s, 0, c]


def write_json(rel, data):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, 'w', encoding='utf-8') as f:
        json.dump(data, f, separators=(',', ':'))


def save_png(rel, img):
    p = os.path.join(OUT, rel)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    img.save(p, optimize=True)


def shade(c, k):
    return tuple(max(0, min(255, int(round(v * k)))) for v in c)


# ---------------------------------------------------------------- meshes

def lathe_head(n_rings=28, n_seg=48, p=2.6):
    """A rounded barrel: radius by a superellipse of the height. Height 1, diameter 1, front is -Z."""
    pos, nrm, idx = [], [], []
    for i in range(n_rings + 1):
        y = -0.5 + i / n_rings
        t = abs(y / 0.5)
        r = max(0.5 * max(0.0, 1 - t ** p) ** (1 / p), 1e-4)
        for j in range(n_seg + 1):
            a = 2 * math.pi * j / n_seg
            pos += [r * math.sin(a), y, r * math.cos(a)]
            gr = (r / 0.5) ** (p - 1)
            gy = (t ** (p - 1)) * (1 if y >= 0 else -1)
            ln = math.hypot(gr, gy) or 1
            nrm += [gr / ln * math.sin(a), gy / ln, gr / ln * math.cos(a)]
    w = n_seg + 1
    for i in range(n_rings):
        for j in range(n_seg):
            a, b, c, d = i * w + j, i * w + j + 1, (i + 1) * w + j, (i + 1) * w + j + 1
            idx += [a, b, d, a, d, c]
    return {'positions': [round(v, 5) for v in pos], 'normals': [round(v, 4) for v in nrm], 'uvs': None, 'indices': idx}


def boxes_mesh(boxes):
    """One mesh of axis boxes (x0, y0, z0, x1, y1, z1), flat normals."""
    pos, nrm, idx = [], [], []
    faces = [
        ((0, 0, -1), [(1, 0, 0), (0, 0, 0), (0, 1, 0), (1, 1, 0)]),
        ((0, 0, 1), [(0, 0, 1), (1, 0, 1), (1, 1, 1), (0, 1, 1)]),
        ((-1, 0, 0), [(0, 0, 0), (0, 0, 1), (0, 1, 1), (0, 1, 0)]),
        ((1, 0, 0), [(1, 0, 1), (1, 0, 0), (1, 1, 0), (1, 1, 1)]),
        ((0, 1, 0), [(0, 1, 0), (0, 1, 1), (1, 1, 1), (1, 1, 0)]),
        ((0, -1, 0), [(0, 0, 1), (0, 0, 0), (1, 0, 0), (1, 0, 1)]),
    ]
    for (x0, y0, z0, x1, y1, z1) in boxes:
        for n, corners in faces:
            base = len(pos) // 3
            for (cx, cy, cz) in corners:
                pos += [x1 if cx else x0, y1 if cy else y0, z1 if cz else z0]
                nrm += list(n)
            idx += [base, base + 1, base + 2, base, base + 2, base + 3]
    return {'positions': [round(v, 5) for v in pos], 'normals': nrm, 'uvs': None, 'indices': idx}


def bbox_size(boxes):
    lo = [min(b[i] for b in boxes) for i in range(3)]
    hi = [max(b[i + 3] for b in boxes) for i in range(3)]
    return [round(hi[i] - lo[i], 3) for i in range(3)]


# Hair, in the head's own frame: the head is 1.25 wide and 1.25 tall (centre 0), the face looks along -Z.
CROWN = (-0.66, 0.36, -0.64, 0.66, 0.72, 0.68)
HAIR = {
    'short': [CROWN, (-0.66, -0.30, 0.44, 0.66, 0.44, 0.70), (-0.70, -0.05, -0.15, -0.56, 0.44, 0.62), (0.56, -0.05, -0.15, 0.70, 0.44, 0.62),
              (-0.64, 0.24, -0.71, 0.14, 0.50, -0.52), (0.14, 0.34, -0.71, 0.64, 0.50, -0.52)],
    'spiky': [CROWN, (-0.66, -0.20, 0.44, 0.66, 0.44, 0.70), (-0.70, 0.05, -0.15, -0.56, 0.44, 0.62), (0.56, 0.05, -0.15, 0.70, 0.44, 0.62),
              (-0.60, 0.72, -0.50, -0.34, 0.98, -0.20), (-0.20, 0.72, -0.56, 0.08, 1.08, -0.26), (0.26, 0.72, -0.48, 0.54, 0.94, -0.18),
              (-0.50, 0.72, 0.00, -0.22, 1.02, 0.30), (0.02, 0.72, 0.04, 0.32, 1.12, 0.34), (0.36, 0.72, 0.18, 0.62, 0.96, 0.48),
              (-0.30, 0.72, 0.36, 0.00, 0.94, 0.64),
              (-0.62, 0.30, -0.78, -0.36, 0.52, -0.52), (-0.20, 0.26, -0.82, 0.10, 0.52, -0.52), (0.28, 0.32, -0.76, 0.58, 0.52, -0.52)],
    'long': [CROWN, (-0.66, -1.25, 0.40, 0.66, 0.44, 0.72), (-0.72, -1.15, -0.12, -0.56, 0.44, 0.62), (0.56, -1.15, -0.12, 0.72, 0.44, 0.62),
             (-0.64, 0.22, -0.71, -0.06, 0.50, -0.52), (0.06, 0.22, -0.71, 0.64, 0.50, -0.52)],
    'tail': [CROWN, (-0.66, -0.25, 0.44, 0.66, 0.44, 0.70), (-0.70, -0.05, -0.15, -0.56, 0.44, 0.62), (0.56, -0.05, -0.15, 0.70, 0.44, 0.62),
             (-0.64, 0.26, -0.71, 0.64, 0.50, -0.52), (-0.20, 0.10, 0.70, 0.20, 0.46, 0.96), (-0.16, -0.70, 0.86, 0.16, 0.30, 1.14)],
    'flat': [(-0.66, 0.40, -0.64, 0.66, 0.68, 0.68), (-0.66, -0.10, 0.46, 0.66, 0.44, 0.70), (-0.69, 0.12, -0.10, -0.57, 0.44, 0.62), (0.57, 0.12, -0.10, 0.69, 0.44, 0.62),
             (-0.64, 0.36, -0.70, 0.64, 0.50, -0.54)],
    'sides': [(-0.66, -0.25, 0.46, 0.66, 0.30, 0.70), (-0.71, -0.25, -0.20, -0.57, 0.32, 0.62), (0.57, -0.25, -0.20, 0.71, 0.32, 0.62)],
    'bun': [CROWN, (-0.66, -0.35, 0.44, 0.66, 0.44, 0.70), (-0.70, -0.20, -0.15, -0.56, 0.44, 0.62), (0.56, -0.20, -0.15, 0.70, 0.44, 0.62),
            (-0.64, 0.30, -0.71, 0.64, 0.50, -0.52), (-0.28, 0.72, 0.10, 0.28, 1.14, 0.62)],
    'cap': [(-0.68, 0.34, -0.66, 0.68, 0.78, 0.70), (-0.56, 0.30, -1.12, 0.56, 0.40, -0.60)],
    'glasses': [(-0.50, 0.26, -0.69, -0.06, 0.31, -0.63), (-0.50, -0.10, -0.69, -0.06, -0.05, -0.63), (-0.50, -0.10, -0.69, -0.45, 0.31, -0.63), (-0.11, -0.10, -0.69, -0.06, 0.31, -0.63),
                (0.06, 0.26, -0.69, 0.50, 0.31, -0.63), (0.06, -0.10, -0.69, 0.50, -0.05, -0.63), (0.06, -0.10, -0.69, 0.11, 0.31, -0.63), (0.45, -0.10, -0.69, 0.50, 0.31, -0.63),
                (-0.06, 0.12, -0.69, 0.06, 0.17, -0.63), (-0.66, 0.12, -0.66, -0.50, 0.17, 0.30), (0.50, 0.12, -0.66, 0.66, 0.17, 0.30)],
}


# ---------------------------------------------------------------- faces

SS = 2          # supersampling
FACE = 512      # the picture of a face
INK = (30, 24, 28, 255)
WHITE = (255, 255, 255, 255)
MOODS = ('calm', 'joy', 'smirk', 'pride', 'anger', 'fear', 'horror', 'cry', 'confusion', 'w_hold_it_in')


def face_png(mood, style='a'):
    """A face: dark features on a transparent ground. The eyes are two separate opaque blobs at one height, as the
    renderer's eyelids need them; brows stay thinner than the eyes; nothing joins an eye to a brow."""
    w = FACE * SS
    img = Image.new('RGBA', (w, w), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    P = lambda v: v * w

    def ell(cx, cy, rx, ry, fill):
        d.ellipse([P(cx - rx), P(cy - ry), P(cx + rx), P(cy + ry)], fill=fill)

    def stroke(points, width, fill=INK):
        pts = [(P(x), P(y)) for x, y in points]
        d.line(pts, fill=fill, width=int(P(width)), joint='curve')
        r = P(width) / 2
        for x, y in (pts[0], pts[-1]):
            d.ellipse([x - r, y - r, x + r, y + r], fill=fill)

    def curve(x0, x1, y, sag, width, fill=INK, skew=0.0, n=24):
        """a mouth line from x0 to x1 at height y; sag > 0 smiles, < 0 frowns; skew lifts the right end"""
        pts = []
        for i in range(n + 1):
            t = i / n
            pts.append((x0 + (x1 - x0) * t, y + sag * (1 - (2 * t - 1) ** 2) - skew * t))
        stroke(pts, width, fill)

    ex, ey = 0.17, 0.43
    wide = mood in ('fear', 'horror', 'confusion')
    for s in (-1, 1):
        cx = 0.5 + s * ex
        if wide:
            # a white eye with a dark rim and a small pupil: reads as fright
            rx, ry = (0.078, 0.098) if mood == 'horror' else (0.068, 0.086)
            if mood == 'confusion':
                rx, ry = (0.060, 0.076) if s < 0 else (0.070, 0.092)
            ell(cx, ey, rx, ry, INK)
            ell(cx, ey, rx - 0.016, ry - 0.016, WHITE)
            pr = 0.022 if mood == 'horror' else 0.030
            ell(cx + (0.012 if mood == 'confusion' else 0), ey + (0.010 if mood == 'fear' else 0), pr, pr * 1.15, INK)
        elif mood == 'cry':
            ell(cx, ey + 0.012, 0.062, 0.046, INK)
            ell(cx - 0.018, ey - 0.004, 0.016, 0.014, WHITE)
        elif mood == 'w_hold_it_in':
            ell(cx, ey + 0.01, 0.064, 0.030, INK)
        elif mood in ('pride', 'smirk'):
            ell(cx, ey + 0.012, 0.058, 0.056, INK)
            ell(cx - 0.018, ey - 0.012, 0.017, 0.017, WHITE)
        elif mood == 'joy':
            ell(cx, ey, 0.060, 0.078, INK)
            ell(cx - 0.018, ey - 0.030, 0.020, 0.024, WHITE)
            ell(cx + 0.020, ey + 0.030, 0.010, 0.012, WHITE)
        elif mood == 'anger':
            ell(cx, ey + 0.012, 0.056, 0.062, INK)
            ell(cx - s * 0.016, ey - 0.006, 0.014, 0.016, WHITE)
        else:
            ell(cx, ey, 0.056, 0.080, INK)
            ell(cx - 0.018, ey - 0.032, 0.018, 0.022, WHITE)
        if style == 'b' and mood not in ('w_hold_it_in',):
            # lashes at the outer corner (they join the eye's blob)
            for k, (dx, dy) in enumerate(((0.070, -0.050), (0.086, -0.020), (0.084, 0.012))):
                stroke([(cx + s * 0.040, ey - 0.020 + k * 0.016), (cx + s * dx, ey + dy)], 0.012)

    # brows: a gap of clear skin over the eye, thinner than the eye is tall
    brow_w = 0.030 if style in ('c', 'd') else 0.024
    brow_ink = (236, 236, 236, 255) if style == 'd' else INK
    top = ey - (0.150 if wide else 0.125)
    tilt = {'calm': 0.004, 'joy': -0.012, 'smirk': 0.016, 'pride': 0.010, 'anger': 0.052, 'fear': -0.040, 'horror': -0.030, 'cry': -0.046, 'confusion': 0.0, 'w_hold_it_in': 0.030}[mood]
    for s in (-1, 1):
        cx = 0.5 + s * ex
        lift = 0.0
        t = tilt
        if mood == 'confusion':
            lift, t = (-0.030, -0.020) if s > 0 else (0.022, 0.030)
        if mood == 'smirk' and s > 0:
            lift, t = -0.022, -0.006
        inner, outer = (cx - s * 0.070, top + lift + t), (cx + s * 0.070, top + lift - t)
        mid = (cx, top + lift - (0.012 if mood in ('joy', 'calm', 'pride') else 0.0))
        stroke([inner, mid, outer], brow_w, brow_ink)

    # mouth
    my = 0.70
    if mood == 'calm':
        curve(0.41, 0.59, my - 0.02, 0.035, 0.022)
    elif mood == 'joy':
        d.pieslice([P(0.335), P(my - 0.165), P(0.665), P(my + 0.125)], 0, 180, fill=INK)
        d.rectangle([P(0.372), P(my - 0.020), P(0.628), P(my + 0.014)], fill=WHITE)
        d.pieslice([P(0.41), P(my + 0.03), P(0.59), P(my + 0.125)], 0, 180, fill=(226, 92, 108, 255))
    elif mood == 'smirk':
        curve(0.40, 0.62, my - 0.005, 0.030, 0.024, skew=0.050)
    elif mood == 'pride':
        curve(0.36, 0.64, my - 0.045, 0.070, 0.026)
    elif mood == 'anger':
        d.rounded_rectangle([P(0.375), P(my - 0.050), P(0.625), P(my + 0.045)], radius=P(0.030), fill=INK)
        d.rounded_rectangle([P(0.392), P(my - 0.034), P(0.608), P(my + 0.029)], radius=P(0.018), fill=WHITE)
        for k in range(1, 5):
            x = 0.392 + k * (0.608 - 0.392) / 5
            d.line([(P(x), P(my - 0.034)), (P(x), P(my + 0.029))], fill=INK, width=int(P(0.008)))
        d.line([(P(0.392), P(my - 0.002)), (P(0.608), P(my - 0.002))], fill=INK, width=int(P(0.008)))
    elif mood == 'fear':
        pts = [(0.385 + i * 0.023, my + (0.016 if i % 2 else -0.016)) for i in range(11)]
        stroke(pts, 0.020)
        d.polygon([(P(0.80), P(0.24)), (P(0.775), P(0.305)), (P(0.825), P(0.305))], fill=(120, 196, 255, 255))
        ell(0.80, 0.312, 0.026, 0.026, (120, 196, 255, 255))
    elif mood == 'horror':
        ell(0.5, my + 0.015, 0.082, 0.112, INK)
        d.pieslice([P(0.445), P(my + 0.045), P(0.555), P(my + 0.125)], 0, 180, fill=(226, 92, 108, 255))
    elif mood == 'cry':
        d.pieslice([P(0.38), P(my - 0.040), P(0.62), P(my + 0.150)], 180, 360, fill=INK)
        d.rectangle([P(0.38), P(my + 0.050), P(0.62), P(my + 0.058)], fill=INK)
        for s in (-1, 1):
            cx = 0.5 + s * ex
            d.rounded_rectangle([P(cx - 0.020), P(ey + 0.075), P(cx + 0.020), P(ey + 0.30)], radius=P(0.020), fill=(120, 196, 255, 255))
    elif mood == 'confusion':
        pts = [(0.43 + i * 0.020, my + (0.012 if i % 2 else -0.012)) for i in range(8)]
        stroke(pts, 0.020)
    elif mood == 'w_hold_it_in':
        curve(0.455, 0.545, my + 0.01, -0.012, 0.022)
        for s in (-1, 1):
            ell(0.5 + s * 0.235, my - 0.035, 0.070, 0.058, (255, 120, 120, 84))

    # style marks below the eye band
    if style == 'b':
        for s in (-1, 1):
            ell(0.5 + s * 0.27, 0.585, 0.045, 0.028, (255, 110, 130, 80))
    if style in ('c', 'd'):
        col = (236, 236, 236, 255) if style == 'd' else INK
        if mood not in ('joy', 'horror', 'cry', 'anger'):
            d.pieslice([P(0.36), P(0.575), P(0.50), P(0.665)], 180, 360, fill=col)
            d.pieslice([P(0.50), P(0.575), P(0.64), P(0.665)], 180, 360, fill=col)
        else:
            d.rounded_rectangle([P(0.37), P(0.555), P(0.63), P(0.590)], radius=P(0.016), fill=col)
    return img.resize((FACE, FACE), Image.LANCZOS)


# ---------------------------------------------------------------- clothes (the classic 585 x 559 template)

TORSO = {'Front': (231, 74, 128, 128), 'Back': (427, 74, 128, 128), 'Right': (165, 74, 64, 128), 'Left': (361, 74, 64, 128), 'Top': (231, 8, 128, 64), 'Bottom': (231, 204, 128, 64)}
RIGHT = {'Front': (217, 355, 64, 128), 'Right': (151, 355, 64, 128), 'Back': (85, 355, 64, 128), 'Left': (19, 355, 64, 128), 'Top': (217, 289, 64, 64), 'Bottom': (217, 485, 64, 64)}
LEFT = {'Front': (308, 355, 64, 128), 'Left': (374, 355, 64, 128), 'Back': (440, 355, 64, 128), 'Right': (506, 355, 64, 128), 'Top': (308, 289, 64, 64), 'Bottom': (308, 485, 64, 64)}
K = 2


def rect(d, r, fill, y0=0.0, y1=1.0, x0=0.0, x1=1.0):
    x, y, w, h = r
    d.rectangle([(x + w * x0) * K, (y + h * y0) * K, (x + w * x1) * K - 1, (y + h * y1) * K - 1], fill=(*fill, 255))


def poly(d, r, pts, fill):
    x, y, w, h = r
    d.polygon([((x + w * px) * K, (y + h * py) * K) for px, py in pts], fill=(*fill, 255))


def shirt_png(kind, body, trim, mark=None):
    img = Image.new('RGBA', (585 * K, 559 * K), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    dark = shade(body, 0.78)
    sleeve = 0.42 if kind == 'tee' else 1.0
    for r in TORSO.values():
        rect(d, r, body)
    F, B = TORSO['Front'], TORSO['Back']
    for limb in (RIGHT, LEFT):
        for name in ('Front', 'Back', 'Left', 'Right'):
            rect(d, limb[name], body, 0, sleeve)
            if kind == 'tee':
                rect(d, limb[name], trim, sleeve - 0.06, sleeve)
            else:
                rect(d, limb[name], trim if kind in ('jacket', 'hoodie') else dark, 0.90, 1.0)
        rect(d, limb['Top'], body)
        if kind == 'jacket':
            for name in ('Left', 'Right'):
                rect(d, limb[name], trim, 0.0, 0.88, 0.40, 0.60)
    if kind == 'hoodie':
        rect(d, F, dark, 0.56, 0.86, 0.20, 0.80)                       # pocket
        poly(d, F, [(0.30, 0), (0.70, 0), (0.50, 0.20)], dark)         # hood opening
        rect(d, F, trim, 0.16, 0.44, 0.41, 0.44)                        # strings
        rect(d, F, trim, 0.16, 0.44, 0.56, 0.59)
        rect(d, B, dark, 0.0, 0.30, 0.18, 0.82)                         # hood on the back
        for r in (F, B, TORSO['Left'], TORSO['Right']):
            rect(d, r, trim, 0.93, 1.0)
    elif kind == 'tee':
        poly(d, F, [(0.34, 0), (0.66, 0), (0.50, 0.13)], trim)
        for r in (F, B, TORSO['Left'], TORSO['Right']):
            rect(d, r, trim, 0.40, 0.50)
    elif kind == 'jacket':
        rect(d, F, trim, 0.0, 1.0, 0.475, 0.525)                        # zip
        poly(d, F, [(0.26, 0), (0.475, 0), (0.475, 0.26)], trim)       # collar
        poly(d, F, [(0.74, 0), (0.525, 0), (0.525, 0.26)], trim)
        for r in (F, B, TORSO['Left'], TORSO['Right']):
            rect(d, r, trim, 0.90, 1.0)
    elif kind == 'shirt':
        poly(d, F, [(0.30, 0), (0.50, 0.20), (0.40, 0.26)], shade(body, 0.90))
        poly(d, F, [(0.70, 0), (0.50, 0.20), (0.60, 0.26)], shade(body, 0.90))
        poly(d, F, [(0.45, 0.14), (0.55, 0.14), (0.58, 0.62), (0.50, 0.72), (0.42, 0.62)], trim)  # tie
    elif kind == 'cardigan':
        poly(d, F, [(0.34, 0), (0.66, 0), (0.50, 0.46)], trim)          # the shirt under it
        rect(d, F, dark, 0.46, 1.0, 0.485, 0.515)
        for i in range(3):
            x, y, w, h = F
            cx, cy = (x + w * 0.56) * K, (y + h * (0.56 + i * 0.14)) * K
            d.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(*trim, 255))
    if mark:
        x, y, w, h = F
        cx, cy, r = (x + w * 0.5) * K, (y + h * 0.36) * K, w * 0.17 * K
        col = (*mark[1], 255)
        if mark[0] == 'star':
            pts = []
            for i in range(10):
                a = -math.pi / 2 + i * math.pi / 5
                rr = r if i % 2 == 0 else r * 0.42
                pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
            d.polygon(pts, fill=col)
        elif mark[0] == 'bolt':
            d.polygon([(cx + r * 0.25, cy - r), (cx - r * 0.55, cy + r * 0.15), (cx - r * 0.05, cy + r * 0.15), (cx - r * 0.30, cy + r),
                       (cx + r * 0.55, cy - r * 0.20), (cx + r * 0.05, cy - r * 0.20)], fill=col)
        elif mark[0] == 'heart':
            d.ellipse([cx - r, cy - r * 0.8, cx, cy + r * 0.2], fill=col)
            d.ellipse([cx, cy - r * 0.8, cx + r, cy + r * 0.2], fill=col)
            d.polygon([(cx - r * 0.94, cy - r * 0.05), (cx + r * 0.94, cy - r * 0.05), (cx, cy + r)], fill=col)
        elif mark[0] == 'ring':
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col)
            d.ellipse([cx - r * 0.55, cy - r * 0.55, cx + r * 0.55, cy + r * 0.55], fill=(*body, 255))
    return img


def pants_png(body, shoe, skirt=False):
    img = Image.new('RGBA', (585 * K, 559 * K), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for name in ('Front', 'Back', 'Left', 'Right'):
        rect(d, TORSO[name], body, 0.80, 1.0)
        rect(d, TORSO[name], shade(body, 0.70), 0.80, 0.85)             # belt
    rect(d, TORSO['Bottom'], body)
    leg = 0.46 if skirt else 0.86
    for limb in (RIGHT, LEFT):
        for name in ('Front', 'Back', 'Left', 'Right'):
            rect(d, limb[name], body, 0, leg)
            if skirt:
                rect(d, limb[name], shade(body, 0.80), leg - 0.06, leg)
                rect(d, limb[name], (250, 250, 252), 0.66, 0.86)        # socks
            rect(d, limb[name], shoe, 0.86, 1.0)
        rect(d, limb['Top'], body)
        rect(d, limb['Bottom'], shade(shoe, 0.6))
    return img


# ---------------------------------------------------------------- the cast

# role: skin, hair (shape, colour), extra accessories, shirt (kind, body, trim, mark), pants (body, shoe, skirt), face style
CAST = {
    'max':        dict(skin=(255, 206, 160), hair=('short', (86, 54, 32)), shirt=('hoodie', (48, 124, 226), (255, 255, 255), ('star', (255, 214, 64))), pants=((44, 52, 84), (246, 246, 250), False), face='a'),
    'brock':      dict(skin=(238, 176, 128), hair=('spiky', (34, 32, 38)), shirt=('jacket', (206, 44, 48), (24, 24, 28), None), pants=((34, 34, 40), (206, 44, 48), False), face='c0'),
    'dad':        dict(skin=(244, 192, 144), hair=('flat', (70, 46, 30)), shirt=('shirt', (240, 240, 244), (196, 44, 52), None), pants=((66, 72, 92), (44, 34, 28), False), face='c'),
    'sister':     dict(skin=(255, 210, 170), hair=('long', (236, 178, 66)), shirt=('tee', (244, 112, 176), (255, 255, 255), ('heart', (255, 255, 255))), pants=((96, 128, 214), (255, 255, 255), True), face='b'),
    'grandpa':    dict(skin=(240, 190, 152), hair=('sides', (238, 238, 238)), acc=[('glasses', (40, 36, 40))], shirt=('cardigan', (112, 146, 96), (236, 226, 196), None), pants=((120, 98, 76), (64, 44, 32), False), face='d'),
    'schoolgirl': dict(skin=(214, 150, 108), hair=('tail', (52, 34, 28)), shirt=('tee', (120, 86, 200), (255, 232, 120), ('ring', (255, 232, 120))), pants=((60, 60, 84), (250, 250, 252), True), face='b'),
    'schoolboy':  dict(skin=(255, 214, 170), hair=('cap', (46, 160, 110)), shirt=('tee', (250, 170, 50), (255, 255, 255), ('bolt', (255, 255, 255))), pants=((70, 100, 60), (240, 240, 240), False), face='a'),
    'kid':        dict(skin=(160, 108, 76), hair=('short', (30, 26, 26)), shirt=('hoodie', (60, 190, 170), (255, 255, 255), None), pants=((50, 56, 70), (255, 120, 60), False), face='a'),
    'teacher':    dict(skin=(248, 200, 160), hair=('bun', (150, 84, 50)), shirt=('cardigan', (150, 70, 110), (250, 250, 250), None), pants=((60, 60, 70), (40, 40, 46), True), face='b'),
}
FACE_STYLES = {'a': 'a', 'b': 'b', 'c': 'c', 'c0': 'a', 'd': 'd'}
I9 = [1, 0, 0, 0, 1, 0, 0, 0, 1]


def make_cast():
    write_json('meshes/own_head.json', lathe_head())
    for name, boxes in HAIR.items():
        write_json(f'meshes/own_hair-{name}.json', boxes_mesh(boxes))
    for style in sorted(set(FACE_STYLES.values())):
        for mood in MOODS:
            save_png(f'images/own_face-{style}-{mood}.png', face_png(mood, style))
    # a face any character can wear by its key (the breath held in before a shout)
    write_json('faces.json', {'w_hold_it_in': 'own/face-a-w_hold_it_in'})
    rigs = {}
    at = lambda v: [*v, *I9]
    for role, c in CAST.items():
        kind, body, trim, mark = c['shirt']
        save_png(f'images/own_shirt-{role}.png', shirt_png(kind, body, trim, mark))
        save_png(f'images/own_pants-{role}.png', pants_png(*c['pants']))
        style = FACE_STYLES[c['face']]
        acc, extras = [], []
        for shape, colour in [c['hair'], *c.get('acc', [])]:
            size = bbox_size(HAIR[shape])
            acc.append({'name': f'Hair_{shape}', 'attach': 'Head', 'offset': cf(0, 0, 0), 'size': size,
                        'mesh': {'id': f'own/hair-{shape}', 'scale': [1, 1, 1], 'offset': [0, 0, 0]}, 'textureId': None, 'color': list(colour), 'material': 'SmoothPlastic'})
            extras.append({'name': f'Hair_{shape}', 'follow': 'Head', 'rest': at([0, 1.5, 0]), 'size': size})
        write_json(f'characters/{role}.json', {
            'id': role, 'name': role, 'rig': 'R6',
            'bodyColors': {p: list(c['skin']) for p in ('Head', 'Torso', 'Left Arm', 'Right Arm', 'Left Leg', 'Right Leg')},
            'head': {'kind': 'mesh', 'mesh': {'id': 'own/head', 'scale': [1.25, 1.25, 1.25], 'offset': [0, 0, 0]}, 'textureId': None},
            'faces': {m: f'own/face-{style}-{m}' for m in MOODS},
            'defaultFace': 'calm',
            'outfits': {'1': {'shirt': {'image': f'own/shirt-{role}', 'color': [255, 255, 255]}, 'pants': {'image': f'own/pants-{role}', 'color': [255, 255, 255]}, 'tshirt': None, 'accessories': acc}},
        })
        rigs[f'{role}__1'] = {
            'extras': extras, 'torso_size': [2, 2, 1], 'head_size': [2, 1, 1], 'arm_size': [1, 2, 1], 'torso_rel': at([0, 3, 0]),
            'rest': {'Head': at([0, 1.5, 0]), 'Right Arm': at([1.5, 0, 0]), 'Left Arm': at([-1.5, 0, 0]), 'Right Leg': at([0.5, -2, 0]), 'Left Leg': at([-0.5, -2, 0])},
            'head_zone': {'center': [0, 0.07, 0.0], 'size': [1.4, 1.4, 1.4]},
        }
    write_json('rigs.json', {'actors': rigs})


# ---------------------------------------------------------------- places

class Zone:
    """A set of plain parts around its own origin. The actors stand at the origin and look along -Z (towards the lens),
    so everything that should be seen behind them is on the +Z side."""

    def __init__(self, zid, x0, interior=False):
        self.id, self.x0, self.interior = zid, x0, interior
        self.parts, self.lights, self.solid = [], [], []

    def add(self, shape, pos, size, color, material='SmoothPlastic', yaw=0.0, tr=0.0, shadow=True, collide=True, name=None, gui=None):
        p = {'shape': shape, 'cf': cf(self.x0 + pos[0], pos[1], pos[2], yaw), 'size': [float(v) for v in size], 'color': list(color), 'material': material,
             'transparency': tr, 'reflectance': 0, 'castShadow': shadow}
        if gui:
            p['gui'] = [gui]
        self.parts.append(p)
        if collide:
            self.solid.append([name or f'{self.id}{len(self.parts)}', p['cf'], p['size'], tr, True, 'block'])
        return p

    def box(self, pos, size, color, material='SmoothPlastic', **kw):
        return self.add('box', pos, size, color, material, **kw)

    def sign(self, pos, size, text, fg, bg, face='Front', pps=40):
        gui = {'face': face, 'text': text, 'fg': list(fg), 'bg': list(bg), 'font': 'GothamBlack', 'stroke': None, 'pixelsPerStud': pps, 'lit': False}
        return self.add('box', pos, size, bg, 'SmoothPlastic', gui=gui, collide=False)

    def light(self, pos, color, brightness, rng, kind='point'):
        self.lights.append({'kind': kind, 'cf': cf(self.x0 + pos[0], pos[1], pos[2]), 'size': [1, 1, 1], 'color': list(color), 'brightness': brightness, 'range': rng,
                            'shadows': False, 'path': f'{self.id}.Light{len(self.lights) + 1}'})

    def bounds(self):
        return {'min': [self.x0 - 130, -3, -90], 'max': [self.x0 + 130, 140, 150]}

    def write(self):
        write_json(f'zones/{self.id}.json', {'id': self.id, 'source': {'place': 'own:sets'}, 'bounds': self.bounds(), 'parts': self.parts})
        if self.lights:
            write_json(f'zones/{self.id}.lights.json', self.lights)
        return {'id': self.id, 'chunk': self.id, 'center': [self.x0, 0, 0], 'bounds': self.bounds(), 'parts': len(self.parts), 'kind': self.id,
                'light': 'day+warm-interior' if self.interior else 'day'}


def tree(z, x, zz, h=7.0, crown=(70, 170, 84)):
    z.add('cylinderY', (x, h / 2, zz), (1.3, h, 1.3), (120, 84, 56), 'Wood')
    z.add('ball', (x, h + 1.6, zz), (7, 7, 7), crown, 'Grass', collide=False)
    z.add('ball', (x - 2.2, h + 0.2, zz + 0.8), (5, 5, 5), shade(crown, 0.92), 'Grass', collide=False)
    z.add('ball', (x + 2.4, h + 0.4, zz - 0.6), (5.2, 5.2, 5.2), shade(crown, 1.06), 'Grass', collide=False)


def clouds(z, seed=0):
    for i, (x, y, zz, s) in enumerate(((-60, 78, 150, 26), (-10, 92, 170, 34), (48, 74, 160, 24), (90, 96, 150, 30), (-100, 100, 140, 28))):
        x += (seed * 37) % 23 - 11
        z.add('ball', (x, y, zz), (s, s * 0.5, s * 0.5), (255, 255, 255), 'SmoothPlastic', shadow=False, collide=False)
        z.add('ball', (x + s * 0.4, y - 2, zz), (s * 0.7, s * 0.36, s * 0.4), (250, 252, 255), 'SmoothPlastic', shadow=False, collide=False)


def building(z, x, zz, w, h, depth, wall, rows, cols, win=(150, 214, 244), trim=(250, 250, 250), door=None, material='SmoothPlastic'):
    z.box((x, h / 2, zz + depth / 2), (w, h, depth), wall, material)
    z.box((x, h + 0.4, zz + depth / 2), (w + 1.2, 0.8, depth + 1.2), trim)
    y0, y1 = (7.5 if door else 4.0), h - 3.0
    for r in range(rows):
        y = y0 + (y1 - y0) * (r / max(1, rows - 1)) if rows > 1 else (y0 + y1) / 2
        for c in range(cols):
            wx = x - w / 2 + (c + 0.5) * w / cols
            z.box((wx, y, zz - 0.12), (w / cols * 0.58, 3.0, 0.3), trim, collide=False)
            z.box((wx, y, zz - 0.22), (w / cols * 0.48, 2.5, 0.3), win, 'Glass', tr=0.15, collide=False)
    if door:
        z.box((x, 3.0, zz - 0.15), (4.6, 6.0, 0.4), trim, collide=False)
        z.box((x, 2.8, zz - 0.28), (3.8, 5.6, 0.4), door, collide=False)
        z.box((x, 6.6, zz - 1.4), (7.0, 0.4, 3.0), door, collide=False)


def make_street(x0):
    z = Zone('street', x0)
    z.box((0, -0.5, -12), (220, 1, 40), (188, 188, 194), 'Concrete', name='Ground')           # the pavement the actors stand on
    for i in range(-13, 14):
        z.box((i * 8, 0.01, -12), (0.12, 0.02, 40), (160, 160, 168), 'Concrete', shadow=False, collide=False)
    z.box((0, 0.02, 7.2), (220, 0.06, 1.2), (150, 150, 158), 'Concrete', collide=False)        # kerb
    z.box((0, -0.65, 18), (220, 1, 20), (70, 72, 80), 'Concrete', name='Road')
    for i in range(-10, 11):
        z.box((i * 10, -0.14, 18), (5, 0.02, 0.5), (250, 220, 90), 'SmoothPlastic', shadow=False, collide=False)
    z.box((0, -0.5, 33), (220, 1, 10), (188, 188, 194), 'Concrete')
    cols = [((244, 180, 120), 30), ((132, 190, 232), 52), ((250, 224, 150), 38), ((226, 130, 120), 62), ((170, 214, 170), 34), ((196, 170, 232), 48), ((250, 200, 170), 40)]
    x = -84
    for i, (wall, h) in enumerate(cols):
        w = 24
        building(z, x + w / 2, 38, w - 1.2, h, 18, wall, max(2, int(h // 9)), 3, door=shade(wall, 0.55))
        x += w
    # a bus on the road, to the left of the actors
    bx, bz = -15, 15
    z.box((bx, 3.2, bz), (20, 5.2, 5.6), (255, 196, 40), name='Bus')
    z.box((bx, 0.9, bz), (20.2, 1.0, 5.8), (40, 40, 48), collide=False)
    z.box((bx, 4.3, bz - 2.85), (17, 2.0, 0.2), (150, 214, 244), 'Glass', tr=0.1, collide=False)
    z.box((bx + 10.05, 4.0, bz), (0.2, 2.6, 4.8), (150, 214, 244), 'Glass', tr=0.1, collide=False)
    z.box((bx, 2.2, bz - 2.86), (20, 0.5, 0.2), (40, 40, 48), collide=False)
    for wx in (-6.5, 6.5):
        for wz in (-2.6, 2.6):
            z.add('cylinder', (bx + wx, 0.75, bz + wz), (0.9, 2.2, 2.2), (30, 30, 34), yaw=90, collide=False)
    z.sign((bx - 4, 5.2, bz - 2.9), (6, 1.0, 0.1), 'CITY BUS', (255, 255, 255), (40, 40, 48))
    # the stop: a shelter to the right
    sx, sz = 11, 4.2
    for dx in (-3.4, 3.4):
        z.box((sx + dx, 4.0, sz + 1.3), (0.35, 8.0, 0.35), (60, 66, 80))
    z.box((sx, 8.1, sz + 0.2), (8.2, 0.35, 3.6), (40, 110, 200))
    z.box((sx, 4.4, sz + 1.4), (6.6, 5.6, 0.15), (170, 220, 245), 'Glass', tr=0.45, collide=False)
    z.box((sx, 1.3, sz + 0.6), (6.0, 0.35, 1.3), (230, 140, 60))
    z.box((sx + 5.2, 5.0, sz), (0.3, 10.0, 0.3), (60, 66, 80))
    z.sign((sx + 5.2, 10.4, sz - 0.1), (3.2, 1.6, 0.2), 'BUS', (255, 255, 255), (40, 110, 200))
    for lx in (-30, 26):
        z.box((lx, 7.0, 5.6), (0.45, 14.0, 0.45), (60, 66, 80))
        z.box((lx, 13.9, 4.2), (0.45, 0.35, 3.2), (60, 66, 80), collide=False)
        z.box((lx, 13.5, 2.9), (1.4, 0.4, 1.0), (255, 244, 200), 'Neon', collide=False)
    tree(z, -40, 3.5)
    tree(z, 36, 3.0, 8.0, (86, 180, 96))
    z.add('cylinderY', (4.4, 0.9, 6.2), (0.9, 1.8, 0.9), (226, 52, 52))
    z.add('ball', (4.4, 2.0, 6.2), (1.0, 1.0, 1.0), (226, 52, 52), collide=False)
    clouds(z, 1)
    return z


def make_school(x0):
    z = Zone('school', x0)
    z.box((0, -0.55, 0), (240, 1, 200), (96, 184, 98), 'Grass', name='Grass')
    z.box((0, -0.5, -8), (46, 1, 64), (214, 206, 190), 'Concrete', name='Ground')             # the yard the actors stand on
    for i in range(-5, 6):
        z.box((i * 4, 0.01, -8), (0.1, 0.02, 64), (190, 182, 168), 'Concrete', shadow=False, collide=False)
    # the school
    bz = 30
    z.box((0, 14, bz + 12), (92, 28, 24), (190, 88, 66), 'Brick', name='School')
    z.box((0, 28.5, bz + 12), (94, 1.0, 26), (250, 246, 236))
    z.box((0, 33, bz + 12), (30, 9, 24), (190, 88, 66), 'Brick')
    z.box((0, 38, bz + 12), (32, 1.0, 26), (250, 246, 236))
    z.add('cylinder', (0, 33.4, bz - 0.1), (0.5, 6.0, 6.0), (250, 250, 250), yaw=90, collide=False)   # the clock
    z.box((0, 34.4, bz - 0.45), (0.3, 2.2, 0.1), (30, 30, 34), collide=False)
    z.box((0.9, 33.4, bz - 0.45), (1.8, 0.3, 0.1), (30, 30, 34), collide=False)
    for r, y in enumerate((8.5, 19.5)):
        for c in range(10):
            wx = -41 + c * 9.1
            if abs(wx) < 8 and r == 0:
                continue
            z.box((wx, y, bz - 0.12), (5.4, 5.6, 0.3), (250, 246, 236), collide=False)
            z.box((wx, y, bz - 0.24), (4.6, 4.8, 0.3), (150, 214, 244), 'Glass', tr=0.15, collide=False)
            z.box((wx, y, bz - 0.34), (0.3, 4.8, 0.2), (250, 246, 236), collide=False)
    # the entrance: steps, columns, doors and the name of the school
    for i in range(3):
        z.box((0, 0.3 + i * 0.6, bz - 2.2 - (2 - i) * 1.2), (18, 0.6, 1.2 + (2 - i) * 2.4), (226, 220, 206), 'Concrete')
    for dx in (-7.4, 7.4):
        z.add('cylinderY', (dx, 7.4, bz - 3.0), (1.5, 11.2, 1.5), (250, 246, 236))
    z.box((0, 13.4, bz - 2.4), (19, 1.2, 4.6), (250, 246, 236))
    z.box((0, 6.0, bz - 0.2), (10, 8.4, 0.4), (250, 246, 236), collide=False)
    for dx in (-2.3, 2.3):
        z.box((dx, 5.6, bz - 0.36), (4.2, 7.6, 0.4), (52, 104, 190), collide=False)
        z.box((dx, 7.4, bz - 0.5), (2.8, 2.6, 0.3), (150, 214, 244), 'Glass', tr=0.15, collide=False)
    z.sign((0, 16.4, bz - 2.5), (17, 3.4, 0.4), 'SCHOOL', (255, 255, 255), (40, 62, 110))
    z.box((-24, 10, 22), (0.4, 20, 0.4), (220, 220, 226))
    z.box((-21.4, 18.2, 22), (4.8, 3.0, 0.15), (226, 60, 60), collide=False)
    # lunch tables
    for tx, tz in ((-13, 9), (13.5, 11)):
        z.box((tx, 2.5, tz), (8, 0.35, 3.4), (190, 134, 84), 'Wood')
        for dz in (-2.6, 2.6):
            z.box((tx, 1.4, tz + dz), (8, 0.3, 1.2), (190, 134, 84), 'Wood')
        for dx in (-3.2, 3.2):
            z.box((tx + dx, 1.25, tz), (0.4, 2.5, 5.6), (120, 124, 134), collide=False)
        z.box((tx - 1.6, 2.9, tz), (1.6, 0.3, 1.2), (236, 70, 70), collide=False)
        z.box((tx + 1.4, 2.95, tz + 0.3), (1.2, 0.4, 1.0), (70, 140, 236), collide=False)
    # a hoop, a fence, trees
    z.box((27, 6.5, 16), (0.5, 13, 0.5), (90, 94, 104))
    z.box((27, 12, 15.4), (6, 4.2, 0.3), (250, 250, 250))
    z.box((27, 11.4, 15.2), (2.4, 1.8, 0.1), (236, 80, 60), collide=False)
    z.box((27, 10.3, 14.3), (2.0, 0.2, 1.8), (240, 110, 50), collide=False)
    for fx in range(-60, 61, 6):
        if abs(fx) > 26:
            z.box((fx, 2.2, 26), (0.5, 4.4, 0.5), (250, 250, 250))
    for sgn in (-1, 1):
        z.box((sgn * 44, 3.6, 26), (34, 0.5, 0.3), (250, 250, 250), collide=False)
        z.box((sgn * 44, 1.6, 26), (34, 0.5, 0.3), (250, 250, 250), collide=False)
    tree(z, -34, 14, 8.0)
    tree(z, 38, 20, 9.0, (86, 180, 96))
    tree(z, -52, 34, 10.0, (60, 160, 80))
    clouds(z, 2)
    return z


def make_home(x0):
    z = Zone('home', x0, interior=True)
    wall, floor = (240, 224, 196), (184, 132, 86)
    z.box((0, -0.5, -8), (48, 1, 68), floor, 'WoodPlanks', name='Ground')
    for i in range(-5, 6):
        z.box((i * 4, 0.01, -8), (0.08, 0.02, 68), shade(floor, 0.84), shadow=False, collide=False)
    z.box((0, 8, 14.5), (48, 16, 1), wall, name='WallBack')
    z.box((-24.5, 8, -8), (1, 16, 68), shade(wall, 0.94), name='WallLeft')
    z.box((24.5, 8, -8), (1, 16, 68), shade(wall, 0.94), name='WallRight')
    z.box((0, 16.5, -8), (50, 1, 70), (250, 248, 244), name='Ceiling', collide=False)
    z.box((0, 0.6, 13.9), (48, 1.2, 0.3), (250, 248, 244), collide=False)                      # skirting
    # a window with the night behind it
    z.box((0, 9.4, 13.95), (13, 8.2, 0.3), (250, 248, 244), collide=False)
    z.box((0, 9.4, 13.85), (12, 7.2, 0.3), (28, 40, 96), 'Neon', collide=False)
    z.box((0, 9.4, 13.72), (0.4, 7.2, 0.2), (250, 248, 244), collide=False)
    z.box((0, 9.4, 13.72), (12, 0.4, 0.2), (250, 248, 244), collide=False)
    z.add('cylinder', (3.4, 11.4, 13.74), (0.2, 1.9, 1.9), (255, 250, 214), 'Neon', yaw=90, collide=False)   # the moon
    for sx, sy in ((-4.2, 11.8), (-2.0, 10.3), (-4.8, 8.6), (1.6, 8.0), (4.6, 8.8)):
        z.box((sx, sy, 13.74), (0.22, 0.22, 0.2), (255, 255, 240), 'Neon', collide=False)
    for dx in (-7.6, 7.6):
        z.box((dx, 9.4, 13.5), (2.4, 9.4, 0.5), (196, 70, 70), 'Fabric', collide=False)        # curtains
    # sofa, armchair, rug
    z.box((-12, 1.3, 11.4), (12, 1.6, 4.6), (60, 150, 160), 'Fabric', name='Sofa')
    z.box((-12, 3.6, 13.2), (12, 3.6, 1.2), (52, 134, 144), 'Fabric')
    for dx in (-6.6, 6.6):
        z.box((-12 + dx, 2.4, 11.4), (1.2, 2.6, 4.6), (52, 134, 144), 'Fabric')
    z.box((-14.5, 2.6, 11.0), (2.6, 1.0, 2.6), (250, 210, 110), 'Fabric', collide=False)
    z.box((-9.6, 2.6, 11.2), (2.4, 1.0, 2.4), (236, 110, 110), 'Fabric', collide=False)
    z.box((12.5, 1.3, 11.2), (5.4, 1.6, 4.6), (150, 96, 64), 'Fabric', name='Armchair')
    z.box((12.5, 3.8, 13.0), (5.4, 4.0, 1.2), (136, 86, 56), 'Fabric')
    for dx in (-3.1, 3.1):
        z.box((12.5 + dx, 2.5, 11.2), (1.0, 2.8, 4.6), (136, 86, 56), 'Fabric')
    z.box((0, 0.04, 1), (22, 0.08, 13), (200, 70, 76), 'Fabric', shadow=False, collide=False)
    z.box((0, 0.06, 1), (18, 0.08, 9), (238, 206, 150), 'Fabric', shadow=False, collide=False)
    # shelves with books, a floor lamp, pictures
    z.box((20.5, 5.5, 12.6), (5.6, 11, 2.2), (150, 100, 64), 'Wood', name='Shelf')
    for r in range(4):
        y = 1.8 + r * 2.5
        xs = 18.4
        for k, col in enumerate(((220, 70, 70), (70, 130, 220), (240, 190, 70), (90, 180, 110), (170, 100, 200), (236, 130, 60))):
            wdt = 0.5 + ((k * 7 + r * 3) % 4) * 0.12
            z.box((xs + wdt / 2, y + 0.75, 11.3), (wdt, 1.5 + ((k + r) % 3) * 0.2, 0.5), col, collide=False)
            xs += wdt + 0.08
    z.box((-21, 5.2, 11.5), (0.4, 10.4, 0.4), (70, 60, 56))
    z.add('cylinderY', (-21, 0.25, 11.5), (2.4, 0.5, 2.4), (70, 60, 56), collide=False)
    z.add('cylinderY', (-21, 10.8, 11.5), (3.4, 2.6, 3.4), (255, 226, 160), 'Neon', collide=False)
    for px, pc in ((-12, (120, 180, 220)), (12.5, (240, 200, 120))):
        z.box((px, 10.2, 13.9), (5.0, 3.8, 0.3), (120, 84, 56), collide=False)
        z.box((px, 10.2, 13.8), (4.2, 3.0, 0.3), pc, collide=False)
        z.box((px - 0.8, 9.6, 13.72), (1.6, 1.2, 0.2), shade(pc, 0.7), collide=False)
    z.add('cylinderY', (0, 15.7, 0), (5.0, 0.6, 5.0), (255, 240, 200), 'Neon', collide=False)
    z.light((0, 13.5, 0), (255, 232, 196), 2.6, 60)
    z.light((-19, 9.5, 9), (255, 214, 150), 2.0, 34)
    z.light((0, 8, -14), (255, 236, 210), 1.6, 50)
    return z


def make_office(x0):
    z = Zone('office', x0, interior=True)
    dark, floor = (40, 46, 66), (58, 64, 88)
    z.box((0, -0.5, -8), (52, 1, 68), floor, 'Slate', name='Ground')
    for i in range(-6, 7):
        z.box((i * 4, 0.01, -8), (0.14, 0.02, 68), (40, 210, 230), 'Neon', shadow=False, collide=False)
    for k in range(-10, 7):
        z.box((0, 0.01, k * 4), (52, 0.02, 0.14), (40, 210, 230), 'Neon', shadow=False, collide=False)
    z.box((0, 9, 15.5), (52, 18, 1), dark, name='WallBack')
    z.box((-26.5, 9, -8), (1, 18, 68), shade(dark, 0.9), name='WallLeft')
    z.box((26.5, 9, -8), (1, 18, 68), shade(dark, 0.9), name='WallRight')
    z.box((0, 18.5, -8), (54, 1, 70), (30, 34, 50), name='Ceiling', collide=False)
    # the machine: a desk of buttons and a screen as large as the wall
    z.box((0, 2.0, 11.8), (22, 4.0, 5.0), (120, 128, 150), 'Metal', name='Console')
    z.box((0, 4.2, 10.6), (22, 0.5, 3.0), (150, 158, 180), 'Metal', collide=False)
    cols = ((255, 70, 70), (70, 230, 120), (255, 214, 64), (70, 160, 255), (255, 120, 220))
    for i in range(18):
        z.box((-9.6 + i * 1.13, 4.6, 10.2 + (i % 3) * 0.5), (0.6, 0.3, 0.5), cols[(i * 2 + i // 3) % 5], 'Neon', shadow=False, collide=False)
    z.box((0, 11.2, 14.7), (26, 11.6, 0.8), (22, 24, 34), name='ScreenFrame')
    z.box((0, 11.2, 14.2), (24, 10.0, 0.3), (24, 190, 214), 'Neon', shadow=False, collide=False)
    z.sign((0, 14.4, 14.0), (20, 2.4, 0.1), 'LEVEL ARCHIVE', (255, 255, 255), (16, 120, 150), pps=30)
    for r in range(4):
        for c in range(9):
            if (r * 9 + c) % 4 == 1:
                continue
            z.box((-8.8 + c * 2.2, 11.6 - r * 1.5, 14.0), (1.5, 0.8, 0.1), (200, 250, 255), 'Neon', shadow=False, collide=False)
    # racks with small lights, pipes
    for sgn in (-1, 1):
        for k in range(3):
            rx, rz = sgn * (17.5 + k * 3.2), 12.4 - k * 5.4
            z.box((rx, 6.0, rz), (2.8, 12, 3.4), (30, 34, 48), 'Metal')
            for j in range(7):
                z.box((rx - sgn * 0.5, 2.0 + j * 1.5, rz - 1.74), (1.4, 0.3, 0.1), cols[(j + k) % 5], 'Neon', shadow=False, collide=False)
        z.add('cylinder', (sgn * 13.4, 16.6, 4), (40, 1.2, 1.2), (90, 98, 120), 'Metal', yaw=90, collide=False)
    z.add('cylinderY', (0, 17.7, 0), (6.0, 0.5, 6.0), (190, 240, 255), 'Neon', collide=False)
    z.light((0, 10, 6), (140, 232, 255), 3.0, 46)
    z.light((0, 15, -4), (220, 236, 255), 2.2, 60)
    z.light((0, 7, -16), (200, 220, 255), 1.4, 50)
    return z


# ---------------------------------------------------------------- props (parts about the pivot in the hand)

def prop(parts):
    out = []
    for shape, pos, size, color, material in parts:
        out.append({'shape': shape, 'cf': cf(*pos), 'size': list(size), 'color': list(color), 'material': material, 'transparency': 0, 'reflectance': 0, 'castShadow': True})
    return {'parts': out}


def make_props():
    gold = (240, 196, 70)
    write_json('props/key.json', prop([
        ('cylinder', (0, 0.55, 0), (0.16, 0.7, 0.7), gold, 'Metal'),
        ('box', (0, -0.15, 0), (0.14, 1.0, 0.2), gold, 'Metal'),
        ('box', (0, -0.50, 0.16), (0.14, 0.16, 0.3), gold, 'Metal'),
        ('box', (0, -0.26, 0.14), (0.14, 0.14, 0.24), gold, 'Metal'),
    ]))
    write_json('props/lunch.json', prop([
        ('box', (0, 0, 0), (1.1, 0.7, 0.8), (236, 80, 70), 'SmoothPlastic'),
        ('box', (0, 0.42, 0), (1.14, 0.14, 0.84), (250, 250, 250), 'SmoothPlastic'),
        ('box', (0, 0.62, 0), (0.5, 0.26, 0.12), (250, 250, 250), 'SmoothPlastic'),
    ]))
    write_json('props/book.json', prop([
        ('box', (0, 0, 0), (0.9, 1.2, 0.22), (70, 130, 220), 'SmoothPlastic'),
        ('box', (0.02, 0, 0), (0.86, 1.1, 0.16), (250, 250, 246), 'SmoothPlastic'),
    ]))
    write_json('props/phone.json', prop([
        ('box', (0, 0, 0), (0.12, 1.0, 0.56), (30, 32, 40), 'SmoothPlastic'),
        ('box', (-0.07, 0.02, 0), (0.02, 0.86, 0.48), (90, 200, 255), 'Neon'),
    ]))
    write_json('props/rock.json', prop([
        ('ball', (0, 0.1, 0), (1.3, 1.1, 1.2), (128, 124, 120), 'Slate'),
        ('ball', (0.1, 0.45, 0.2), (0.8, 0.6, 0.7), (140, 136, 130), 'Slate'),
    ]))
    # how the engine's core holds them (a prop of the place: scaled with the actor, its pivot past the fingertips)
    return {
        'rock': {'scale': 1, 'box_center': [0, 0.2, 0], 'box_size': [1.3, 1.3, 1.2], 'grip': None, 'hold': True},
        'phone': {'scale': 1, 'box_center': [0, 0, 0], 'box_size': [0.12, 1.0, 0.56], 'grip': None, 'hold': True},
        'key': {'scale': 1, 'box_center': [0, 0, 0.05], 'box_size': [0.16, 1.5, 0.7], 'grip': None, 'hold': True},
        'lunch': {'scale': 1, 'box_center': [0, 0.1, 0], 'box_size': [1.14, 0.96, 0.84], 'grip': None, 'hold': True},
        'book': {'scale': 1, 'box_center': [0, 0, 0], 'box_size': [0.9, 1.2, 0.22], 'grip': None, 'hold': True},
    }


# ---------------------------------------------------------------- library

def main():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    os.makedirs(OUT)
    make_cast()
    zones = [make_street(0), make_school(1000), make_home(2000), make_office(3000)]
    write_json('zones/index.json', [z.write() for z in zones])
    write_json('zones.json', {z.id: {'origin': [z.x0, 0, 0], 'floor': 0, 'marks': {'center': {'pos': [z.x0, 0, 0], 'yaw': 0}}} for z in zones})
    write_json('world.json', {'place': 'own-sets', 'parts': [p for z in zones for p in z.solid]})
    write_json('wh-props.json', make_props())
    # the light of the place: the sun stands on the lens' side, so faces are lit; no sky pictures, so the fill comes
    # from the two ambient lights (raised in look.tune) and not from an environment map
    write_json('lighting/day.json', {
        'preset': 'day', 'sunDirection': [-0.38, 0.72, -0.58], 'brightness': 3, 'ambient': [150, 150, 156], 'outdoorAmbient': [168, 176, 190],
        'exposure': 0, 'envDiffuse': 0.5, 'envSpecular': 0.3, 'shadowSoftness': 0.2, 'clockTime': 14,
        'colorCorrection': [{'brightness': 0.02, 'contrast': 0.12, 'saturation': 0.22, 'tint': [255, 246, 232]}],
        'skyGradient': [[-10, 222, 238, 250], [0, 200, 228, 250], [12, 150, 204, 250], [40, 92, 166, 244], [90, 58, 132, 232]],
        'sunDisc': {'radius': 2.2, 'edge': 0.8, 'color': [255, 250, 230]},
        'bloom': {'intensity': 0.3, 'size': 24, 'threshold': 1.25},
    })
    write_json('library.json', {'zoneIndex': 'zones/index.json', 'lighting': 'lighting/day.json', 'look': {'tune': {'hemi': 1.9, 'ambient': 1.15}}})
    if FONT:
        os.makedirs(os.path.join(OUT, 'fonts'), exist_ok=True)
        shutil.copy(FONT, os.path.join(OUT, 'fonts', 'Montserrat-Black.ttf'))
        lic = os.path.join(os.path.dirname(FONT), 'Montserrat-OFL.txt')
        if os.path.exists(lic):
            shutil.copy(lic, os.path.join(OUT, 'fonts', 'Montserrat-OFL.txt'))
    n = sum(len(z.parts) for z in zones)
    print(f'library: {OUT}: {len(CAST)} characters, {len(zones)} places, {n} parts')


main()
