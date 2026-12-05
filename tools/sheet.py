"""Lay PNG stills out on contact sheets with their names.

    python sheet.py STILLS_DIR OUT_PREFIX [--cols 9] [--cell 200] [--per 54] [--crop top|none]
"""
import glob
import os
import sys

from PIL import Image, ImageDraw


def arg(name, default):
    return type(default)(sys.argv[sys.argv.index(name) + 1]) if name in sys.argv else default


src, out = sys.argv[1], sys.argv[2]
cols, cell, per, crop = arg('--cols', 9), arg('--cell', 200), arg('--per', 54), arg('--crop', 'none')
files = sorted(glob.glob(os.path.join(src, '*.png')))
for page in range(0, len(files), per):
    chunk = files[page:page + per]
    first = Image.open(chunk[0])
    w, h = first.size
    if crop == 'top':
        h = int(h * 0.62)
    ch = int(cell * h / w)
    rows = (len(chunk) + cols - 1) // cols
    sheet = Image.new('RGB', (cols * cell, rows * (ch + 14)), (24, 24, 28))
    d = ImageDraw.Draw(sheet)
    for i, f in enumerate(chunk):
        im = Image.open(f).convert('RGB')
        if crop == 'top':
            im = im.crop((0, 0, w, h))
        im = im.resize((cell, ch), Image.LANCZOS)
        x, y = (i % cols) * cell, (i // cols) * (ch + 14)
        sheet.paste(im, (x, y))
        d.text((x + 3, y + ch + 1), os.path.basename(f)[4:-4][:32], fill=(235, 235, 235))
    name = f'{out}-{page // per + 1}.jpg'
    sheet.save(name, quality=88)
    print(name, sheet.size)
