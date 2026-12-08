#!/usr/bin/env python3
"""Mutant League Hockey title picture (ROM $30148): header {tiles ptr.l,
first tile.w, count.w, width.w, height.w}, then the map (width*height words,
tile index relative to VRAM, pal<<13), then the tiles at the pointer,
then the palette. Render to/from an index array (value = line*16 + color)."""
import struct
import numpy as np

HDR = 0x30148

def read(rom, hdr=HDR):
    ptr, first, count, w, h = struct.unpack_from('>IHHHH', rom, hdr)
    m = np.array(struct.unpack_from(f'>{w*h}H', rom, hdr + 12)).reshape(h, w)
    tiles = rom[ptr:ptr + count * 32]
    return dict(ptr=ptr, first=first, count=count, w=w, h=h, map=m, tiles=tiles)

def tile_arr(tiles, idx):
    b = tiles[idx * 32:idx * 32 + 32]
    return np.array([[(b[y * 4 + x // 2] >> (4 if x % 2 == 0 else 0)) & 15 for x in range(8)] for y in range(8)])

def render(p):
    h, w = p['h'], p['w']; out = np.zeros((h * 8, w * 8), np.int16)
    for cy in range(h):
        for cx in range(w):
            e = int(p['map'][cy, cx]); t = (e & 0x7FF) - p['first']
            if t < 0 or t >= p['count']: continue
            a = tile_arr(p['tiles'], t)
            if e & 0x800: a = a[:, ::-1]
            if e & 0x1000: a = a[::-1, :]
            pal = (e >> 13) & 3
            out[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8] = np.where(a > 0, a + pal * 16, 0)
    return out

def to_rgb(idx, cram):
    from PIL import Image
    lut = np.zeros((64, 3), np.uint8)
    for i, c in enumerate(cram):
        lut[i] = (((c >> 1) & 7) * 36, ((c >> 5) & 7) * 36, ((c >> 9) & 7) * 36)
    rgb = lut[idx]; rgb[idx == 0] = (0, 0, 0)
    return Image.fromarray(rgb)

def encode(idx, first, prio=0x8000):
    """Re-tile an index image (values line*16+color, one line per tile) with
    duplicate and flip folding. Returns (map words, tile bytes)."""
    H, W = idx.shape; tiles = []; lookup = {}; m = np.zeros((H // 8, W // 8), np.int64)
    blank = None
    for cy in range(H // 8):
        for cx in range(W // 8):
            blk = idx[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8]
            lines = set((blk[blk > 0] // 16).tolist())
            assert len(lines) <= 1, (cy, cx, lines)
            pal = lines.pop() if lines else 0
            a = np.where(blk > 0, blk - pal * 16, 0).astype(np.uint8)
            found = None
            for hf in (0, 1):
                for vf in (0, 1):
                    b = a[:, ::-1] if hf else a
                    b = b[::-1, :] if vf else b
                    k = b.tobytes()
                    if k in lookup: found = (lookup[k], hf, vf); break
                if found: break
            if not found:
                lookup[a.tobytes()] = len(tiles); tiles.append(a); found = (len(tiles) - 1, 0, 0)
            t, hf, vf = found
            m[cy, cx] = prio | (pal << 13) | (vf << 12) | (hf << 11) | (first + t)
    tb = bytearray()
    for a in tiles:
        for y in range(8):
            for x in range(0, 8, 2): tb.append((int(a[y, x]) << 4) | int(a[y, x + 1]))
    return m, bytes(tb)
