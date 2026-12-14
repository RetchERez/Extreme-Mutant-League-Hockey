"""Football body-part count fixes on top of the v1.0 core gore (see qa/limbs/REPORT.md).

v1.0 (src/v1_0/build_xmlf_v093.py PLAN, build_xmlf_v094.py EXTRA) appends copies of
original pieces to some death frames. Some of those copies are body parts (a second
helmeted head + torso, extra arm/leg chunks), which gives impossible counts. This
removes exactly those copies; copies that are explosion, smoke or debris stay.

Each removal names the v1.0 entry it undoes: (source frame, source piece, x, y).
Frames are absolute within the group's death variant (same numbering as the v1.0
plans and the qa/limbs renders). A removed piece is found by its exact 6 bytes
(the source piece with the v1.0 x/y) among the ADDED pieces only. Pieces already
dropped by the per-frame cap are skipped and reported as not_present.

apply(orig, b) runs after the v1.0 reproduction and the cap loop, before blood.
The frame's piece list is rewritten in place: original pieces first, then the kept
added pieces shifted down, and the count lowered. v1.0 gives every edited frame
its own piece run, so nothing else points at the bytes that move.
"""
import struct

U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]

# group: (death variant, {frame: [(src frame, src piece, x, y), ...]})
REMOVE = {
    # group 0 (brute) route 80-110: the yellow helmeted head f83 p5 is still drawn
    # by the game in 84-85, so the flying copy is a second head
    0: (1, {84: [(83, 5, 38, -44)],
            85: [(83, 5, -49, -22)]}),
    # group 1: the striped stick (f38 p8 / f42 p9) and the yellow stick (f40 p4 /
    # f44 p3) are limb segments; the game already draws its own pair of each, so
    # every copy is a third limb (judged from qa/limbs renders; unsure = remove)
    1: (3, {39: [(40, 4, 17, -66)],
            40: [(40, 4, -65, -55), (38, 8, 23, -63)],
            41: [(40, 4, -71, -42), (38, 8, 28, -53)],
            42: [(40, 4, -73, -29), (38, 8, 34, -35)],
            43: [(40, 4, -73, -15), (38, 8, 39, -18)],
            44: [(44, 3, -74, -12), (42, 9, 43, -12)],
            45: [(44, 3, -76, -8), (42, 9, 46, -8)],
            46: [(44, 3, -77, -5), (42, 9, 48, -5)]}),
    # group 2 (troll) route 40-62: f43 p1 / f44 p1 = helmeted head + torso; f43 p2,
    # f44 p2/p3, f45 p2, f46 p1-p4 = arm/leg chunks; f43 p3 = a clawed hand.
    # Every v1.0 copy in this death is a body part, so all go.
    2: (2, {43: [(43, 3, -30, -45), (43, 2, 28, -51), (43, 1, -25, -63)],
            44: [(43, 3, -35, -52), (44, 3, 22, -45), (44, 1, -31, -61), (44, 2, 33, -37)],
            45: [(43, 3, -42, -45), (44, 3, 27, -43), (43, 1, -35, -64), (43, 2, 43, -29)],
            46: [(43, 3, -48, -33), (46, 4, 33, -25), (43, 1, -43, -57), (43, 2, 49, -24)],
            47: [(43, 3, -50, -23), (46, 4, 38, -19), (46, 1, -52, -35), (45, 2, 55, -16)],
            48: [(43, 3, -52, -14), (46, 4, 42, -12), (46, 2, -57, -14), (46, 3, 63, -8)],
            49: [(43, 3, -54, -8), (46, 4, 45, -8), (46, 3, -60, -8), (46, 1, 62, -6)]}),
    # group 3 (spiky robots / aliens) route 32-43: every copy is one quarter of the game's big burst (f33 p0-p3), so it
    # hung beside the body as a chopped-off half explosion after the real one had faded (2026-12-13, qa/tk2/fr.png)
    3: (2, {33: [(33, 2, -34, -26), (33, 0, -27, -34), (33, 1, 24, -26)],
            34: [(33, 2, -38, -32), (33, 3, 32, -29), (33, 0, -34, -41), (33, 1, 36, -24)],
            35: [(33, 2, -42, -29), (33, 3, 36, -25), (33, 0, -38, -35), (33, 1, 37, -24)],
            36: [(33, 2, -46, -22), (33, 3, 40, -20), (33, 0, -43, -27), (33, 1, 44, -22)],
            37: [(33, 2, -49, -16), (33, 3, 44, -14), (33, 0, -48, -20), (33, 1, 50, -17)],
            38: [(33, 2, -52, -10), (33, 0, -52, -13), (33, 1, 54, -11)],
            39: [(33, 3, 48, -8), (33, 0, -57, -8), (33, 1, 59, -5)]}),
}


def apply(orig, b):
    changes = []
    for g, (variant, frames) in REMOVE.items():
        rec = U32(orig, 0x509f8 + 4 * g)
        ot, fo, po = U32(orig, rec + 10), U32(orig, rec + 14), U32(orig, rec + 18)
        fn, pn = U32(b, rec + 14), U32(b, rec + 18)
        vb = U16(orig, ot + 4 * variant + 2)
        assert fn != fo, f'group {g}: v1.0 frame table not moved'
        for f, items in sorted(frames.items()):
            fi = vb + f
            so, co = U16(orig, fo + 4 * fi), U16(orig, fo + 4 * fi + 2)
            sn, cn = U16(b, fn + 4 * fi), U16(b, fn + 4 * fi + 2)
            pieces = [bytes(b[pn + 6 * (sn + j): pn + 6 * (sn + j + 1)]) for j in range(cn)]
            assert b''.join(pieces[:co]) == orig[po + 6 * so: po + 6 * (so + co)], (g, f)
            added = pieces[co:]
            removed, skipped = [], []
            for sf, sp, x, y in items:
                ss = U16(orig, fo + 4 * (vb + sf))
                p = bytearray(orig[po + 6 * (ss + sp): po + 6 * (ss + sp + 1)])
                p[4] = y & 255; p[5] = x & 255; p = bytes(p)
                if p in added:
                    added.remove(p); removed.append(f'copy(f{sf}.p{sp})@{x},{y}')
                else:
                    skipped.append(f'copy(f{sf}.p{sp})@{x},{y}')   # already dropped by the cap
            new = pieces[:co] + added
            for j, p in enumerate(new):
                b[pn + 6 * (sn + j): pn + 6 * (sn + j + 1)] = p
            struct.pack_into('>H', b, fn + 4 * fi + 2, len(new))
            changes.append({'group': g, 'variant': variant, 'frame': f, 'frame_index': fi,
                            'original': co, 'count_before': cn, 'count_after': len(new),
                            'removed': removed, 'not_present': skipped})
    return {'changes': changes, 'removed_total': sum(len(c['removed']) for c in changes)}
