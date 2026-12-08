#!/usr/bin/env python3
"""EXTREME / MUTANT LEAGUE title lettering in the Hockey logo's own style.

Letters E, T and M are cut from the game's MUTANT LEAGUE logo (Hockey title
picture, palette line 1). X and R do not exist in the logo, so they are drawn
as masks and shaded with the same rules the logo uses: flat red fill (17),
dark red rim (19 top/left, 20 bottom/right), a 180-red inner shade on the
lower/right side (18), one white shine pixel (21) near the top-left of a
stroke, and blood drips hanging from bottom edges.
Values are palette indices: line 1 * 16 + color."""
import numpy as np
from PIL import Image, ImageDraw

RED, SHADE, RIM, DARK, SHINE = 17, 18, 19, 20, 21

def cut(L, x0, x1, y0=8, y1=62, keep=None):
    a = L[y0:y1, x0:x1].copy()
    if keep is not None:
        yy, xx = np.mgrid[y0:y1, x0:x1]
        a[~keep(xx, yy)] = 0
    return a

def letters_from_logo(L):
    E = cut(L, 282, 306)
    M = cut(L, 14, 54)
    T = cut(L, 129, 158, keep=lambda x, y: (x >= 135) | ((y < 16) & (x >= 131)))
    return E, M, T

def _h(x, y, k=0):
    return ((x * 73856093) ^ (y * 19349663) ^ (k * 83492791)) % 100

def shade(mask, shines=()):
    """Shade a letter mask the way the logo is shaded (measured from the
    original letters): straight edges stay soft (180 red, some flat red,
    a few 108), stair-step corners go 108 with some 36, the inside is flat
    red with a 180 band two pixels in from the lower/right side."""
    h, w = mask.shape; out = np.zeros((h, w), np.int16)
    def m(y, x): return 0 <= y < h and 0 <= x < w and mask[y, x]
    for y in range(h):
        for x in range(w):
            if not mask[y, x]: continue
            T, B, Lf, R = not m(y - 1, x), not m(y + 1, x), not m(y, x - 1), not m(y, x + 1)
            n = T + B + Lf + R; r = _h(x, y)
            if n >= 3: out[y, x] = DARK
            elif n == 2: out[y, x] = DARK if r < 20 else (RIM if r < 88 else SHADE)
            elif n == 1:
                if B or R: out[y, x] = SHADE if r < 45 else (RIM if r < 80 else RED)
                else: out[y, x] = SHADE if r < 50 else (RED if r < 82 else RIM)
            elif (not m(y + 2, x) or not m(y, x + 2)) and r < 18: out[y, x] = SHADE
            else: out[y, x] = RED
    for (y, x) in shines:
        out[y, x] = SHINE
    return out

def brush_mask(h, w, strokes, lean=0.12, ss=4):
    """Variable-width strokes: each stroke is [(x, y, width), ...]; the pen is
    a disc swept along the path. Leans right like the hand-lettered logo."""
    im = Image.new('L', (w * ss, h * ss), 0); d = ImageDraw.Draw(im)
    for pts in strokes:
        for (x0, y0, w0), (x1, y1, w1) in zip(pts, pts[1:]):
            steps = int(max(abs(x1 - x0), abs(y1 - y0)) * 4) + 1
            for i in range(steps + 1):
                f = i / steps; x = x0 + (x1 - x0) * f; y = y0 + (y1 - y0) * f; r = (w0 + (w1 - w0) * f) / 2
                x += (36 - y) * lean
                d.ellipse([(x - r) * ss, (y - r) * ss, (x + r) * ss, (y + r) * ss], fill=255)
    im = im.resize((w, h), Image.BOX)
    return np.asarray(im) > 120

def drip(a, x, y, length):
    """Hang a drip from the first letter pixel above (x, y), like the logo's:
    a two-pixel streak (dark left, red right) ending in a round drop."""
    while y > 0 and a[y - 1, x] == 0: y -= 1
    for k in range(length):
        yy = y + k
        if yy + 3 >= a.shape[0]: return
        a[yy, x] = RIM if k < length - 2 else DARK
        a[yy, x + 1] = RED if k < length - 3 else SHADE
    yy = y + length
    a[yy, x - 1:x + 2] = [RIM, RED, RIM]; a[yy + 1, x - 1:x + 2] = [DARK, SHADE, DARK]; a[yy + 2, x] = DARK

def letter_X():
    h, w = 54, 32
    mk = brush_mask(h, w, [[(4, 9, 8.4), (9, 15, 7.8), (14, 22, 7), (19, 29, 7), (23, 34, 8.2)],
                           [(22, 8, 8.2), (18, 14, 7.4), (13, 22, 6.8), (8, 29, 7), (4, 34, 8.2)]], lean=0.12)
    a = shade(mk, shines=[(8, 7), (7, 25)])
    drip(a, 21, 40, 7)
    return a

def letter_R():
    h, w = 54, 28
    mk = brush_mask(h, w, [[(6, 8, 8.4), (6, 17, 7.6), (6, 26, 7.4), (6.5, 34, 8.2)],
                           [(7, 8.5, 7.4), (13.5, 7.2, 7), (18.5, 9.5, 6.6), (19.5, 14, 6.4), (16, 18.5, 6.6), (9, 20, 6.8)],
                           [(11, 20, 6.8), (15, 25, 6.8), (19, 30, 7.2), (21.5, 34, 8.2)]], lean=0.12)
    a = shade(mk, shines=[(7, 8), (6, 15)])
    drip(a, 7, 40, 5)
    return a

def trim(a):
    xs = np.where(a.any(0))[0]
    return a[:, xs.min():xs.max() + 1]

def row(parts, gap=-1):
    parts = [trim(p) for p in parts]
    h = max(p.shape[0] for p in parts); w = sum(p.shape[1] for p in parts) + gap * (len(parts) - 1)
    out = np.zeros((h, w), np.int16); x = 0
    for p in parts:
        sub = out[:p.shape[0], x:x + p.shape[1]]
        np.copyto(sub, p, where=p > 0)
        x += p.shape[1] + gap
    xs = np.where(out.any(0))[0]
    return out[:, xs.min():xs.max() + 1]

def shrink(a, keep_every=4):
    """3/4 nearest scale: drop every 4th row and column, picking the one in
    each group of 4 whose loss changes the fewest rim/shine pixels."""
    def pick(n, imp):
        drop = []
        for g in range(0, n, keep_every):
            cand = list(range(g, min(g + keep_every, n)))
            drop.append(min(cand, key=lambda i: imp[i]))
        return [i for i in range(n) if i not in drop]
    imp_r = [int(np.isin(a[i], [SHINE]).sum()) * 10 + int(np.isin(a[i], [RIM, DARK]).sum()) for i in range(a.shape[0])]
    a = a[pick(a.shape[0], imp_r)]
    imp_c = [int(np.isin(a[:, i], [SHINE]).sum()) * 10 + int(np.isin(a[:, i], [RIM, DARK]).sum()) for i in range(a.shape[1])]
    return a[:, pick(a.shape[1], imp_c)]

def build(L, scale=True):
    E, M, T = letters_from_logo(L)
    extreme = row([E, letter_X(), T, letter_R(), E, M, E], gap=2)
    ml = L[8:62, 14:306].copy()
    if scale:
        extreme, ml = shrink(extreme), shrink(ml)
    return extreme, ml
