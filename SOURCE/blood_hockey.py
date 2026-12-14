#!/usr/bin/env python3
"""XMLH v1.1-dev: more blood, in more situations, for FLESH species only.

Uses only ORIGINAL game blood sprite pieces (from the stock troll and goalie
death animations) whose pixels are limited to palette indices that are
identical for all 23 teams on both player palette lines (1,4,10 reds/brown and
12-15 neutrals; verified by in-game CRAM dumps, re/palettes/mlh_teams/).

Targets (species from the game's own per-player species field):
  troll  (species 3): #12 checked/knocked flat, #17 dazed, #19 knocked out,
                      #21 still down, #27 getting up, #33 death
  goalie (species 4): #10 lying hurt, #3 death
Skeletons (1) and robots (2) are never touched: no blood, by anatomy rule.

The animations are relocated whole (header, every direction table, every
frame) into the expanded ROM area above 2 MiB; original pieces stay first in
each frame and blood pieces are appended (dropped first if the game runs out
of sprite room). Tile data is never moved, so tile numbers stay < 2 MiB.
"""
import struct
import gore_art

U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]


def w16(b, a, v): struct.pack_into('>H', b, a, v & 0xffff)
def w32(b, a, v): struct.pack_into('>I', b, a, v)


# Original pieces (6 bytes as stored in the clean ROM), found by
# tools/mlh_blood_pieces.py: (anim, frame, piece) -> role.
SOURCES = {
    'spray':  ('troll', 3, 33, 3, 4),   # 16x16 scattered droplets
    'column': ('troll', 3, 33, 6, 1),   # 16x32 rising splash
    'drop':   ('goalie', 4, 3, 4, 1),   # 24x16 big drop
    'puddle': ('goalie', 4, 3, 5, 2),   # 32x24 impact splash / puddle
}
SAFE_INDICES = {1, 4, 10, 12, 13, 14, 15}
# Robots (species 2) never bleed: they leak dark oil, made from the same
# original pieces with the red/brown blood indices remapped to the constant
# dark neutrals (10 red -> 14 dark grey, 1 dark red and 4 brown -> 15 black).
OIL_REMAP = {10: 14, 1: 15, 4: 15}
OIL_ROLES = ('spray', 'drop', 'puddle')
OIL_AREA = (0x1BFC40, 0x1C0000)  # zero gap left inside v1.0's own data reserve; tiles must stay < 2 MiB
# New debris art (src/gore_art.py): 8 single 8x8 gibs right after the oil
# tiles (the last 256 bytes of OIL_AREA), and three 16x16 clusters in the
# unused tail of the clean ROM's zero gap at $1CF640 (v1.0 ends at $1CFDBF).
CLUSTER_AREA = (0x1CFE00, 0x1D0000)

# Per-animation schedule: frame index -> list of roles (same for every facing).
SCHEDULES = {
    (3, 12): {1: ['spray'], 2: ['spray'], 3: ['drop'], 4: ['puddle'], 5: ['puddle']},
    (3, 19): {**{0: ['spray'], 1: ['spray'], 2: ['drop']}, **{i: ['puddle'] for i in range(4, 18)}},
    # deaths: debris first; '@t,slot' = physics steps into the arc (2 per
    # animation frame here; 20 = at rest on the ice). Cap 3 leaves 1-2 pieces next to v1.0's own debris; blood follows
    # Body parts persist (qa/limbs/REPORT.md): once a gib shows it is listed in every later frame
    # (2 steps per frame, then at rest), and gibs outrank blood under the cap (see apply).
    # No loose eyes on trolls: the severed head keeps its own eyes.
    (3, 33): {2: ['gibc_flesh@0,0', 'spray'], 3: ['gibc_flesh@2,0', 'spray'], 4: ['gibc_flesh@4,0', 'column'],
              5: ['gibc_flesh@6,0', 'spray'], 6: ['gibc_flesh@8,0'], 7: ['gibc_flesh@10,0', 'puddle'],
              8: ['gibc_flesh@20,0', 'puddle'], 9: ['gibc_flesh@20,0', 'puddle']},
    # goalie #1 (splits) removed after natural-play review: it is a save-like
    # drop, not an injury, and the blood read as a groin wound (QA section 10)
    (4, 10): {0: ['spray', 'puddle'], 1: ['puddle'], 2: ['puddle'], 3: ['puddle']},
    (4, 3):  {3: ['gibc_flesh@0,1', 'spray'], 4: ['gibc_flesh@2,1', 'spray'], 5: ['gibc_flesh@4,1', 'spray'],
              6: ['gibc_flesh@6,1'], 7: ['gibc_flesh@8,1'], 8: ['gibc_flesh@10,1'], 9: ['gibc_flesh@12,1'],
              10: ['gibc_flesh@20,1']},
    # skeletons: never blood, never eyes. No added gibs: v1.0's long bone, ribcage and jaw
    # (src/fixes/hk_parts.py) fill the cap from frame 3 on, so a gib added earlier could not
    # stay on screen (the frame-0 bone/rib were hidden behind the body, the frame-1 cluster vanished).
    # robots: oil instead of blood
    (2, 12): {1: ['oil_spray'], 2: ['oil_spray'], 3: ['oil_drop'], 4: ['oil_puddle'], 5: ['oil_puddle']},
    (2, 19): {**{0: ['oil_spray'], 1: ['oil_spray'], 2: ['oil_drop']}, **{i: ['oil_puddle'] for i in range(4, 15)}},
    # hit reactions seen in natural play (qa/hockey_census): #17 dazed after a
    # big hit (state 14), #21 still down after a knock-out (state 15, follows
    # #19), #27 getting up after #12/#19. 23/24/25 are goal celebrations
    # (state 16, start on the goal transition): no blood there.
    (3, 17): {0: ['spray'], 1: ['spray']},
    (2, 17): {0: ['oil_spray']},
    (3, 21): {i: ['puddle'] for i in range(4)},   # troll 21 sits up dazed: keep the #19 pool
    (3, 27): 'LIE', (2, 21): 'LIE_OIL', (2, 27): 'LIE_OIL',
    (2, 33): {3: ['oil_spray'], 4: ['oil_spray'], 5: ['oil_spray'], **{i: ['oil_puddle'] for i in range(6, 10)},
              10: ['gibc_robot@0,3'], 11: ['gibc_robot@3,3'], 12: ['gibc_robot@6,3'],
              13: ['gibc_robot@9,3'], 14: ['gibc_robot@20,3']},
}
# Palette line 3 for a piece (2026-12-13, pink brains and guts). The drawer $156C6 XORs the piece's attribute byte into the
# player's ($15752: move.w 2(a5),d0; eor.b d3,d0; move.w d0,2(a0,d4.w)), and the two teams use lines 1 and 2, so no piece
# value gives line 3 for both. No original piece sets attribute bits 5-6 (25,496 checked), so bit 6 now means 'line 3'.
LINE3_BIT = 0x40
LINE3_SITE, LINE3_AT = 0x15752, 0x20FF00


def line3_hook(orig, b):
    old = bytes(orig[LINE3_SITE:LINE3_SITE + 10])
    assert old[:6] == bytes.fromhex('302d0002b700') and old[6:8] == bytes.fromhex('3180') and b[LINE3_SITE:LINE3_SITE + 10] == old, old.hex()
    store = old[6:10]
    back = bytes.fromhex('4ef9') + struct.pack('>I', LINE3_SITE + 10)
    code = (old[:4] + bytes.fromhex('08000006')           # move.w 2(a5),d0 ; btst #6,d0
            + bytes.fromhex('660c') + old[4:6] + store + back      # bne gore ; eor.b d3,d0 ; store ; jmp back
            + old[4:6] + bytes.fromhex('00000060') + store + back)  # gore: eor.b d3,d0 ; ori.b #$60,d0 ; store ; jmp back
    assert b[LINE3_AT:LINE3_AT + len(code)] == b'\xff' * len(code)
    b[LINE3_AT:LINE3_AT + len(code)] = code
    b[LINE3_SITE:LINE3_SITE + 10] = bytes.fromhex('4ef9') + struct.pack('>I', LINE3_AT) + bytes.fromhex('4e714e71')
    return {'line3_hook': hex(LINE3_SITE), 'code': [hex(LINE3_AT), hex(LINE3_AT + len(code))]}


LIST_LEN = {2: 35, 3: 35, 4: 11}


def remap_tiles(data, m):
    out = bytearray(data)
    for i, byte in enumerate(out):
        hi, lo = byte >> 4, byte & 15
        out[i] = (m.get(hi, hi) << 4) | m.get(lo, lo)
    return bytes(out)


def anim_frames_ptrs(b, anim):
    n = b[anim + 3]; base = U32(b, anim + 4)
    tables = sorted({U16(b, anim + 8 + 2 * d) & ~3 for d in range(8)})
    return n, base, tables


def piece_tiles_safe(orig, piece):
    x, y, size, attr, tile = struct.unpack('>bbBBH', piece)
    w, h = (size >> 2) + 1, (size & 3) + 1
    used = set()
    for t in range(w * h):
        for byte in orig[tile * 32 + 32 * t: tile * 32 + 32 * t + 32]:
            used |= {byte >> 4, byte & 15}
    used.discard(0)
    return used <= SAFE_INDICES, (w * 8, h * 8)


def source_piece(orig, role):
    _, sp, idx, fi, pi = SOURCES[role]
    anim = U32(orig, U32(orig, 0x1C48C + 4 * sp) + 4 * idx)
    n, base, tables = anim_frames_ptrs(orig, anim)
    fp = base + struct.unpack_from('>h', orig, anim + (U16(orig, anim + 8) >> 2) + 2 * fi)[0]
    p = orig[fp + 2 + 6 * pi: fp + 8 + 6 * pi]
    ok, dims = piece_tiles_safe(orig, p)
    assert ok, f'{role} uses team-dependent palette indices'
    return p, dims


def bbox(pieces):
    xs0, ys0, xs1, ys1 = [], [], [], []
    for p in pieces:
        x, y, size, _, _ = struct.unpack('>bbBBH', p)
        xs0.append(x); ys0.append(y); xs1.append(x + ((size >> 2) + 1) * 8); ys1.append(y + ((size & 3) + 1) * 8)
    return min(xs0), min(ys0), max(xs1), max(ys1)


def place(role, src, dims, box, k):
    role = role.replace('oil_', '')
    x0, y0, x1, y1 = box; cx = (x0 + x1) // 2; w, h = dims
    if role == 'puddle':
        x, y = cx - w // 2, y1 - h + 4
    elif role == 'drop':
        x, y = cx - w // 2 + (4 if k % 2 else -4), y0 + 6
    elif role == 'column':
        x, y = cx - w // 2, y0 - 10
    else:  # spray
        x, y = cx - w // 2 + (10 if k % 2 else -10), y0 - 6
    x = max(-128, min(127, x)); y = max(-128, min(127, y))
    return struct.pack('>bb', x, y) + src[2:]


def place_gib(role, srcs, box):
    """'gib_<name>@t,slot' or 'gibc_<kind>@t,slot': debris t steps into its arc."""
    key, arg = role.split('@'); t, slot = map(int, arg.split(','))
    src, (w, h) = srcs[key]
    x, y = gore_art.debris_pos(slot, t, box)
    x -= (w - 8) // 2; y -= (h - 8)
    attr = src[3] | (8 if gore_art.VEL[slot % len(gore_art.VEL)][0] < 0 else 0)
    x = max(-128, min(127, x)); y = max(-128, min(127, y))
    return struct.pack('>bbBB', x, y, src[2], attr) + src[4:6]


def apply(orig, b, at, cap):
    """Relocate and bloody the target animations. b is the expanded ROM
    (bytearray), at the first free address (>= 0x200000). Returns (at, report)."""
    srcs = {r: source_piece(orig, r) for r in SOURCES}
    # derived oil pieces: tiles copied from the original blood pieces, recolored
    lo, hi = OIL_AREA
    assert set(b[lo:hi]) == {0}, 'oil tile area not empty'
    cur_t = lo
    for r in OIL_ROLES:
        p, dims = srcs[r]
        x, y, size, attr, tile = struct.unpack('>bbBBH', p)
        n = ((size >> 2) + 1) * ((size & 3) + 1)
        data = remap_tiles(orig[tile * 32: tile * 32 + 32 * n], OIL_REMAP)
        assert cur_t + len(data) <= hi
        b[cur_t:cur_t + len(data)] = data
        q = bytearray(p); struct.pack_into('>H', q, 4, cur_t // 32)
        srcs['oil_' + r] = (bytes(q), dims); cur_t += len(data)
    report = [{'oil_tiles': hex(lo), 'oil_bytes': cur_t - lo}]
    sp_attr = srcs['spray'][0][3] & ~0x18
    data = gore_art.all_tiles('hockey'); assert cur_t + len(data) <= hi
    b[cur_t:cur_t + len(data)] = data
    for k, name in enumerate(gore_art.ORDER):
        srcs['gib_' + name] = (struct.pack('>bbBBH', 0, 0, 0, sp_attr, cur_t // 32 + k), (8, 8))
    report.append({'gib_tiles': hex(cur_t), 'gib_bytes': len(data)}); cur_t += len(data)
    clo, chi = CLUSTER_AREA
    assert set(b[clo:chi]) == {0}, 'cluster tile area not empty'
    cc = clo
    for kind in gore_art.CLUSTERS:
        data = gore_art.cluster_tiles(kind, 'hockey'); assert cc + len(data) <= chi
        b[cc:cc + len(data)] = data
        at3 = (sp_attr & ~0x60) | LINE3_BIT if kind in gore_art.CLUSTER_LINE3 else sp_attr
        srcs['gibc_' + kind] = (struct.pack('>bbBBH', 0, 0, 5, at3, cc // 32), (16, 16)); cc += len(data)
    report.append(line3_hook(orig, b))
    report.append({'cluster_tiles': hex(clo), 'cluster_bytes': cc - clo})
    for (sp, idx), sched in SCHEDULES.items():
        lst = U32(b, 0x1C48C + 4 * sp)
        assert lst != U32(orig, 0x1C48C + 4 * sp), 'species list must already be private (v1.0 relocation)'
        old = U32(b, lst + 4 * idx)
        n, base, tables = anim_frames_ptrs(b, old)
        hdr_len = max(tables) // 4 + 2 * n
        new = (at + 1) & ~1
        b[new:new + hdr_len] = b[old:old + hdr_len]
        fbase = (new + hdr_len + 1) & ~1
        w32(b, new + 4, fbase)
        cur = fbase; written = {}; added_total = 0; dropped_gibs = []
        box0 = {}   # intact body (frame 0) per facing: debris flies from where the body was
        for t in tables:
            fp0 = base + struct.unpack_from('>h', b, old + t // 4)[0]
            p0 = [bytes(b[fp0 + 2 + 6 * j: fp0 + 8 + 6 * j]) for j in range(U16(b, fp0))]
            box0[t] = bbox(p0) if p0 else (-8, -32, 8, 0)
        for t in tables:
            for i in range(n):
                fp = base + struct.unpack_from('>h', b, old + t // 4 + 2 * i)[0]
                key = (fp, i)
                if key not in written:
                    cnt = U16(b, fp); pcs = [bytes(b[fp + 2 + 6 * j: fp + 8 + 6 * j]) for j in range(cnt)]
                    if isinstance(sched, str):
                        pre = 'oil_' if sched.endswith('_OIL') else ''
                        if pcs:
                            bx0, by0, bx1, by1 = bbox(pcs)
                            lying = (by1 - by0) * 10 < (bx1 - bx0) * 7
                        else:
                            lying = False
                        if sched.startswith('LIE'):   # pool stays under a body that is still down
                            roles = [pre + 'puddle'] if lying else []
                        else:
                            roles = [pre + 'puddle'] if lying else ([pre + 'spray'] if i % 2 == 0 else [])
                    else:
                        roles = sched.get(i, [])
                    if cap is not None:
                        # pieces already added by v1.0 in this frame count against the cap
                        oanim = U32(orig, U32(orig, 0x1C48C + 4 * sp) + 4 * idx)
                        on, obase, otabs = anim_frames_ptrs(orig, oanim)
                        ot = t if t in otabs else otabs[0]
                        ofp = obase + struct.unpack_from('>h', orig, oanim + ot // 4 + 2 * i)[0]
                        already = max(0, cnt - U16(orig, ofp))
                        # persistent gibs first, short-lived blood dropped first
                        roles = sorted(roles, key=lambda r: not r.startswith('gib'))
                        room = max(0, cap - already)
                        dropped_gibs += [(i, r) for r in roles[room:] if r.startswith('gib')]
                        roles = roles[:room]
                    box = bbox(pcs) if pcs else (-8, -32, 8, 0)
                    extra = [place_gib(r, srcs, box0[t]) if r.startswith('gib') else place(r, *srcs[r], box, k)
                             for k, r in enumerate(roles)]
                    allp = pcs + extra
                    assert len(allp) <= 16
                    w16(b, cur, len(allp))
                    for j, p in enumerate(allp):
                        b[cur + 2 + 6 * j: cur + 8 + 6 * j] = p
                    written[key] = cur; added_total += len(extra)
                    cur += 2 + 6 * len(allp)
                off = written[key] - fbase
                assert -32768 <= off < 32768
                struct.pack_into('>h', b, new + t // 4 + 2 * i, off)
        w32(b, lst + 4 * idx, new)
        report.append({'species': sp, 'anim': idx, 'old': hex(old), 'new': hex(new), 'frames': n,
                       'directions': len(tables), 'blood_pieces_added': added_total,
                       'gibs_dropped_by_cap': sorted(set(dropped_gibs))})
        at = cur
    return at, report
