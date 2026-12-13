"""Generate MapLibre SDF glyph PBFs (fontnik-compatible) with PIL + scipy.

Usage: python3 mkglyphs.py OUTDIR
Stacks: "Nunito Regular", "Nunito Bold", "Nunito Italic" — Nunito first,
then Noto Sans, then script fonts for codepoints Nunito lacks.
"""
import os
import sys

import numpy as np
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import distance_transform_edt

SIZE = 24          # em in pixels (MapLibre ONE_EM)
BUF = 3            # glyph border
RADIUS = 8
CUTOFF = 0.25
S = 4              # supersampling for SDF accuracy
HERE = os.path.dirname(os.path.abspath(__file__))

SCRIPTS = ['Arabic.ttf', 'Hebrew.ttf', 'Armenian.ttf', 'Georgian.ttf', 'Thai.ttf', 'Devanagari.ttf']
STACKS = {
    'Nunito Regular': [('Nunito.ttf', 600), ('NotoSans.ttf', 500)] + [(f, 500) for f in SCRIPTS],
    'Nunito Bold': [('Nunito.ttf', 800), ('NotoSans.ttf', 700)] + [(f, 700) for f in SCRIPTS],
    'Nunito Italic': [('Nunito-Italic.ttf', 600), ('NotoSans-Italic.ttf', 500)] + [(f, 500) for f in SCRIPTS],
}
# Ranges drawn by the phone's own CJK font (localIdeographFontFamily)
SKIP = [(0x2E80, 0x9FFF), (0xAC00, 0xD7AF), (0xF900, 0xFAFF), (0xFF00, 0xFFEF)]


def varint(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def zigzag(n):
    return (n << 1) ^ (n >> 31)


def field(num, wire, payload):
    key = varint((num << 3) | wire)
    if wire == 0:
        return key + varint(payload)
    return key + varint(len(payload)) + payload


class Face:
    def __init__(self, path, weight):
        self.cmap = set(TTFont(os.path.join(HERE, path)).getBestCmap().keys())
        self.lo = self._font(path, weight, SIZE)
        self.hi = self._font(path, weight, SIZE * S)
        self.ascent = self.lo.getmetrics()[0]

    @staticmethod
    def _font(path, weight, size):
        f = ImageFont.truetype(os.path.join(HERE, path), size, layout_engine=ImageFont.Layout.BASIC)
        try:
            axes = f.get_variation_axes()
            vals = []
            for a in axes:
                name = a.get('name', b'')
                name = name.decode() if isinstance(name, bytes) else str(name)
                if name.lower().startswith('weight') or a.get('tag') == 'wght':
                    vals.append(max(a['minimum'], min(a['maximum'], weight)))
                else:
                    vals.append(a.get('default', a['maximum']))
            f.set_variation_by_axes(vals)
        except Exception:
            pass
        return f


def glyph_msg(face, cp):
    ch = chr(cp)
    adv = int(round(face.lo.getlength(ch)))
    x0, y0, x1, y1 = face.lo.getbbox(ch, anchor='ls')
    if x1 <= x0 or y1 <= y0:  # пробел и т.п.
        return (field(1, 0, cp) + field(3, 0, 0) + field(4, 0, 0) +
                field(5, 0, zigzag(0)) + field(6, 0, zigzag(0 - face.ascent)) + field(7, 0, adv))
    left, top = int(np.floor(x0)), int(np.floor(-y0))  # y0 < 0 — над базовой линией
    w = int(np.ceil(x1)) - left
    h = int(np.ceil(y1)) + top
    W, H = w + 2 * BUF, h + 2 * BUF
    # hi-res render: origin так, чтобы точка (left, top) попала в (BUF, BUF)
    img = Image.new('L', (W * S, H * S), 0)
    d = ImageDraw.Draw(img)
    d.text(((BUF - left) * S, (BUF + top) * S), ch, font=face.hi, fill=255, anchor='ls')
    m = np.asarray(img) > 127
    out = distance_transform_edt(~m)
    inn = distance_transform_edt(m)
    sd = (out - inn) / S  # >0 снаружи
    # значение в центрах пикселей 24-px сетки
    c = sd[S // 2::S, S // 2::S][:H, :W]
    v = np.clip(255 - 255 * (c / RADIUS + CUTOFF), 0, 255).astype(np.uint8)
    return (field(1, 0, cp) + field(2, 2, v.tobytes()) + field(3, 0, w) + field(4, 0, h) +
            field(5, 0, zigzag(left)) + field(6, 0, zigzag(top - face.ascent)) + field(7, 0, adv))


def main(outdir):
    for name, chain in STACKS.items():
        faces = [Face(p, w) for p, w in chain]
        d = os.path.join(outdir, name)
        os.makedirs(d, exist_ok=True)
        total = 0
        for start in range(0, 65536, 256):
            end = start + 255
            rng = f'{start}-{end}'
            glyphs = b''
            if not any(a <= start and end <= b for a, b in SKIP):
                for cp in range(start, end + 1):
                    if 0xD800 <= cp <= 0xDFFF:
                        continue
                    face = next((f for f in faces if cp in f.cmap), None)
                    if face is None:
                        continue
                    try:
                        glyphs += field(3, 2, glyph_msg(face, cp))
                        total += 1
                    except Exception:
                        pass
            stack = field(1, 2, name.encode()) + field(2, 2, rng.encode()) + glyphs
            with open(os.path.join(d, rng + '.pbf'), 'wb') as fh:
                fh.write(field(1, 2, stack))
        print(name, total, 'glyphs')


if __name__ == '__main__':
    main(sys.argv[1])
