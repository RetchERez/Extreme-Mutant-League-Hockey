"""Hockey body-part count fixes on top of the v1.0 species effects (see qa/limbs/REPORT.md).

Runs on the reproduced v1.0 ROM after build_v11's per-species cap loop. It rewrites the
v1.0 ADDED pieces of the four death animations in place (original game pieces are never
touched), so that every blown-off part, once shown, stays on screen every frame until the
animation ends (flying, then at rest), with no part shown twice:

  troll  #33: v1.0 loose eyeball removed (the severed head keeps its own eyes); grey scrap
              removed (cap room); tooth and uniform scrap fill their gaps and fly to rest.
  skeleton #33: v1.0 white skull removed (the original skull stays in the explosion and is
              lying in the last frames, so it is never seen gone); splinters removed (cap
              room, 0-26 px visible); long bone, ribcage and jaw fill their gaps / rest.
  robot  #33: metal plate and sparks removed (cap room; the plate vanished after 2 frames);
              spring fills frame 13 and stays; gear unchanged.
  goalie #3:  at most one extra copy of each original shard (6.2 and 7.1) per frame; each
              copy follows one continuous path (the v1.0 paths swapped shapes at frame 7).

Pieces are written in the v1.0 frame records (no relocation): every new list is no longer
than the added count left by the cap loop, so per-frame added counts never go up. The
blood_hockey pieces (flesh / robot clusters) are continued in blood_hockey.SCHEDULES.
"""
import struct

U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]

# v1.0 art (tile byte address of variant 0, bytes per variant); variant = frame % 4
KINDS = {}
_a = 0x1BEA00   # build_xmlh_skeleton_only.ART order
for _n, _sz in (('long_bone', 64), ('ribcage', 128), ('jaw', 32), ('splinters', 32), ('skull', 128)):
    KINDS[_n] = (_a, _sz); _a += 4 * _sz
_a = 0x1CF640   # build_hockey_species: robot then troll parts
for _n, _sz in (('gear', 128), ('metal_plate', 64), ('spring', 64), ('sparks', 32),
                ('eye', 32), ('tooth', 32), ('uniform', 64), ('scrap', 64)):
    KINDS[_n] = (_a, _sz); _a += 4 * _sz
GOALIE_ORIG_ANIM = 0x1FEF2   # clean goalie death (source of the copied shards)


def kind_of(tile):
    addr = tile * 32
    for n, (base, sz) in KINDS.items():
        if base <= addr < base + 4 * sz:
            return n
    return None


# New added-piece paths: kind -> {frame: (x, y)}, in priority order (first kept if the cap
# loop left less room). Positions are the v1.0 ones; gaps are interpolated; the last frames
# are rest positions on the ice line of the final body frame.
TRACKS = {
    3: {   # troll #33 (10 frames); v1.0 eye and scrap dropped
        'tooth':   {2: (9, -72), 3: (20, -79), 4: (28, -77), 5: (32, -62), 6: (36, -46), 7: (40, -39),
                    8: (43, -14), 9: (44, 8)},
        'uniform': {3: (-32, -33), 4: (-42, -31), 5: (-49, -21), 6: (-51, -16), 7: (-52, -11),
                    8: (-54, -6), 9: (-57, 7)},
    },
    1: {   # skeleton #33 (9 frames); v1.0 skull and splinters dropped
        'long_bone': {0: (-7, -24), 1: (-19, -27), 2: (-30, -31), 3: (-41, -26), 4: (-48, -20), 5: (-54, -9),
                      6: (-52, 0), 7: (-48, 11), 8: (-44, 22)},
        'ribcage':   {1: (17, -22), 2: (23, -27), 3: (31, -24), 4: (38, -18), 5: (41, -6), 6: (41, 6),
                      7: (45, 12), 8: (45, 22)},   # 7-8 moved out from behind the body (v1.0 had 8 at 32,23)
        'jaw':       {3: (-25, -22), 4: (-30, -17), 5: (-35, -12), 6: (-39, -3), 7: (-36, 9), 8: (-33, 16)},
    },
    2: {   # robot #33 (15 frames); v1.0 metal plate and sparks dropped
        'gear':   {10: (25, -40), 11: (33, -37), 12: (36, -32), 13: (40, -23), 14: (43, -12)},
        'spring': {12: (-5, -59), 13: (-10, -56), 14: (-15, -53)},
    },
    4: {   # goalie #3 (11 frames): one copy of each original shard, each on one path
        (7, 1): {3: (-43, -45), 4: (-45, -31), 5: (-49, -23), 6: (-54, -10), 7: (-48, -3), 8: (-39, 12),
                 9: (-29, 24), 10: (-20, 31)},
        (6, 2): {4: (36, -45), 5: (40, -29), 6: (46, -24), 7: (48, -5), 8: (37, 8), 9: (29, 24), 10: (23, 31)},
    },
}
DEATH = {1: 33, 2: 33, 3: 33, 4: 3}
NAMES = {1: 'skeleton', 2: 'robot', 3: 'troll', 4: 'goalie'}


def frame_ptrs(buf, anim):
    """Distinct frame record pointers per frame index over all 8 direction tables."""
    n = buf[anim + 3]; base = U32(buf, anim + 4)
    tabs = sorted({U16(buf, anim + 8 + 2 * d) & ~3 for d in range(8)})
    return n, [sorted({base + struct.unpack_from('>h', buf, anim + t // 4 + 2 * i)[0] for t in tabs})
               for i in range(n)]


def orig_frames(buf, anim):
    n, ptrs = frame_ptrs(buf, anim)
    return [[bytes(buf[ptrs[i][0] + 2 + 6 * j: ptrs[i][0] + 8 + 6 * j]) for j in range(U16(buf, ptrs[i][0]))]
            for i in range(n)]


def _label(p):
    x, y, size, attr, tile = struct.unpack('>bbBBH', p)
    return f'{kind_of(tile) or "tile%X" % tile}@{x},{y}'


def apply(orig, b):
    changes = []
    gsrc = orig_frames(orig, GOALIE_ORIG_ANIM)
    for sp, tracks in TRACKS.items():
        idx = DEATH[sp]
        oanim = U32(orig, U32(orig, 0x1C48C + 4 * sp) + 4 * idx)
        nanim = U32(b, U32(b, 0x1C48C + 4 * sp) + 4 * idx)
        assert nanim != oanim, 'v1.0 relocation expected'
        on, optrs = frame_ptrs(orig, oanim); n, ptrs = frame_ptrs(b, nanim)
        assert on == n and all(len(p) == 1 for p in optrs)
        # template (size, attr, base tile, tiles per variant) of each v1.0 kind, from its pieces
        tmpl = {}
        for i in range(n):
            co = U16(orig, optrs[i][0])
            for fp in ptrs[i]:
                for j in range(co, U16(b, fp)):
                    x, y, size, attr, tile = struct.unpack_from('>bbBBH', b, fp + 2 + 6 * j)
                    k = kind_of(tile)
                    if k:
                        t0 = (size, attr, KINDS[k][0] // 32, KINDS[k][1] // 32)
                        assert tmpl.setdefault(k, t0) == t0, (k, t0, tmpl[k])
        for i in range(n):
            co = U16(orig, optrs[i][0])
            new = []
            for kind, path in tracks.items():
                if i not in path:
                    continue
                x, y = path[i]
                if sp == 4:
                    fi, pi = kind
                    new.append(struct.pack('>bb', x, y) + gsrc[fi][pi][2:])
                else:
                    size, attr, t0, tpv = tmpl[kind]
                    new.append(struct.pack('>bbBBH', x, y, size, attr, t0 + (i % 4) * tpv))
            for fp in ptrs[i]:
                cnt = U16(b, fp)
                assert b[fp + 2: fp + 2 + 6 * co] == orig[optrs[i][0] + 2: optrs[i][0] + 2 + 6 * co]
                room = cnt - co                     # added count left by the cap loop: never raised
                before = [_label(bytes(b[fp + 2 + 6 * j: fp + 8 + 6 * j])) for j in range(co, cnt)]
                keep = new[:room]
                for j, p in enumerate(keep):
                    b[fp + 2 + 6 * (co + j): fp + 8 + 6 * (co + j)] = p
                struct.pack_into('>H', b, fp, co + len(keep))
                after = [_label(p) for p in keep]
                if before != after:
                    changes.append({'species': NAMES[sp], 'frame': i, 'before': before, 'after': after,
                                    'dropped_by_cap': [_label(p) for p in new[room:]]})
    return {'changes': changes}
