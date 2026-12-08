#!/usr/bin/env python3
"""Compose the new Hockey title: plane B picture without the old MUTANT
LEAGUE lettering, plus a plane A layer (40x8 cells) holding EXTREME over a
3/4-size MUTANT LEAGUE. Returns the plane A index image and the edited map."""
import numpy as np
import logo_art as la, hk_pic as hp

EX_Y, ML_Y = -1, 26          # top of the cropped letter rows on screen

def layers(rom):
    p = hp.read(rom); idx = hp.render(p)
    L = np.where((idx[:64] >= 16) & (idx[:64] < 32), idx[:64], 0)
    ex, ml = la.build(L)
    A = np.zeros((64, 320), np.int16)
    def put(a, x, y):
        for yy in range(a.shape[0]):
            sy = y + yy
            if 0 <= sy < 64:
                row = a[yy]; dst = A[sy, x:x + a.shape[1]]
                np.copyto(dst, row, where=row > 0)
    mlx = (320 - ml.shape[1]) // 2
    put(ml, mlx, ML_Y)
    # trademark: the logo's white TM (line 0 colour 9) moves beside the new
    # LEAGUE as line 1 colour 5 (the same white), so it can share plane A
    tm = idx[49:53, 287:298]; tm = np.where(tm == 9, 21, 0)
    put(tm, mlx + ml.shape[1] + 2, ML_Y + 27)
    put(ex, (320 - ex.shape[1]) // 2, EX_Y)
    # plane B: blank every top tile that held only old lettering
    m = p['map'].copy()
    for cy in range(8):
        for cx in range(40):
            b = idx[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8]
            if ((b >= 16) & (b < 32)).any():
                assert not ((b > 0) & (b < 16)).any() and not (b >= 32).any()
                m[cy, cx] = 0x8001
    for cx in (35, 36, 37):               # old TM tiles (white TM only)
        b = idx[48:56, cx * 8:cx * 8 + 8]
        assert set(b[b > 0].tolist()) <= {9}
        m[6, cx] = 0x8001
    return p, A, m

def preview(rom, cram):
    p, A, m = layers(rom)
    q = dict(p); q['map'] = m
    base = hp.render(q)[:224]
    out = base.copy(); out[:64][A > 0] = A[A > 0]
    return hp.to_rgb(out, cram)

def live_preview(rom, live_rgb, cram):
    """Paint the new layer over a real title screenshot (old lettering removed)."""
    p, A, m = layers(rom); idx = hp.render(p)
    img = np.asarray(live_rgb).copy()
    old = np.zeros((224, 320), bool); old[:64] = (idx[:64] >= 16) & (idx[:64] < 32)
    old[49:53, 287:298] |= idx[49:53, 287:298] == 9
    img[old] = 0
    lay = np.asarray(hp.to_rgb(np.pad(A, ((0, 160), (0, 0))), cram))
    mask = np.zeros((224, 320), bool); mask[:64] = A > 0
    img[mask] = lay[mask]
    from PIL import Image
    return Image.fromarray(img)
