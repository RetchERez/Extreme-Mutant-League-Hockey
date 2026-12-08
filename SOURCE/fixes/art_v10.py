"""Art pass on the v1.0 Hockey body-part tiles (2026-12-07).

v1.0 (src/v1_0, CRC-locked, not edited) drew its debris with PIL lines and
ellipses: no black outline, soft grey blobs, and a whole 10x13 skull. This
module redraws those tiles by hand at the scale of the game's own 1x sprites
(troll eyes 2 px, severed-head eye ring 4 px, the goalie death's skull 7x9 px,
its flesh shards 5-8 px) in the game's style: black outline, white/grey/dark
ramps lit from the upper left, red/dark-red flesh.

Pixels only: the same tile slots and sprite sizes v1.0 allocated, written in
place; no frame data changes. Before writing, every slot is checked against
the exact v1.0 tile bytes (re-drawn with the v1.0 functions), so a moved or
changed slot is skipped and reported, never overwritten blind.

Colours (palette index): K 15 black, W 12 white, G 13 grey, D 14 dark grey,
R 10 red, r 1 dark red: identical on Hockey player lines 1 and 2 for every
team (re/palettes/mlh_teams). T 2 / t 3 are the team jersey colours, used
only by the uniform scrap, as in v1.0.

Kept as v1.0: robot gear (clean enough) and sparks (an effect, not a part).
Sheets: qa/limbs/art_*.png (qa/limbs/make_art_sheets.py).
"""
import importlib.util
from pathlib import Path

V10 = Path(__file__).resolve().parents[1] / 'v1_0'
IDX = {'.': 0, 'K': 15, 'W': 12, 'G': 13, 'D': 14, 'R': 10, 'r': 1, 'T': 2, 't': 3}


def _mir(v):
    return [r[::-1] for r in v]


# ---------------------------------------------------------------- skeleton (8x16, 16x16, 8x8)
LONG_BONE = [   # 4 tumbling poses, 6x13 px femur: knobbed ends, 2 px shaft
    ['........', '.KK.KK..', 'KWWKWGK.', 'KWWWWDK.', '.KKWGK..', '..KWGK..', '..KWGK..', '..KKWGK.',
     '...KWGK.', '...KWDK.', '..KKWDKK', '.KWWWGDK', '.KWGKKDK', '..KK.KK.', '........', '........'],
    ['........', '.KK.KK..', 'KWWKWGK.', 'KWWWWDK.', '.KKWGK..', '..KWGK..', '..KWGK..', '..KWGK..',
     '..KWGK..', '..KWDK..', '.KKWDKK.', 'KWWWGDK.', 'KWGKKDK.', '.KK.KK..', '........', '........'],
    ['........', '..KK.KK.', '.KWWKWGK', '.KWWWWDK', '..KKWGK.', '...KWGK.', '...KWGK.', '..KWGKK.',
     '..KWGK..', '..KWDK..', '.KKWDKK.', 'KWWWGDK.', 'KWGKKDK.', '.KK.KK..', '........', '........'],
    ['........', '.KK.KK..', 'KWWKWGK.', 'KWWWGDK.', '.KKWDK..', '..KWGK..', '..KWGK..', '..KWGK..',
     '..KWGK..', '..KWGK..', '.KKWGKK.', 'KWWWWDK.', 'KWGKGDK.', '.KK.KK..', '........', '........'],
]
_RIB = ['................', '................', '................', '.......KK.......',
        '...KKKKWGKKKK...', '..KWWWKWGKWGDK..', '.KWKKKKWGKKKKDK.', '.KK.KKKWGKKK.KK.',
        '...KWWKWGKWGDK..', '..KWKKKWGKKKDK..', '..KK..KWDK..KK..', '....KKKWDKKK....',
        '...KWGKWDKGDK...', '...KK..KDK..KK..', '.......KK.......', '................']
RIBCAGE = [_RIB, ['................'] + _RIB[:-1], _RIB, ['................'] + _RIB[:-1]]   # 14x12: spine + 3 rib pairs
JAW = [   # 8x5 lower jaw with teeth; pose 2 upside down
    ['........', '........', 'K......K', 'KW.KK.GK', 'KWKWGKGK', '.KWWWGK.', '..KKKK..', '........'],
    ['........', '........', 'K......K', 'KWK..KDK', 'KWKWGKGK', '.KWWWGK.', '..KKKK..', '........'],
    ['........', '..KKKK..', '.KWWWGK.', 'KWKWGKDK', 'KWK..KDK', 'K......K', '........', '........'],
    ['........', '........', 'K......K', 'KW.KK.GK', 'KWKWGKGK', '.KWWWGK.', '..KKKK..', '........'],
]
SPLINTERS = [   # two outlined shards per tile, 3-4 px each
    ['........', '.KK.....', 'KWGK....', '.KWDK...', '..KK.KK.', '....KWGK', '.....KK.', '........'],
    ['........', '....KK..', '...KWDK.', '..KWGK..', '..KKK...', 'KK......', 'KWK.....', '.KK.....'],
    ['........', '.KKK....', '.KWGK...', '..KK..K.', '.....KWK', '....KWGK', '.....KK.', '........'],
    ['........', '......KK', '.....KWK', '..KK.KK.', '.KWGK...', '.KGDK...', '..KK....', '........'],
]
_E = '................'
_CAP0 = [_E, _E, _E, _E, '......KKK.......', '.....KWWWK......', '....KWWWWGK.....', '....KWWWGGK.....',
         '....KWGKKDK.....', '....KGK..KK.....', '.....K..........', _E, _E, _E, _E, _E]
_CAP1 = [_E, _E, _E, _E, '.......KKKK.....', '.....KKWWWGK....', '....KWWWWGDK....', '....KWWGGDK.....',
         '.....KGDKKK.....', '......KK........', _E, _E, _E, _E, _E, _E]
SKULL_FRAGMENT = [_CAP0, _CAP1, _CAP0, _CAP1]   # 7x7 broken cranium cap with a socket edge, not a whole second skull

# ---------------------------------------------------------------- troll (8x8, 16x8, 8x16)
EYE = [   # 4x4 ball, red iris + pupil facing out, short optic nerve trailing behind
    ['........', '.KKKK...', 'KWWWGK..', 'KWKRGK..', 'KWRrDK..', '.KDDDKR.', '..KKKRr.', '......r.'],
    ['........', '...KKKK.', '..KWWWGK', '..KWRKGK', '..KWrRDK', '.RKDDDK.', '.rRKKK..', '.r......'],
    ['........', '.KKKK...', 'KWWWGK..', 'KWWKRK..', 'KWWRrK..', '.KGDDKRr', '..KKKK.r', '........'],
    ['.r......', '.rR.....', '..RKKK..', '.KWWWGK.', '.KWKRGK.', '.KWRrDK.', '..KDDK..', '...KK...'],
]
TOOTH = [   # 3x5 fang (5x6 with outline), was a 5x8 slab
    ['........', '........', '..KKK...', '.KWWGK..', '.KWGDK..', '..KWK...', '..KDK...', '...K....'],
    ['........', '........', '...KKK..', '..KWWGK.', '..KWGDK.', '...KWK..', '...KDK..', '....K...'],
    ['........', '...K....', '..KWK...', '..KWK...', '.KWGDK..', '.KWWGK..', '..KKK...', '........'],
    ['........', '........', '..KKK...', '.KWWGK..', '.KWGDK..', '..KWK...', '..KDK...', '...K....'],
]
_UNI = ['................', '..KKKK.KKKK.....', '.KTTTTKTTTTKK...', 'KTTWWTTTTWWTTK..',
        'KTTTTTTTTTTTttK.', '.KttTTTTTTTtttK.', '..KKKttKKttKKK..', '.....KK..KK.....']
UNIFORM = [_UNI, _mir(_UNI), _UNI, _mir(_UNI)]   # torn jersey scrap, team colours, ragged bottom
_SCRAP = ['........', '..KK.KK.', '.KWWKWGK', '.KWWWWDK', '..KKWGK.', '...KWGK.', '...KWGK.', '..KKWDK.',
          '.KRRKDKK', 'KRWRRKrK', 'KRRRRrrK', 'KRRRrrrK', 'KRRrrrK.', '.KrrrKK.', '..KKK...', '........']
SCRAP = [_SCRAP, _mir(_SCRAP), _SCRAP, _mir(_SCRAP)]   # was a formless grey slab: bone with a torn meat end

# ---------------------------------------------------------------- robot (16x8, 8x16)
_PLATE = ['................', '..KKKKKKKK......', '.KWWWWWWGGKK....', 'KWGDGGGGGDGGK...',
          'KWGGGGGGGGGDDK..', '.KGGGGGGGDDDK...', '..KDDDKKDDK.....', '...KKK..KK......']
METAL_PLATE = [_PLATE, _mir(_PLATE), _PLATE, _mir(_PLATE)]   # bent plate, two rivets, torn lower edge
_SPRING = ['........', '..KKKK..', '.KWWGDK.', '..KKKGK.', '.KWWGDK.', '..KKKGK.', '.KWWGDK.', '..KKKGK.',
           '.KWWGDK.', '..KKKGK.', '.KWWGDK.', '..KKKK..', '........', '........', '........', '........']
SPRING = [_SPRING, ['........'] * 2 + _SPRING[:-2], _SPRING, ['........'] * 2 + _SPRING[:-2]]   # 6x11 coil, bounces

# (name, (w, h), new art or None = keep v1.0), in v1.0 allocation order
SK_ASSETS = [('long_bone', (8, 16), LONG_BONE), ('ribcage', (16, 16), RIBCAGE), ('jaw', (8, 8), JAW),
             ('splinters', (8, 8), SPLINTERS), ('skull_fragment', (16, 16), SKULL_FRAGMENT)]
SP_ASSETS = [('gear', (16, 16), None), ('metal_plate', (16, 8), METAL_PLATE), ('spring', (8, 16), SPRING),
             ('sparks', (8, 8), None),
             ('eye', (8, 8), EYE), ('tooth', (8, 8), TOOTH), ('uniform', (16, 8), UNIFORM), ('scrap', (8, 16), SCRAP)]
SK_BASE, SK_END = 0x1BEA00, 0x1BF000   # build_xmlh_skeleton_only.TILES
SP_BASE, SP_END = 0x1CF640, 0x1CFDC0   # build_hockey_species.ART_BEG .. v1.0 art end


def pack(rows):
    """Rows of letters -> 4bpp sprite tiles in VDP order (column-major), like v1.0's packtiles."""
    h, w = len(rows), len(rows[0])
    assert h % 8 == 0 and w % 8 == 0 and all(len(r) == w for r in rows)
    out = bytearray()
    for x0 in range(0, w, 8):
        for y0 in range(0, h, 8):
            for y in range(8):
                r = rows[y0 + y]
                for x in range(0, 8, 2):
                    out.append((IDX[r[x0 + x]] << 4) | IDX[r[x0 + x + 1]])
    return bytes(out)


def _load(name):
    spec = importlib.util.spec_from_file_location('artv10_' + name, V10 / f'{name}.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def v10_bytes():
    """Exact v1.0 tile bytes per asset/variant, re-drawn with the v1.0 functions."""
    sk = _load('build_xmlh_skeleton_only'); sp = _load('build_hockey_species')
    out = {}
    for name, _, _ in SK_ASSETS:
        out[name] = [sk.packtiles(sk.neutral_bone(sk.ART[name](i))) for i in range(4)]
    for name, _, _ in SP_ASSETS:
        f = sp.robot_part if name in ('gear', 'metal_plate', 'spring', 'sparks') else sp.troll_part
        out[name] = [sk.packtiles(f(name, i)) for i in range(4)]
    return out


def apply(orig, b):
    v10 = v10_bytes(); tiles = []; skipped = []
    for base, end, assets in ((SK_BASE, SK_END, SK_ASSETS), (SP_BASE, SP_END, SP_ASSETS)):
        at = base
        for name, (w, h), art in assets:
            n = w * h // 2
            for i in range(4):
                old = v10[name][i]; assert len(old) == n
                if art is not None:
                    new = pack(art[i]); assert len(new) == n, name
                    if bytes(b[at:at + n]) != old:
                        skipped.append({'asset': name, 'variant': i, 'addr': hex(at), 'why': 'slot does not hold the v1.0 tile'})
                    elif new != old:
                        b[at:at + n] = new
                        tiles.append({'asset': name, 'variant': i, 'addr': hex(at), 'size': f'{w}x{h}'})
                at += n
        assert at == end, hex(at)
    return {'tiles': tiles, 'redrawn': sorted({t['asset'] for t in tiles}), 'kept': ['gear', 'sparks'], 'skipped': skipped}
