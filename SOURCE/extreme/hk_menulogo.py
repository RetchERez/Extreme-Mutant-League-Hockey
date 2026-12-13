#!/usr/bin/env python3
"""Hockey setup-menu logo: EXTREME above the menu's own MUTANT / LEAGUE / HOCKEY.

How the original logo is stored and drawn (found by trace, see qa/menulogo/notes.txt):
  * It is part of the menu window picture, header $41BF2 {tiles $420FE, first tile 1,
    221 tiles, 40 x 16 cells}, map (uncompressed words) right after the header at $41BFE.
  * The picture is drawn into the window plane ($F000, regs 17/18 = window rows 0-15).
    The logo is window cells rows 3-10, columns 15-24 (80 x 64 px), palette line 1,
    high priority, tiles $2F-$A3 plus the solid tile $19 (colour 15 = black);
    row 11 of the same columns is tile $19 too (black).
  * Loaders: $12C4A (setup menu, screen 1) and $BBD2 (Team Description, screen 2):
    `lea $41bf2,a5; jsr $1593e` (upload + mark the tiles in the game's VRAM allocator
    bitmap $E526, eor-toggled); teardown $12CE0 / $BC60: `lea $41bf2,a5; jsr $15962`.
    The logo map at $41BFE is drawn only by the setup menu ($12C14 -> $1449c), straight
    from ROM. The main loop ($209A, table $1BCBA) resets the allocator ($15972) after
    every screen.
  * Line 1 colours 2-8 change with the left team; colours 1 and 9-15 never change
    (dumped for every team pick, see the report): 1 = $208 dark red, 9 = $666,
    10 = $42E red, 11 = $AAA, 12 = $EEE white, 13 = $444, 14 = $222, 15 = $000.
    The new art only uses those fixed colours.

The patch:
  * the new 80 x 72 px logo (window rows 3-11) is re-tiled into its own tile block
    in this module's ROM area, loaded as a second picture header with the game's own
    loader at VRAM tiles that the allocator shows free on the menu (just below plane A);
  * the setup menu's two `lea $41bf2,a5` sites become `jsr` to tiny stubs that load /
    free that header with $1593e / $15962 and then do the original lea;
  * the 90 logo map words at $41BFE are rewritten in place.
The old logo tiles stay in the main picture, unused.

The same flag also gives the playoff bracket screen's small logo the EXTREME treatment
(apply_playoff, appended after the setup-menu data; see the "playoff bracket logo" section).
"""
import struct, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'title'))

HDR, MAP, MAPW = 0x41BF2, 0x41BFE, 40
ROW0, COL0, ROWS, COLS = 3, 15, 9, 10         # logo box in window cells (rows 3-11, cols 15-24)
BLACK_TILE = 0x19
SITES_LOAD = (0x12C4A,)                       # setup menu (screen 1, $136DE -> $12BE0): lea $41bf2,a5 ; next: jsr $1593e
SITES_FREE = (0x12CE0,)                       # its teardown: lea $41bf2,a5 ; next: jsr $15962
# Not hooked: $BBD2/$BC60 = Team Description screen (screen 2, $C75A -> $BB94). It loads the same
# picture for its frame but never draws the logo map, and it uploads its own tiles over part of
# $5B1-$5FF (the allocator toggles by eor), so loading the new logo there would clash.
LOADER, FREER = 0x1593E, 0x15962
VRAM_END = 0x600                              # plane A at $C000 = tile $600

# fixed line-1 colours (never change with the team pick)
DARK, RED, WHITE, GREY4, BG = 1, 10, 12, 13, 15

W16 = lambda v: struct.pack('>H', v & 0xFFFF)
L32 = lambda v: struct.pack('>I', v & 0xFFFFFFFF)

# ---------------------------------------------------------------- the art
# EXTREME in the menu's hand-lettered red style (cf. the menu's own MUTANT and the
# title's EXTREME): '#' letter, shaded below; 13 rows tall like the menu MUTANT body.
LETTERS = {
 'E': """
....####.
.########
###...##.
###......
###......
###.##...
######...
#####....
###......
###......
###...##.
#########
.#######.""",
 'X': """
###....##
###...###
.###.###.
.###.###.
..#####..
...###...
...###...
..#####..
.###.###.
.###.###.
###...###
###...###
##.....##""",
 'T': """
.#########
##########
###.###.#.
....###...
....###...
....###...
....###...
....###...
....###...
....###...
....###...
....###...
.....#....""",
 'R': """
#######..
########.
###..###.
###...###
###..###.
#######..
######...
###.###..
###..###.
###..###.
###...###
###...###
###....##""",
 'M': """
###.....###
####...####
#####.#####
###.###.###
###..#..###
###.....###
###.....###
###.....###
###.....###
###.....###
###.....###
###.....###
##.......##""",
}


def mask(ch):
    rows = [r for r in LETTERS[ch].strip('\n').split('\n')]
    return np.array([[c == '#' for c in r] for r in rows], bool)


def _h(x, y):
    return ((x * 73856093) ^ (y * 19349663)) % 100


def shade(mk, shines):
    """Menu MUTANT rules: red fill, dark-red rim mostly on the top/left edges and
    stair corners, a dark tip under each drip, one white shine per letter."""
    h, w = mk.shape; out = np.zeros((h, w), np.int16)
    def m(y, x): return 0 <= y < h and 0 <= x < w and mk[y, x]
    for y in range(h):
        for x in range(w):
            if not mk[y, x]: continue
            T, B, Lf, R = not m(y - 1, x), not m(y + 1, x), not m(y, x - 1), not m(y, x + 1)
            n = T + B + Lf + R; r = _h(x, y)
            if n >= 3: out[y, x] = DARK
            elif Lf and T: out[y, x] = DARK
            elif Lf and r < 55: out[y, x] = DARK
            elif T and r < 20: out[y, x] = DARK
            else: out[y, x] = RED
    for (y, x) in shines:
        out[y, x] = WHITE
    return out


LEAN = lambda y: (12 - y) // 7               # 0-1 px lean to the right, like the hand lettering
SHINES = {'E': [(1, 3)], 'X': [(1, 1)], 'T': [(1, 2)], 'R': [(1, 2)], 'M': [(1, 1)]}
# drips: (x in the EXTREME row, length); they hang from the lowest letter pixel above
DRIPS = [(6, 2), (25, 5), (32, 3), (45, 2), (63, 3), (70, 2)]


def extreme_row():
    word = 'EXTREME'; parts = [mask(c) for c in word]
    width = sum(p.shape[1] for p in parts) + (len(parts) - 1) + 1
    out = np.zeros((13 + 8, width), np.int16); x = 0
    for c, p in zip(word, parts):
        a = shade(p, SHINES[c])
        for y in range(p.shape[0]):
            for xx in range(p.shape[1]):
                if a[y, xx]: out[y, x + xx + LEAN(y)] = a[y, xx]
        x += p.shape[1] + 1
    for (dx, n) in DRIPS:
        ys = np.where(out[:13, dx] > 0)[0]
        if not len(ys): continue
        y = ys.max() + 1
        for k in range(n):
            out[y + k, dx] = RED if k < n - 1 else DARK
        if n >= 4:                             # a drop at the end of the long drip
            out[y + n - 2, dx + 1] = RED
            out[y + n - 1, dx] = DARK; out[y + n - 1, dx + 1] = DARK
    ys = np.where(out.any(1))[0]; xs = np.where(out.any(0))[0]
    return out[:ys.max() + 1, :xs.max() + 1]


# ---------------------------------------------------------------- original logo
def tile_arr(rom, ptr, first, t):
    b = rom[ptr + (t - first) * 32: ptr + (t - first) * 32 + 32]
    a = np.frombuffer(b, np.uint8).reshape(8, 4)
    out = np.zeros((8, 8), np.int16); out[:, 0::2] = a >> 4; out[:, 1::2] = a & 15
    return out


def original_box(rom):
    """The logo box as line-1 colour indices (80 x 72), read from the ROM picture."""
    ptr, first, count = struct.unpack_from('>IHH', rom, HDR)
    img = np.zeros((ROWS * 8, COLS * 8), np.int16)
    for cy in range(ROWS):
        for cx in range(COLS):
            e = struct.unpack_from('>H', rom, MAP + ((ROW0 + cy) * MAPW + COL0 + cx) * 2)[0]
            assert (e >> 13) & 3 == 1, hex(e)
            a = tile_arr(rom, ptr, first, e & 0x7FF)
            if e & 0x800: a = a[:, ::-1]
            if e & 0x1000: a = a[::-1]
            img[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8] = a
    return img


SHIFT = 13                                    # original MUTANT/LEAGUE/HOCKEY/TM move down
EX_Y = 1


def compose(rom):
    o = original_box(rom)
    assert (o > 0).all()                       # no transparent pixels (plane B stars would show)
    assert set(np.unique(o).tolist()) <= {DARK, RED, WHITE, GREY4, BG}
    assert (o[58:] == BG).all() and (o[:6] == BG).all()
    box = np.full_like(o, BG)
    box[6 + SHIFT:58 + SHIFT] = o[6:58]
    ex = extreme_row()
    x0 = (COLS * 8 - ex.shape[1]) // 2
    reg = box[EX_Y:EX_Y + ex.shape[0], x0:x0 + ex.shape[1]]
    # keep a one-pixel black gap between the drips and MUTANT
    lit = reg != BG
    grown = lit.copy()
    grown[1:] |= lit[:-1]; grown[:-1] |= lit[1:]; grown[:, 1:] |= lit[:, :-1]; grown[:, :-1] |= lit[:, 1:]
    assert not (grown & (ex > 0)).any(), 'EXTREME touches MUTANT'
    np.copyto(reg, ex, where=ex > 0)
    return o, box


def encode(box, first):
    """Re-tile (flip folding); all-black cells use the game's solid tile $19."""
    tiles, lookup = [], {}
    words = np.zeros((ROWS, COLS), np.int64)
    for cy in range(ROWS):
        for cx in range(COLS):
            a = box[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8].astype(np.uint8)
            if (a == BG).all():
                words[cy, cx] = 0xA000 | BLACK_TILE; continue
            found = None
            for hf in (0, 1):
                for vf in (0, 1):
                    b = a[:, ::-1] if hf else a
                    b = b[::-1] if vf else b
                    k = b.tobytes()
                    if k in lookup: found = (lookup[k], hf, vf); break
                if found: break
            if not found:
                lookup[a.tobytes()] = len(tiles); tiles.append(a); found = (len(tiles) - 1, 0, 0)
            t, hf, vf = found
            words[cy, cx] = 0xA000 | (vf << 12) | (hf << 11) | (first + t)
    tb = bytearray()
    for a in tiles:
        for y in range(8):
            for x in range(0, 8, 2): tb.append((int(a[y, x]) << 4) | int(a[y, x + 1]))
    return words, bytes(tb)


def preview(box, cram_line1, scale=3):
    from PIL import Image
    lut = np.zeros((16, 3), np.uint8)
    for i, c in enumerate(cram_line1):
        lut[i] = (((c >> 1) & 7) * 36, ((c >> 5) & 7) * 36, ((c >> 9) & 7) * 36)
    return Image.fromarray(lut[box]).resize((box.shape[1] * scale, box.shape[0] * scale), Image.NEAREST)


LINE1 = [0x000, 0x208, 0x0EE, 0x0AE, 0x04C, 0x0C8, 0x0A6, 0x084, 0x062, 0x666, 0x42E, 0xAAA, 0xEEE, 0x444, 0x222, 0x000]


# ---------------------------------------------------------------- playoff bracket logo
# How the playoff bracket's small logo is stored and drawn (pol_logo agent, 2026-12-12; evidence
# qa/pol_logo/notes.txt; static scan tools/pl_scan.py + tools/pl_pics.py, live VDP dump tools/pl_vdpinfo.py):
#  * Screen 11 ($1BCBA table -> $11AE4) sets up with $11CBA, which loads picture header $36CA4
#    {tiles $372D0, first tile 1, 311 tiles, 28 x 28 cells; map words follow at $36CB0} with
#    `lea $36CA4,a5; jsr $1593E` at $11CE8; teardown $11D44 frees it at $11D64 (`lea $36CA4,a5;
#    jsr $15962`). These are the only two references to $36CA4 in the ROM.
#  * The picture holds both conference panels, the logo and the champion trophy. The logo is
#    drawn only by $11F40 (called from the bracket redraw $11E0C) through the $1449C argument
#    record at $1F140: {src $36CC8 = picture rows 0-6 cols 12-27, $20 bytes per row, VRAM
#    $F118 = window row 2 col 12, VRAM stride $80, src stride $38, 7 rows}. $1F140 is referenced
#    only at $11F42. The champion screen ($1291A) draws the trophy through $1F132 instead.
#  * Window plane $F000 covers the whole screen (regs 17/18 = $14/$1C); logo words are $40xx:
#    palette line 2, low priority, transparent background (plane B stars show around it).
#    Line 2 on that screen: 1 = $40E red, 2 = $008 dark red, 8 = $000 black outline,
#    9 = $EEE, 10 = $AAA, 11 = $444 (the logo's own colours; see notes for the stability check).
# The patch: the logo box grows to window rows 0-9 x cols 12-27; EXTREME (the setup-menu art
# above, recoloured to line 2 and outlined in black like the bracket logo) goes on top and the
# original logo moves down unchanged. Its tiles are a second picture header loaded with the
# game's own $1593E / $15962 from two 6-byte hooks; the $1F140 record is repointed to a new
# map in this module's area (data only). Picture $36CA4 itself is not changed.
PO_HDR, PO_REC = 0x36CA4, 0x1F140
PO_LOAD, PO_FREE = 0x11CE8, 0x11D64           # lea $36ca4,a5 ; next jsr $1593e / jsr $15962
PO_REC_ORIG = (0x36CC8, 0x20, 0xF118, 0x80, 0x38, 7)
PO_COL0, PO_COLS, PO_ROWS = 12, 16, 10        # new box: window rows 0-9, cols 12-27
PO_SRC_Y = 16                                 # original logo top = window row 2
PO_BLANK = 0x4004                             # the picture's own empty tile (all colour 0), line 2
PO_EX_Y = 4                                   # top of EXTREME's outline (conference panels start at y 3)
PO_MAP = {RED: 1, DARK: 2, WHITE: 9}          # setup-menu colours -> bracket line 2
PO_BLACK = 8
PO_LINE2 = [0xEC0, 0x40E, 0x008, 0xCEE, 0x0EE, 0x06E, 0x02A, 0x008, 0x000, 0xEEE, 0xAAA, 0x444, 0x8AE, 0x48C, 0x268, 0x024]


def _dilate(m):
    g = m.copy()
    g[1:] |= m[:-1]; g[:-1] |= m[1:]; g[:, 1:] |= m[:, :-1]; g[:, :-1] |= m[:, 1:]
    g[1:, 1:] |= m[:-1, :-1]; g[1:, :-1] |= m[:-1, 1:]; g[:-1, 1:] |= m[1:, :-1]; g[:-1, :-1] |= m[1:, 1:]
    return g


def playoff_original(rom):
    """The bracket logo (16 x 7 cells) as line-2 colour indices, read through the $1F140 record."""
    rec = struct.unpack_from('>IHHHHH', rom, PO_REC)
    assert rec == PO_REC_ORIG, [hex(x) for x in rec]
    ptr, first, count, w, h = struct.unpack_from('>IHHHH', rom, PO_HDR)
    assert (ptr, first, count, w, h) == (0x372D0, 1, 311, 28, 28)
    img = np.zeros((7 * 8, PO_COLS * 8), np.int16)
    for cy in range(7):
        for cx in range(PO_COLS):
            e = struct.unpack_from('>H', rom, rec[0] + cy * rec[4] + cx * 2)[0]
            assert e & 0xE000 == 0x4000 and 1 <= (e & 0x7FF) <= count, hex(e)
            a = tile_arr(rom, ptr, first, e & 0x7FF)
            if e & 0x800: a = a[:, ::-1]
            if e & 0x1000: a = a[::-1]
            img[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8] = a
    assert not tile_arr(rom, ptr, first, PO_BLANK & 0x7FF).any()
    return img


def playoff_extreme():
    """EXTREME from the setup-menu art, in line-2 colours with a 1 px black outline."""
    ex = extreme_row()
    assert set(np.unique(ex).tolist()) <= {0, RED, DARK, WHITE}
    out = np.zeros((ex.shape[0] + 2, ex.shape[1] + 2), np.int16)
    for k, v in PO_MAP.items(): out[1:-1, 1:-1][ex == k] = v
    lit = out > 0
    out[_dilate(lit) & ~lit] = PO_BLACK
    return out


def playoff_compose(rom):
    o = playoff_original(rom)
    assert set(np.unique(o).tolist()) <= {0, 1, 2, 8, 9, 10, 11}
    ex = playoff_extreme()
    xs = np.where(o.any(0))[0]
    x0 = (xs.min() + xs.max() + 1) // 2 - ex.shape[1] // 2       # centre EXTREME on the logo
    H, W = PO_ROWS * 8, PO_COLS * 8
    assert x0 >= 0 and x0 + ex.shape[1] <= W
    exl = np.zeros((H, W), bool); exl[PO_EX_Y:PO_EX_Y + ex.shape[0], x0:x0 + ex.shape[1]] = ex > 0
    near = _dilate(exl)                                          # keep a 1 px clear gap between the outlines
    for shift in range(H):
        y = PO_SRC_Y + shift
        assert y + o.shape[0] <= H, 'logo does not fit'
        lo = np.zeros_like(exl); lo[y:y + o.shape[0]] = o > 0
        if not (lo & near).any(): break
    box = np.zeros((H, W), np.int16)
    box[y:y + o.shape[0]] = o
    reg = box[PO_EX_Y:PO_EX_Y + ex.shape[0], x0:x0 + ex.shape[1]]
    np.copyto(reg, ex, where=ex > 0)
    return o, box, shift


def playoff_encode(box, first):
    """Re-tile (flip folding); empty cells use the picture's own blank tile word."""
    tiles, lookup = [], {}
    words = np.zeros((PO_ROWS, PO_COLS), np.int64)
    for cy in range(PO_ROWS):
        for cx in range(PO_COLS):
            a = box[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8].astype(np.uint8)
            if not a.any():
                words[cy, cx] = PO_BLANK; continue
            found = None
            for hf in (0, 1):
                for vf in (0, 1):
                    bb = a[:, ::-1] if hf else a
                    bb = bb[::-1] if vf else bb
                    if bb.tobytes() in lookup: found = (lookup[bb.tobytes()], hf, vf); break
                if found: break
            if not found:
                lookup[a.tobytes()] = len(tiles); tiles.append(a); found = (len(tiles) - 1, 0, 0)
            t, hf, vf = found
            words[cy, cx] = 0x4000 | (vf << 12) | (hf << 11) | (first + t)
    tb = bytearray()
    for a in tiles:
        for y in range(8):
            for x in range(0, 8, 2): tb.append((int(a[y, x]) << 4) | int(a[y, x + 1]))
    return words, bytes(tb)


def apply_playoff(orig, b, base, end):
    """Bracket-screen logo. New data and code in [base, end)."""
    assert b[base:end] == b'\xff' * (end - base)
    check(b, PO_LOAD, '4bf9' + f'{PO_HDR:08x}' + '4eb9' + f'{LOADER:08x}')
    check(b, PO_FREE, '4bf9' + f'{PO_HDR:08x}' + '4eb9' + f'{FREER:08x}')
    assert bytes(b[PO_REC:PO_REC + 14]) == bytes(orig[PO_REC:PO_REC + 14])
    assert bytes(b[PO_HDR:PO_HDR + 12 + 28 * 28 * 2]) == bytes(orig[PO_HDR:PO_HDR + 12 + 28 * 28 * 2])
    o, box, shift = playoff_compose(bytes(orig))
    _, probe = playoff_encode(box, 0)
    n = len(probe) // 32
    first = VRAM_END - n
    words, tiles = playoff_encode(box, first)
    at = (base + 1) & ~1
    hdr = at; at += 12
    tptr = at; b[at:at + len(tiles)] = tiles; at += len(tiles)
    b[hdr:hdr + 12] = L32(tptr) + W16(first) + W16(n) + W16(PO_COLS) + W16(PO_ROWS)
    mp = at
    for cy in range(PO_ROWS):
        for cx in range(PO_COLS):
            b[at:at + 2] = W16(int(words[cy, cx])); at += 2
    load = at
    code = (W16(0x4BF9) + L32(hdr) + W16(0x4EB9) + L32(LOADER)      # lea POHDR,a5; jsr $1593e
            + W16(0x4BF9) + L32(PO_HDR) + W16(0x4E75))               # lea $36ca4,a5; rts
    b[at:at + len(code)] = code; at += len(code)
    free = at
    code = (W16(0x4BF9) + L32(hdr) + W16(0x4EB9) + L32(FREER)       # lea POHDR,a5; jsr $15962
            + W16(0x4BF9) + L32(PO_HDR) + W16(0x4E75))
    b[at:at + len(code)] = code; at += len(code)
    assert at <= end
    b[PO_LOAD:PO_LOAD + 6] = W16(0x4EB9) + L32(load)                 # jsr LOAD (6 bytes, same as the lea)
    b[PO_FREE:PO_FREE + 6] = W16(0x4EB9) + L32(free)
    # $1449C record: src, bytes per row, VRAM dest (window row 0 col 12), VRAM stride, src stride, rows
    b[PO_REC:PO_REC + 14] = (L32(mp) + W16(PO_COLS * 2) + W16(0xF000 + PO_COL0 * 2) + W16(0x80)
                             + W16(PO_COLS * 2) + W16(PO_ROWS))
    return at, {'data': hex(base), 'header': hex(hdr), 'tiles': n, 'vram_first_tile': hex(first),
                'vram_range': f'${first * 32:04X}-${VRAM_END * 32 - 1:04X}', 'map': hex(mp), 'logo_shift_px': shift,
                'stub_load': hex(load), 'stub_free': hex(free), 'sites': [hex(PO_LOAD), hex(PO_FREE)],
                'record': hex(PO_REC), 'window_box': f'rows 0-{PO_ROWS - 1} cols {PO_COL0}-{PO_COL0 + PO_COLS - 1}',
                'last_byte': hex(at - 1)}


# ---------------------------------------------------------------- patch
def check(b, at, hexbytes):
    assert bytes(b[at:at + len(hexbytes) // 2]).hex() == hexbytes, (hex(at), bytes(b[at:at + 8]).hex())


def apply(orig, b, base=0x340000, end=0x360000):
    """Patch build `b` in place. New data and code go in [base, end)."""
    assert len(b) == 0x400000 and b[base:end] == b'\xff' * (end - base), 'menulogo ROM area not free'
    for s in SITES_LOAD:
        check(b, s, '4bf9' + f'{HDR:08x}' + '4eb9' + f'{LOADER:08x}')
    for s in SITES_FREE:
        check(b, s, '4bf9' + f'{HDR:08x}' + '4eb9' + f'{FREER:08x}')
    assert bytes(b[HDR:HDR + 12 + 640 * 2]) == bytes(orig[HDR:HDR + 12 + 640 * 2]), 'menu picture already changed'
    o, box = compose(bytes(orig))
    _, probe = encode(box, 0)
    n = len(probe) // 32
    first = VRAM_END - n
    words, tiles = encode(box, first)
    at = base
    hdr = at; at += 12
    tptr = at; b[at:at + len(tiles)] = tiles; at += len(tiles)
    b[hdr:hdr + 12] = L32(tptr) + W16(first) + W16(n) + W16(COLS) + W16(ROWS)
    load = at
    code = (W16(0x4BF9) + L32(hdr) + W16(0x4EB9) + L32(LOADER)      # lea MYHDR,a5; jsr $1593e
            + W16(0x4BF9) + L32(HDR) + W16(0x4E75))                  # lea $41bf2,a5; rts
    b[at:at + len(code)] = code; at += len(code)
    free = at
    code = (W16(0x4BF9) + L32(hdr) + W16(0x4EB9) + L32(FREER)       # lea MYHDR,a5; jsr $15962
            + W16(0x4BF9) + L32(HDR) + W16(0x4E75))
    b[at:at + len(code)] = code; at += len(code)
    assert at <= end
    for s in SITES_LOAD:
        b[s:s + 6] = W16(0x4EB9) + L32(load)                         # jsr LOAD (6 bytes, same as the lea)
    for s in SITES_FREE:
        b[s:s + 6] = W16(0x4EB9) + L32(free)
    for cy in range(ROWS):
        for cx in range(COLS):
            struct.pack_into('>H', b, MAP + ((ROW0 + cy) * MAPW + COL0 + cx) * 2, int(words[cy, cx]))
    at, po = apply_playoff(orig, b, at, end)                       # playoff bracket logo (screen 11)
    return at, {'data': hex(base), 'header': hex(hdr), 'tiles': n, 'vram_first_tile': hex(first),
                'vram_range': f'${first * 32:04X}-${VRAM_END * 32 - 1:04X}', 'stub_load': hex(load), 'stub_free': hex(free),
                'sites_load': [hex(s) for s in SITES_LOAD], 'sites_free': [hex(s) for s in SITES_FREE],
                'map_words': f'${MAP:X} rows {ROW0}-{ROW0 + ROWS - 1} cols {COL0}-{COL0 + COLS - 1}',
                'playoff': po}


if __name__ == '__main__':
    rom = Path(sys.argv[1]).read_bytes(); out = Path(sys.argv[2])
    o, box = compose(rom)
    preview(o, LINE1).save(out / 'logo_before_3x.png'); preview(box, LINE1).save(out / 'logo_after_3x.png')
    w, t = encode(box, 0); print('tiles', len(t) // 32)
    ch = {BG: '.', RED: 'r', DARK: 'd', WHITE: 'W', GREY4: 'g'}
    for y in range(box.shape[0]): print(f'{y:2d}', ''.join(ch[int(c)] for c in box[y]))
