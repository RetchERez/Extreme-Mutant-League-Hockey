#!/usr/bin/env python3
"""XMLF/XMLH v1.1-dev: new gore debris art, drawn for these games.

Eight 8x8 sprite tiles in the games' own style (1-pixel black outline,
3-step grey shading lit from the upper left, red/dark-red flesh), each
sized to the 1x player sprites (art pass 2026-12-07, qa/limbs/art_*.png), drawn only with palette indices that are
identical for every team on the player palette line (verified from in-game
CRAM dumps of all teams, re/palettes/ml?_teams/):

  Hockey line 1:   15 black, 12 white, 13 grey, 14 dark grey, 10 red, 1 dark red, 4 brown
  Football line 1: 15 black, 12 white, 13 grey, 14 dark grey, 11 dark red-black,
                   10 blood red (black on the one team whose line holds black there,
                   the same as the game's own blood sprites)

Anatomy: eyeball and flesh only for species with flesh and eyes; bones and
skull chips for flesh and skeletons; bolt, plate and spring only for robots.

Trajectory: debris leaves the body centre on an arc and comes to rest on the
ice/turf beside the body, where it stays for the rest of the death animation.
"""

ART = {
    # 2026-12-07 art pass: every gib drawn at the scale of the games' 1x
    # sprites (a Hockey troll's eyes are 2 px, the severed head's eye ring is
    # 4 px, the goalie's skull 7x8 px), black outline with rounded corners,
    # 2-3 step ramps lit from the upper left, no stray single pixels.
    'eye': [            # 4x4 ball (6x6 with outline), red iris, black pupil, short optic nerve
        '........',
        '.KKKK...',
        'KWWWGK..',
        'KWKRGK..',
        'KWRrDK..',
        '.KDDDKR.',
        '..KKKRr.',
        '......r.'],
    'flesh': [          # torn meat chunk, dark-red underside, white bone end
        '....KK..',
        '..KKWGK.',
        '.KRKGK..',
        'KRWRRKK.',
        'KRRRRrrK',
        'KRRrrrrK',
        '.KrrKKK.',
        '..KK....'],
    'bone': [           # 8x5 long bone, knobbed ends, 1 px shaft
        '........',
        '........',
        '.KK..KK.',
        'KWWKKWGK',
        '.KWWWGK.',
        'KGDKKDDK',
        '.KK..KK.',
        '........'],
    'rib': [            # curved rib, 1 px core
        '........',
        '..KKKK..',
        '.KWWWGK.',
        'KWKKKKDK',
        'KGK...KK',
        'KGK.....',
        '.K......',
        '........'],
    'chip': [           # skull shard with a dark crack, 7x5
        '........',
        '..KKK...',
        '.KWWWK..',
        'KWGWGDK.',
        'KGDKKDK.',
        '.KK..K..',
        '........',
        '........'],
    'bolt': [           # screw: domed head, threaded shank
        '........',
        '..KKK...',
        '.KWWGK..',
        'KWGGDDK.',
        '.KKKKK..',
        '..KGK...',
        '..KDK...',
        '...K....'],
    'plate': [          # torn armour plate with a rivet
        '........',
        '.KKKKK..',
        'KWWWGGK.',
        'KWKGGDK.',
        'KGGGDK..',
        '.KDDK...',
        '..KK....',
        '........'],
    'spring': [         # 3-turn coil, 5x7
        '..KK....',
        '.KWGK...',
        '..KKGK..',
        '.KWGDK..',
        '..KKGK..',
        '.KWGDK..',
        '..KKK...',
        '........'],
    'tooth': [          # fang, 5x6 (cluster only, not in ORDER)
        '........',
        '.KKKK...',
        'KWWWGK..',
        'KWWGDK..',
        '.KWGK...',
        '.KGK....',
        '..K.....',
        '........'],
    # fire-pit death (Football $D4698, any body type): charred lumps and embers only
    'char': [
        '........',
        '..KKK...',
        '.KDDDKK.',
        'KDKRDDDK',
        'KDDDKRDK',
        '.KDKDDK.',
        '..KKKK..',
        '........'],
    'ember': [
        '........',
        '...R....',
        '..RrR...',
        '...R..R.',
        '......r.',
        '.R......',
        '.r..R...',
        '........'],
    # 2026-12-13 Football explosion gibs (user: brains and intestines). The game still draws the head in its
    # explosion frames, so this is spattered brain matter (folded pink, palette line 3), not a whole brain.
    'brain': [
        '........',
        '..KKKK..',
        '.KPSPSK.',
        'KPSPPSMK',
        'KSPMSPMK',
        'KMSMRMMK',
        '.KMMMKR.',
        '..KKK.R.'],
    'brain_hk': [       # Hockey: line 3 has one pink, so the folds are drawn in red
        '..KKKK..',
        '.KPSRSK.',
        'KPSRSSRK',
        'KSRSSRSK',
        'KSSRSRSK',
        '.KRSSRSK',
        '..KKKKR.',
        '......R.'],
    'guts': [           # loop of intestine, wet highlight, dark underside
        '..KKKK..',
        '.KPSSSK.',
        'KPSKKSMK',
        'KSK.KSMK',
        '.KKKSMK.',
        '.KPSMK..',
        'KSMKK...',
        '.KK.....'],
}
ORDER = ['eye', 'flesh', 'bone', 'rib', 'chip', 'bolt', 'plate', 'spring']
PAL = {
    'hockey':   {'.': 0, 'K': 15, 'W': 12, 'G': 13, 'D': 14, 'R': 10, 'r': 1},
    'football': {'.': 0, 'K': 15, 'W': 12, 'G': 13, 'D': 14, 'R': 10, 'r': 11},
}
# Football palette line 3 is identical in all 22 team dumps (re/palettes/mlf_teams): 1 tan, 2 pale pink, 3 near-black
# red, 5 dark red-brown, 7 salmon, 10 red, 13 red-orange, 15 black. Brain and guts use it (user: pink brains, guts the
# colour of guts); their pieces carry palette line 3 (src/blood_football.py).
PAL['football3'] = {'.': 0, 'K': 15, 'P': 2, 'S': 7, 'M': 5, 'R': 10, 'T': 1, 'X': 13, 'r': 3}
LINE3 = {'brain', 'guts'}
# Hockey palette line 3, identical for all 23 teams (re/palettes/mlh_teams): 5 near-black, 7 red, 9 white, 10 grey, 11 dark grey,
# 12 flesh pink, 13 tan, 15 dark brown. The whole flesh cluster is drawn with it (src/blood_hockey.py, LINE3_BIT).
PAL['hockey3'] = {'.': 0, 'K': 5, 'W': 9, 'G': 10, 'D': 11, 'R': 7, 'r': 15, 'P': 9, 'S': 12, 'M': 13}

KINDS = {  # which debris each body type may shed
    'flesh':    ['eye', 'flesh', 'bone', 'flesh', 'rib', 'eye', 'chip', 'flesh'],
    'skeleton': ['bone', 'rib', 'chip', 'bone', 'rib', 'chip', 'bone', 'rib'],
    'robot':    ['bolt', 'plate', 'spring', 'bolt', 'plate', 'spring', 'bolt', 'plate'],
}


def tile(name, game):
    """One 8x8 4bpp tile, rows of 4 bytes, high nibble = left pixel."""
    m = PAL['football3' if game == 'football' and name in LINE3 else game]; rows = ART[name]
    assert len(rows) == 8 and all(len(r) == 8 for r in rows), name
    out = bytearray()
    for r in rows:
        for x in range(0, 8, 2):
            out.append((m[r[x]] << 4) | m[r[x + 1]])
    return bytes(out)


def all_tiles(game):
    return b''.join(tile(n, game) for n in ORDER)


def used_indices(game):
    return {PAL[game][c] for n in ORDER for r in ART[n] for c in r} - {0}


# Flight: (vx, vy) per debris slot, in pixels per animation step; gravity 2
# (lands in 4-7 steps; pass a large t for debris already at rest).
VEL = [(-5, -8), (5, -9), (-7, -6), (6, -7), (-4, -10), (4, -8), (-6, -9), (7, -6)]   # wide, high arcs (user: parts should fly more)


def debris_pos(slot, t, box):
    """Top-left of debris `slot` t steps after the burst, relative to the
    sprite origin, given the body's bounding box. Rests on the ground line."""
    x0, y0, x1, y1 = box
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    vx, vy = VEL[slot % len(VEL)]
    ground = y1 - 6 + (slot % 3) * 2 - 2
    x, y = cx - 4, cy - 4
    for _ in range(t):
        if y >= ground:
            y = ground
            break
        x += vx; y += vy; vy += 2
    y = min(y, ground)
    return max(-128, min(127, x)), max(-128, min(127, y))


# 16x16 debris clusters (one sprite = several gibs), for frames with little
# sprite room (Hockey's per-frame cap). Items are placed at 8x8 offsets.
CLUSTERS = {
    'flesh':    [('brain_hk', 0, 0), ('guts', 8, 1), ('bone', 1, 9)],   # no eye: Hockey trolls/goalies keep theirs on the head
    'skeleton': [('bone', 0, 0), ('rib', 7, 5), ('chip', 1, 9)],
    'robot':    [('bolt', 0, 1), ('plate', 8, 6), ('spring', 2, 8)],
}


CLUSTER_LINE3 = {'flesh'}


def cluster_tiles(kind, game):
    """16x16 cluster as 4 tiles in VDP order (column-major: TL, BL, TR, BR)."""
    m = PAL['hockey3' if game == 'hockey' and kind in CLUSTER_LINE3 else game]; px = [[0] * 16 for _ in range(16)]
    for name, ox, oy in CLUSTERS[kind]:
        for y, row in enumerate(ART[name]):
            for x, c in enumerate(row):
                if c != '.' and 0 <= ox + x < 16 and 0 <= oy + y < 16:
                    px[oy + y][ox + x] = m[c]
    out = bytearray()
    for tx in range(2):
        for ty in range(2):
            for y in range(8):
                r = px[ty * 8 + y][tx * 8: tx * 8 + 8]
                for x in range(0, 8, 2):
                    out.append((r[x] << 4) | r[x + 1])
    return bytes(out)
