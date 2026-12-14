#!/usr/bin/env python3
"""EXTREME pass: a small spray on every big hit, both games (opt-in --hitblood).

What it adds (pieces appended after every existing piece of a frame, so the
game drops them first when it runs out of sprite or tile-cache room):
  flesh   -> red droplets        (Football groups 0 brutes, 2 trolls; Hockey trolls, goalies)
  robots  -> dark fluid / oil    (Football group 3; Hockey robots), never red
  skeleton-> bone chips          (Football group 1; Hockey skeletons), never red

The droplets leave the body at the hit, fly on an arc with gravity for the
airborne frames, and lie on the ground in the lying frames; they disappear
with the hit animation (getting up / next state draws the original frames).

Where the hits are (found by debugger watchpoints on the victim's state byte
in natural play on the clean ROMs, qa/hitblood/trace_*):
  Football: $CDA40 move.b #2,(a2)   tackled          (actor $FFF504+128*s, +0)
            $C16C0 move.b #5,(a0)   knocked tumbling (big hit)
            then 24 falling ($D38C6 writer) and 3 lying ($D45B2 writer)
  Hockey:   $9A72  move.b d0,$70(a5) check resolver: victim state 14 (anim 17 dazed /
                   19 flies and lands flat) or 15 (19), then jsr $2050 starts the anim
            $72FE  move.b #10,$70(a5) knocked flat (anim 12) by a collision
            goalie: anim 8 starts in state 14 (natural census qa/hockey_census)

Football: the four graphics-group records at $509F8 get private copies of
their frame table (+14) and piece table (+18) in $210000-$21FFFF; the art
pointer (+26) is lowered by K*32 and every piece tile word raised by K, so the
new droplet tiles (also in $210000-$21FFFF) are reachable from art banks
that live higher in the ROM. Tile source addresses are unchanged
(art + 32*tile), so the VRAM tile cache sees the same keys.
Hockey: tile numbers must stay below 2 MiB and no room is owned there, so
Hockey reuses tiles already in the ROM (the game's own blood spray, the v1.1
oil spray, and the gore_art skull chip / bone gibs). The relocated
animations live in $310000-$31FFFF; only the species-list entries change.
"""
import struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import gore_art            # noqa: E402
import blood_football as bf  # noqa: E402
import fb_sprord            # noqa: E402
SPRORD = __import__('os').environ.get('HITBLOOD_FB_SPRORD', '1') == '1'   # env = QA A/B only

U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]

FB_AREA = (0x210000, 0x220000)
HK_AREA = (0x310000, 0x320000)

# ---------------------------------------------------------------- art (8x8, team-constant indices)
ART = {
    'drop_air': ['........',
                 '.KK.....',
                 'KRRK....',
                 'KRrK.KK.',
                 '.KK.KRK.',
                 '.....KK.',
                 '........',
                 '........'],
    'drop_land': ['........',
                  '........',
                  '........',
                  '........',
                  '..KKKK..',
                  '.KRRRrK.',
                  'KRrRRrrK',
                  '.KKKKKK.'],
    'chip_air': ['........',
                 '..KK....',
                 '.KWWK...',
                 '.KWGK.K.',
                 '..KK.KWK',
                 '......K.',
                 '........',
                 '........'],
    'chip_land': ['........',
                  '........',
                  '........',
                  '........',
                  '.KK.....',
                  'KWGK.KK.',
                  '.KKKKWGK',
                  '.....KK.'],
}
# Football line constants (re/palettes/mlf_teams, all 22 team dumps, both lines):
# 10 blood red (black on one team, like the game's own blood), 11 (1,0,1) purple-black,
# 12 white, 13 grey, 14 dark grey, 15 black.
FB_PAL = {'blood': {'.': 0, 'K': 15, 'R': 10, 'r': 11, 'W': 12, 'G': 13},
          'oil':   {'.': 0, 'K': 15, 'R': 11, 'r': 14, 'W': 12, 'G': 13},   # glossy dark fluid, no red index
          'bone':  {'.': 0, 'K': 15, 'R': 10, 'r': 11, 'W': 12, 'G': 13}}
FB_FLUID = {0: 'blood', 1: 'bone', 2: 'blood', 3: 'oil'}
FB_HIT_STATES = {2, 3, 4, 5, 15, 18, 24}     # same set blood_football bloodies
# relative frame (frame - state-2 offset) -> flight step; >=5 = lying (landed)
FB_T = {0: 2, 1: 3, 2: 5, 3: 5, 4: 7}
FB_AIR = {0, 1, 2, 3, 4}      # relative frames still off the ground
FB_VEL = [(-2, -4), (3, -5), (-1, -7)]       # px per step; gravity 3
FB_G = 3
FB_N = int(__import__('os').environ.get('HITBLOOD_FB_N', '2'))   # droplets per frame; 2 measured = cost of 1 in the heaviest pile-up (qa/hitblood/lost100_*), 3 cost one more late update; env = QA A/B only


def tile_bytes(rows, pal):
    out = bytearray()
    for r in rows:
        for x in range(0, 8, 2):
            out.append((pal[r[x]] << 4) | pal[r[x + 1]])
    return bytes(out)


def fly(slot, t, box, vel, g, landed):
    """Top-left of droplet `slot` t steps after the hit; rests on the ground line."""
    x0, y0, x1, y1 = box
    vx, vy = vel[slot % len(vel)]
    ground = y1 - 7 + (slot % 3) * 2
    side = 1 if vx > 0 else -1                # leaves from the body's edge, so it is never hidden behind it
    sx = (x0 + x1) // 2 - 4 + side * max(0, (x1 - x0) // 2 - 2)
    sy = y0 + (y1 - y0) // 4 - 4
    tl = 1                                   # step at which it reaches the ground
    while sy + vy * tl + g * tl * (tl - 1) // 2 < ground and tl < 40:
        tl += 1
    t = tl if landed else min(t, tl)         # no sliding once down
    x = sx + vx * t
    y = min(ground, sy + vy * t + g * t * (t - 1) // 2)
    return max(-128, min(127, x)), max(-128, min(127, y))


# ---------------------------------------------------------------- football
def apply_football(orig, b, offs_by_group, cap):
    lo, hi = FB_AREA
    assert len(b) == 0x400000 and b[lo:hi] == b'\xff' * (hi - lo), 'Football hitblood area not free'
    cur = lo
    report = {'area': [hex(lo), hex(hi)], 'groups': {}}
    for g in range(4):
        rec = U32(b, 0x509F8 + 4 * g)
        ot, fr, pc, art = [U32(b, rec + o) for o in (10, 14, 18, 26)]
        nv = U16(b, rec)
        _, (_, ofr, opc, _) = bf.rec_of(orig, g)
        nfr = (opc - ofr) // 4
        assert (pc - fr) // 4 >= nfr
        offs = offs_by_group[g]
        fluid = FB_FLUID[g]
        # ---- tiles: aligned so (addr - art) % 32 == 0
        tb = cur + ((art - cur) % 32)
        names = ('chip_air', 'chip_land') if fluid == 'bone' else ('drop_air', 'drop_land')
        tiles = {}
        for k, n in enumerate(names):
            b[tb + 32 * k: tb + 32 * k + 32] = tile_bytes(ART[n], FB_PAL[fluid])
            tiles[n] = tb + 32 * k
        tend = tb + 32 * len(names)
        # new art base: low enough to reach the tiles, every tile index < 65536
        last = max(U16(b, fr + 4 * i) + U16(b, fr + 4 * i + 2) for i in range(nfr))
        maxtile = 0
        for j in range(last):
            p = b[pc + 6 * j: pc + 6 * j + 6]; w, h = bf.piece_dims(p)
            maxtile = max(maxtile, U16(p, 2) + (w // 8) * (h // 8))
        K = 0 if tb >= art else (art - tb + 31) // 32
        nart = art - 32 * K
        assert nart <= tb and (tb - nart) % 32 == 0
        assert maxtile + K < 0x10000 and (tend - nart) // 32 < 0x10000, ('tile range', g, maxtile, K)
        tidx = {n: (a - nart) // 32 for n, a in tiles.items()}
        # ---- which frames: drawn only by hit/down states (same rule as blood_football)
        other, down = set(), set()
        for s in range(29):
            if s not in offs:
                continue
            rel = bf.state_rel_frames(orig, g, s, offs)
            if s in FB_HIT_STATES:
                down |= rel
            elif s not in (17, 27):
                other |= rel
        base = offs[2]
        lunge = bf.state_rel_frames(orig, g, bf.LUNGE_STATE, offs)
        # 2026-12-13: only frames of a body that has landed. Not the tackler's lunge (no contact yet), and no
        # airborne droplets: they are glued to the body, so a held frame showed them frozen in mid-air.
        hit = sorted(f for f in down if f not in other and f not in lunge and f >= 0 and f - offs[2] not in FB_AIR)
        variants = [U16(b, ot + 4 * v + 2) for v in range(nv)]
        attr = b[pc + 6 * U16(b, fr + 4 * (variants[0] + base)) + 1] & 0x01   # keep the body's priority bit
        # ---- copy frame table + pieces (tile words rebased), then append droplets
        nfr_tab = cur_fr = (tend + 1) & ~1
        cur_pc = nfr_tab + 4 * nfr
        b[nfr_tab:nfr_tab + 4 * nfr] = b[fr:fr + 4 * nfr]
        for j in range(last):
            p = bytearray(b[pc + 6 * j: pc + 6 * j + 6]); struct.pack_into('>H', p, 2, U16(p, 2) + K)
            b[cur_pc + 6 * j: cur_pc + 6 * j + 6] = p
        np_end = cur_pc + 6 * last
        added = 0; changed = 0; per_frame = {}
        for v, vb in enumerate(variants):
            ref = vb + base + 3
            rs, rn = U16(b, fr + 4 * ref), U16(orig, ofr + 4 * ref + 2)   # body pieces only (added blood is listed after them)
            box = bf.bbox([bytes(b[pc + 6 * (rs + j): pc + 6 * (rs + j + 1)]) for j in range(rn)])
            for f in hit:
                fi = vb + f
                if fi >= nfr:
                    continue
                s, n = U16(b, nfr_tab + 4 * fi), U16(b, nfr_tab + 4 * fi + 2)
                if n == 0:
                    continue
                already = n - U16(orig, ofr + 4 * fi + 2)
                room = FB_N if cap is None else max(0, min(FB_N, cap - already))
                if room == 0:
                    continue
                rel = f - base
                on = U16(orig, ofr + 4 * fi + 2)               # this pose's own body outline
                if on:
                    box = bf.bbox([bytes(b[pc + 6 * (s + j): pc + 6 * (s + j + 1)]) for j in range(on)])
                landed = rel not in FB_T
                new = []
                for slot in range(room):
                    side = 1 if FB_VEL[slot][0] > 0 else -1       # on the ground, touching the body's edge
                    x = max(-128, min(127, (box[2] - 7) if side > 0 else (box[0] - 1))); y = min(127, box[3] - 7 - 3 * slot)
                    tn = names[1] if landed else names[0]
                    fl = 0x08 if (FB_VEL[slot][0] < 0 and not landed) else 0
                    new.append(bytes([0, attr | fl]) + struct.pack('>H', tidx[tn]) + bytes([y & 255, x & 255]))
                pcs = [bytes(b[cur_pc + 6 * (s + j): cur_pc + 6 * (s + j + 1)]) for j in range(n)]
                idx = (np_end - cur_pc) // 6
                for j, p in enumerate(pcs + new):
                    b[np_end + 6 * j: np_end + 6 * j + 6] = p
                np_end += 6 * (n + len(new))
                assert idx + n + len(new) < 0x10000
                struct.pack_into('>H', b, nfr_tab + 4 * fi, idx); struct.pack_into('>H', b, nfr_tab + 4 * fi + 2, n + len(new))
                added += len(new); changed += 1; per_frame[fi] = already + len(new)
        assert np_end <= hi, 'Football hitblood area overflow'
        if SPRORD:   # gore pieces carry fb_sprord.GORE so they yield to bodies (fb_sprord.py)
            mk, cf = fb_sprord.mark_group(orig, b, ofr, nfr_tab, cur_pc, nfr)
            assert cf == 0, ('piece is both body and gore', g, cf)
        struct.pack_into('>I', b, rec + 14, nfr_tab)
        struct.pack_into('>I', b, rec + 18, cur_pc)
        struct.pack_into('>I', b, rec + 26, nart)
        report['groups'][g] = {'kind': fluid, 'record': hex(rec), 'frames_table': hex(nfr_tab), 'pieces': hex(cur_pc),
                               'art_old': hex(art), 'art_new': hex(nart), 'tile_shift': K, 'tiles': {n: hex(a) for n, a in tiles.items()},
                               'hit_frames_relative': hit, 'frames_changed': changed, 'pieces_added': added,
                               'max_added_per_frame_incl_existing': max(per_frame.values()) if per_frame else 0}
        if SPRORD:
            report['groups'][g]['gore_marked'] = mk
        cur = np_end
    if SPRORD:
        org = (cur + 0xFF) & ~0xFF
        report['sprord'] = fb_sprord.apply(b, org)
        cur = int(report['sprord']['end'], 16)
        assert cur <= hi, 'Football hitblood area overflow (sprord)'
    report['end'] = hex(cur)
    return cur, report


# ---------------------------------------------------------------- hockey
# Hockey pieces: x(s8), y(s8), size, attr, tile(u16 = ROM offset / 32).
HK_KIND = {1: 'bone', 2: 'oil', 3: 'blood', 4: 'blood'}
# (species, anim) -> (impact frame, first lying frame or None). Air frames fly, lying frames rest.
HK_TARGETS = {
    (1, 12): (2, 4), (1, 17): (1, None), (1, 19): (0, 5),      # skeleton: knocked flat / dazed / flies and lands
    (2, 12): (2, 4), (2, 17): (1, None), (2, 19): (0, 5),      # robot
    (3, 12): (2, 4), (3, 17): (1, None), (3, 19): (0, 5),      # troll
    (4, 8): (1, None),                                          # goalie hit (state 14)
}
HK_VEL = [(-3, -5), (3, -6)]
HK_G = 3
HK_STEP = 2      # physics steps per animation frame


def hk_sources(orig, b):
    """Existing tiles only (Hockey tile numbers must stay < 2 MiB)."""
    import blood_hockey as bh
    src = {}
    p, dims = bh.source_piece(orig, 'spray')                 # original troll death droplets (16x16)
    src['blood'] = (p, dims)
    # v1.1 oil spray tiles: OIL_AREA starts with the spray (first OIL_ROLES entry)
    lo, _ = bh.OIL_AREA
    assert bh.OIL_ROLES[0] == 'spray'
    q = bytearray(p); struct.pack_into('>H', q, 4, lo // 32)
    oil = bytes(b[lo:lo + 32 * 4])
    want = bh.remap_tiles(orig[U16(p, 4) * 32: U16(p, 4) * 32 + 128], bh.OIL_REMAP)
    assert oil == want, 'oil spray tiles not where blood_hockey put them'
    src['oil'] = (bytes(q), dims)
    # gore_art singles follow the oil tiles: find the 'chip' tile by content
    chip = gore_art.tile('chip', 'hockey')
    a = bytes(b[0x1BFC40:0x1C0000]).find(chip)
    assert a >= 0 and (0x1BFC40 + a) % 32 == 0, 'chip tile missing'
    attr = p[3] & ~0x18
    src['bone'] = (struct.pack('>bbBBH', 0, 0, 0, attr, (0x1BFC40 + a) // 32), (8, 8))
    return src


def apply_hockey(orig, b, cap):
    import blood_hockey as bh
    lo, hi = HK_AREA
    assert len(b) == 0x400000 and b[lo:hi] == b'\xff' * (hi - lo), 'Hockey hitblood area not free'
    src = hk_sources(orig, b)
    cur = lo; report = {'area': [hex(lo), hex(hi)], 'anims': []}
    for (sp, idx), (k0, lie) in HK_TARGETS.items():
        lst = U32(b, 0x1C48C + 4 * sp)
        assert lst != U32(orig, 0x1C48C + 4 * sp), 'species list must be private'
        old = U32(b, lst + 4 * idx)
        n, base, tables = bh.anim_frames_ptrs(b, old)
        oanim = U32(orig, U32(orig, 0x1C48C + 4 * sp) + 4 * idx)
        on, obase, otabs = bh.anim_frames_ptrs(orig, oanim)
        hdr = max(tables) // 4 + 2 * n
        new = (cur + 1) & ~1
        b[new:new + hdr] = b[old:old + hdr]
        fbase = (new + hdr + 1) & ~1
        struct.pack_into('>I', b, new + 4, fbase)
        cur = fbase; written = {}; added = 0; peak = 0
        kind = HK_KIND[sp]; piece, (w, h) = src[kind]
        for t in tables:
            fp0 = base + struct.unpack_from('>h', b, old + t // 4)[0]
            ot0 = t if t in otabs else otabs[0]
            n0 = U16(orig, obase + struct.unpack_from('>h', orig, oanim + ot0 // 4)[0])   # body pieces only
            p0 = [bytes(b[fp0 + 2 + 6 * j: fp0 + 8 + 6 * j]) for j in range(min(n0, U16(b, fp0)))]
            box = bh.bbox(p0) if p0 else (-8, -32, 8, 0)
            for i in range(n):
                fp = base + struct.unpack_from('>h', b, old + t // 4 + 2 * i)[0]
                key = (fp, i, t)
                cnt = U16(b, fp); pcs = [bytes(b[fp + 2 + 6 * j: fp + 8 + 6 * j]) for j in range(cnt)]
                ot = t if t in otabs else otabs[0]
                ofp = obase + struct.unpack_from('>h', orig, oanim + ot // 4 + 2 * min(i, on - 1))[0]
                already = max(0, cnt - U16(orig, ofp))
                extra = []
                if i >= k0 and pcs:
                    landed = lie is not None and i >= lie
                    tt = (i - k0 + 1) * HK_STEP
                    if lie is None and tt > 3 * HK_STEP:
                        landed = True          # dazed: short burst, then the drops lie on the ice
                    nslots = 2
                    room = nslots if cap is None else max(0, min(nslots, cap - already))
                    for slot in range(room):
                        x, y = fly(slot, tt, box, HK_VEL, HK_G, landed)
                        x -= (w - 8) // 2; y -= (h - 8)
                        fl = 8 if HK_VEL[slot][0] < 0 else 0
                        extra.append(struct.pack('>bbBB', max(-128, min(127, x)), max(-128, min(127, y)), piece[2], piece[3] | fl) + piece[4:6])
                allp = pcs + extra
                assert len(allp) <= 16
                struct.pack_into('>H', b, cur, len(allp))
                for j, p in enumerate(allp):
                    b[cur + 2 + 6 * j: cur + 8 + 6 * j] = p
                written[key] = cur; added += len(extra); peak = max(peak, already + len(extra))
                off = cur - fbase; assert -32768 <= off < 32768
                struct.pack_into('>h', b, new + t // 4 + 2 * i, off)
                cur += 2 + 6 * len(allp)
        assert cur <= hi, 'Hockey hitblood area overflow'
        shared = [k for k in range(bh.LIST_LEN.get(sp, 35)) if U32(b, lst + 4 * k) in (old, oanim)]   # 17 and 18 share one record in the clean ROM
        for k in shared:
            struct.pack_into('>I', b, lst + 4 * k, new)
        report['anims'].append({'species': sp, 'anim': idx, 'list_indices': shared, 'kind': kind, 'list_entry': hex(lst + 4 * idx), 'old': hex(old), 'new': hex(new),
                                'frames': n, 'directions': len(tables), 'pieces_added': added, 'max_added_per_frame_incl_existing': peak})
    report['end'] = hex(cur)
    return cur, report
