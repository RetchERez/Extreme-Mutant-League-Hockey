#!/usr/bin/env python3
"""XMLF v1.1-dev: more blood, in more situations, for FLESH graphics groups only.

Group identity from a live crop audit of all 19 teams (QA doc): group 0 =
super-human brutes, group 2 = trolls (flesh); group 1 = skeleton/robot body
type and group 3 = spiky robots get NO red blood.

Art: only ORIGINAL blood sprites already in the ROM: the blood-pool ovals in
group 0's art bank and the splatter effect in group 11's bank. Their pixels
use palette index 10 (blood red on every team line; black oil on the one team
whose line holds black there) plus constant neutrals. Group 0 uses its own
bank; group 2 gets a copy of its bank in the expanded area with those blood
tiles appended (original tile offsets unchanged), and its record's art
pointer is repointed.

Where blood is added:
  * knock-down frames (actor states 2,3,4,18,24: tackled to the ground /
    lying), only frames no other non-down state can draw, every facing;
  * death (state 17, $C958C path): a pool that grows in the later frames v1.0
    left untouched.
Blood pieces are appended after the original pieces in each frame, so the
game drops them first if it runs out of sprite or tile-cache room.
"""
import struct
import gore_art

U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]
ANIM_TAB = 0x50D6C
DOWN_STATES = {2, 3, 4, 5, 15, 18, 24}   # tackled, lying, fall start, tumbling from a big hit, tumble start, out cold, falling
NOT_HIT = {16}                            # 16 = shrinking fall into a pit hole for group 0: no blood
LYING_STATES = {3, 18}
# Original source pieces (group, absolute frame, piece index) found by tools/mlf_blood_pieces.py
SRC = {
    'pool1': (0, 172, 3), 'pool2': (0, 173, 4), 'pool3': (0, 174, 3), 'pool4': (0, 175, 3), 'pool5': (0, 176, 3),
    'splat': (11, 1, 0), 'spray': (11, 0, 0),
}
DEATH = {  # group -> (variant from $C9584, death frame routes per $C9574/$C957C, first step that gets a pool)
    0: (1, [(48, 79), (80, 110)], 12),   # v1.0 debris covers the first 12 steps
    2: (2, [(40, 62)], 12),
    3: (2, [(32, 43)], 4),               # short death; frame 44 (route end) is a whole-body pose, left untouched
}
# Fluid per group: flesh bleeds red (index 10); group 3 (spiky robot/alien body type) leaks dark
# purple-black fluid = the same original art with index 10 remapped to constant index 11 (1,0,1).
FLUID = {0: 'blood', 2: 'blood', 3: 'oil'}
OIL_REMAP = {10: 11}
# Debris (flesh groups 0 and 2 only; groups 1 and 3 each draw two different
# team body types, skeleton/robot and robot/alien, so no shared debris fits them).
GIB_ART = ['eye', 'flesh', 'bone', 'rib', 'chip', 'char', 'ember', 'brain', 'guts']
# 2026-12-13: the old BURN extras (charred lumps + embers on group 0 variant 1 frames 42-43) are gone. Those
# frames are the smoke at the end of the game's ordinary impact burst, so every hard tackle threw them
# 50 px to both sides. Never add pieces there.
LUNGE_STATE = 2   # the tackler's own dive, before any contact (measured: state 2 for 23 frames, then 24 on impact): no gore on its frames
GIB_SET = ['brain', 'guts', 'bone', 'flesh']     # four pieces per death, one per arc slot (slots 0-1 fly in the explosion, all four rest); no loose eye: the head is still drawn (qa/limbs/REPORT.md). 2026-12-13: brain matter + guts
GIB_STEP = 1                                      # physics steps per death frame


def remap_tiles(data, m):
    out = bytearray(data)
    for i, byte in enumerate(out):
        hi, lo = byte >> 4, byte & 15
        out[i] = (m.get(hi, hi) << 4) | m.get(lo, lo)
    return bytes(out)


def rec_of(b, g):
    r = U32(b, 0x509F8 + 4 * g)
    return r, [U32(b, r + o) for o in (10, 14, 18, 26)]


def state_rel_frames(orig, g, s, offs):
    lp = U32(orig, U32(orig, ANIM_TAB + 4 * g) + 4 * s); n = orig[lp]
    if n == 0 or n > 64:
        return set()
    return {offs[s] + struct.unpack('b', bytes([orig[lp + 1 + k]]))[0] for k in range(n) if orig[lp + 1 + k] < 0x80}


def piece_dims(p):
    size = p[0]; return (((size >> 2) & 3) + 1) * 8, ((size & 3) + 1) * 8


def bbox(pieces):
    xs0, ys0, xs1, ys1 = [], [], [], []
    for p in pieces:
        w, h = piece_dims(p); y, x = struct.unpack('bb', p[4:6])
        xs0.append(x); ys0.append(y); xs1.append(x + w); ys1.append(y + h)
    return min(xs0), min(ys0), max(xs1), max(ys1)


def apply(orig, b, at, offs_by_group, cap):
    """orig: clean ROM; b: built 4 MiB XMLF (bytearray); at: free address.
    offs_by_group: {g: {state: frame offset}} read from RAM $FFFF80 tables
    (constant per group; captured by tools/mlf_state_frames.py)."""
    report = {}
    # ---- collect source blood pieces and their tile data
    srcp = {}
    for k, (g, fi, pi) in SRC.items():
        _, (ot, fr, pc, art) = rec_of(orig, g)
        s = U16(orig, fr + 4 * fi)
        p = orig[pc + 6 * (s + pi): pc + 6 * (s + pi + 1)]
        w, h = piece_dims(p); tile = U16(orig, pc + 6 * (s + pi) + 2)
        srcp[k] = (p, orig[art + 32 * tile: art + 32 * (tile + (w // 8) * (h // 8))], g)
    for k in list(srcp):
        p, data, g = srcp[k]
        srcp['oil_' + k] = (p, remap_tiles(data, OIL_REMAP), -1)  # derived tiles: always appended
    # new debris art (src/gore_art.py), flesh groups only: single 8x8 tiles, same palette line as the splatter
    gattr = srcp['spray'][0][1] & ~0x18
    for name in GIB_ART:
        # the emitter's branch for these objects XORs the whole piece attr byte into the object's attr (palette bits 5-6
        # included, $DABF6/$DAD82); groups 0 and 2 draw on palette line 1, so bits 0x40 (2) XOR 1 = line 3
        at_ = (gattr & ~0x60) | 0x40 if name in gore_art.LINE3 else gattr   # measured: bits 0x60 gave line 2 -> object line 1
        srcp['gib_' + name] = (bytes([0, at_, 0, 0, 0, 0]), gore_art.tile(name, 'football'), -1)
    for g in FLUID:
        r, (ot, fr, pc, art) = rec_of(b, g)
        nv = U16(b, r)
        offs = offs_by_group[g]
        # ---- art: group 0 already owns the pool art; others get bank copy + appended blood tiles
        tilemap = {}
        pre = '' if FLUID[g] == 'blood' else 'oil_'
        wanted = {k for k in srcp if k.startswith('oil_') == (pre == 'oil_')}
        if g == 0:
            for k, (p, data, sg) in srcp.items():
                if sg == 0:
                    tilemap[k] = U16(p, 2)
            if not all(k in tilemap for k in ('pool1', 'pool3', 'pool5')):
                raise AssertionError('group 0 pool art missing')
        _, (_, ofr, opc, oart) = rec_of(orig, g)
        nfr_all = (opc - ofr) // 4
        ext = 0
        for i in range(nfr_all):
            s, n = U16(orig, ofr + 4 * i), U16(orig, ofr + 4 * i + 2)
            for j in range(n):
                p = orig[opc + 6 * (s + j): opc + 6 * (s + j + 1)]; w, h = piece_dims(p)
                ext = max(ext, 32 * (U16(p, 2) + (w // 8) * (h // 8)))
        need_copy = any(sg != g for k, (p, d, sg) in srcp.items() if k in wanted and k not in tilemap)
        if need_copy:
            bank = (at + 31) & ~31
            b[bank:bank + ext] = orig[oart:oart + ext]
            cur = bank + ext
            for k, (p, data, sg) in srcp.items():
                if k in tilemap or k not in wanted:
                    continue
                b[cur:cur + len(data)] = data; tilemap[k] = (cur - bank) // 32; cur += len(data)
            assert max(tilemap.values()) < 0x10000
            struct.pack_into('>I', b, r + 26, bank)
            at = cur
            report[f'group{g}_bank'] = {'old': hex(oart), 'new': hex(bank), 'copied_bytes': ext}
        # ---- which frames may get blood
        other = set(); down = set(); lying = set()
        for s in range(29):
            if s not in offs:
                continue
            rel = state_rel_frames(orig, g, s, offs)
            if s in DOWN_STATES:
                down |= rel
                if s in LYING_STATES:
                    lying |= rel
            elif s not in (17, 27):
                other |= rel
        lunge = state_rel_frames(orig, g, LUNGE_STATE, offs)
        down_ok = sorted(f for f in down if f not in other and (f not in lunge or f in lying) and f >= 0)   # the flat pose ends the lunge too, but mostly means lying hit: it keeps the pool under the body
        variants = [U16(b, ot + 4 * v + 2) for v in range(nv)]
        targets = {}; body0 = {}; hitf = {base + f for base in variants for f in down_ok}
        for f in down_ok:
            roles = [pre + 'pool4'] if f in lying else [pre + 'splat', pre + 'spray']   # impact spray while hit/tumbling
            for base in variants:
                targets[base + f] = roles
        dv, routes, first = DEATH[g]
        for lo, hi in routes:
            for f in range(lo + 1, min(lo + first, hi + 1)):   # explosion: spray in the early death frames
                if f in other or f in down:
                    continue
                roles = [pre + 'spray', pre + 'splat']
                if FLUID[g] == 'blood':   # flying debris ahead of the splat, so the cap trims splatter first
                    gib = [f'gib_{n}@{(f - lo - 1) * GIB_STEP},{j}' for j, n in enumerate(GIB_SET)]
                    # only two pieces fly during the explosion (the busiest frames: measured
                    # +4 VBlanks per 60 ticks with four); all four rest in the cheap late frames.
                    # Dropping the splat here too saved only 1 VBlank in one scene: kept (QA section 13)
                    roles = [pre + 'spray', gib[0], gib[1], pre + 'splat']
                targets[variants[dv] + f] = roles

            span = hi - lo
            for f in range(lo + first, hi + 1):
                if f in other or f in down:
                    continue  # frame also drawn by a live/down state: never add fluid there
                step = (f - lo - first) * 5 // max(1, span - first + 1)
                roles = [pre + ('pool1', 'pool2', 'pool3', 'pool4', 'pool5')[min(4, step)]]
                if FLUID[g] == 'blood':   # debris stays where it landed until the body is gone
                    roles += [f'gib_{n}@20,{j}' for j, n in enumerate(GIB_SET)]
                targets[variants[dv] + f] = roles
            if FLUID[g] == 'blood':
                fs, ns = U16(b, fr + 4 * (variants[dv] + lo)), U16(b, fr + 4 * (variants[dv] + lo) + 2)
                for f in range(lo + 1, hi + 1):
                    if variants[dv] + f in targets:
                        body0[variants[dv] + f] = bbox([bytes(b[pc + 6 * (fs + j): pc + 6 * (fs + j + 1)]) for j in range(ns)])
        # ---- rebuild frame records (piece table is append-only)
        last = max(U16(b, fr + 4 * i) + U16(b, fr + 4 * i + 2) for i in range(nfr_all))
        np_end = pc + 6 * last
        added = 0; frames_changed = 0
        for fi, roles in sorted(targets.items()):
            s, n = U16(b, fr + 4 * fi), U16(b, fr + 4 * fi + 2)
            pcs = [bytes(b[pc + 6 * (s + j): pc + 6 * (s + j + 1)]) for j in range(n)]
            already = n - U16(orig, ofr + 4 * fi + 2)
            if cap is not None:
                roles = roles[:max(0, cap - already)]
            if not roles or not pcs:
                continue
            x0, y0, x1, y1 = bbox(pcs); cx = (x0 + x1) // 2
            new = []
            for j, k in enumerate(roles):
                if k.startswith('gib_'):
                    key, arg = k.split('@'); t, slot = map(int, arg.split(','))
                    p = bytearray(srcp[key][0]); struct.pack_into('>H', p, 2, tilemap[key])
                    x, y = gore_art.debris_pos(slot, t, body0.get(fi, (x0, y0, x1, y1)))
                    if gore_art.VEL[slot % len(gore_art.VEL)][0] < 0:
                        p[1] |= 0x08
                    p[4] = y & 255; p[5] = x & 255
                    new.append(bytes(p)); continue
                p = bytearray(srcp[k][0]); w, h = piece_dims(p)
                struct.pack_into('>H', p, 2, tilemap[k])
                p[1] &= ~0x18  # no flips on the copy; renderer mirrors the whole object
                if k.endswith('spray') or k.endswith('splat'):
                    cy = (y0 + y1) // 2                      # bursts out from the body's sides, alternating
                    side = (1 if fi in hitf or (fi + j) % 2 else -1) * (1 if j == 0 else -1)   # a hit keeps one side (it used to swap every step)
                    half = max(6, (x1 - x0) // 2)
                    x = cx + side * (half - 2) - w // 2
                    y = cy - h // 2 - (6 if j else 0)
                else:
                    x, y = cx - w // 2, y1 - h + 2           # pools under the body
                p[4] = y & 255; p[5] = max(-128, min(127, x)) & 255
                new.append(bytes(p))
            allp = pcs + new
            idx = (np_end - pc) // 6
            for j, p in enumerate(allp):
                b[np_end + 6 * j: np_end + 6 * j + 6] = p
            np_end += 6 * len(allp)
            struct.pack_into('>H', b, fr + 4 * fi, idx); struct.pack_into('>H', b, fr + 4 * fi + 2, len(allp))
            added += len(new); frames_changed += 1
        blk_end = (fr & ~0xFFFF) + 0x10000
        assert np_end <= blk_end, ('group block overflow', hex(np_end), hex(blk_end))
        report[f'group{g}'] = {'fluid': FLUID[g], 'down_frames_relative': down_ok, 'frames_changed': frames_changed, 'blood_pieces_added': added}
    return at, report
