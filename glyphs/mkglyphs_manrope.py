"""Manrope SDF glyphs for the Fogwalk map (Manrope first, Noto Sans fallback).

Usage: python3 mkglyphs_manrope.py FONTDIR OUTDIR
FONTDIR holds static TTFs converted from @fontsource/manrope and @fontsource/noto-sans
(name pattern: manrope-<subset>-<weight>-normal.ttf).
Stacks: "Manrope Medium" (600), "Manrope Bold" (800).
"""
import sys
import mkglyphs as g

SUBSETS = ['latin', 'latin-ext', 'cyrillic', 'cyrillic-ext', 'greek', 'greek-ext', 'vietnamese']


def chain(weight, noto_weight):
    out = [(f'manrope-{s}-{weight}-normal.ttf', weight) for s in SUBSETS]
    out += [(f'noto-sans-{s}-{noto_weight}-normal.ttf', noto_weight) for s in SUBSETS]
    return out


if __name__ == '__main__':
    import os
    fontdir, outdir = sys.argv[1], sys.argv[2]
    g.HERE = fontdir
    stacks = {
        'Manrope Medium': chain(600, 600),
        'Manrope Bold': chain(800, 800),
    }
    for name in stacks:
        stacks[name] = [(p, w) for p, w in stacks[name] if os.path.exists(os.path.join(fontdir, p))]
    g.STACKS = stacks
    g.main(outdir)
