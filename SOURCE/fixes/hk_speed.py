"""Hockey: bit-exact faster replacements for hot routines (no behaviour change).

Called at the very end of hockey() in build_v11.py, after every other patch
and before the checksums. Each replacement gives the same registers
(d0-d7/a0-a6), flags and RAM as the routine it replaces, for every input;
tools/hk_speed_prove.py runs the original and the new code side by side in
the BlastEm 68K core over millions of inputs (sweeps + random) to prove it.
Every patched site is asserted to hold the original bytes first (in the
clean ROM and in the build, so a site another patch changed stops the build).

Free space used: $3F0000-$3FFFFF (asserted all $FF before writing).

1. atan search ($142B8): the arctangent routine $14290 divides the smaller
   of |dx|,|dy| by the larger (q = min<<15 / max) and then binary-searches a
   32-entry threshold table at $1F6AA with five compare/branch levels. The
   search is replaced in place by one byte lookup (KTAB[q] = 4*index, all
   32766 possible q) plus the exact final a0 (ATAB[index]); it then goes to
   the original quadrant dispatch at $14324, so d0/d1/d2/a0 and the flags
   are those of the original.
2. distance+angle ($1427C): the original pushes dx/dy, calls the distance
   routine $1425E (|dx|,|dy| again), pops, pushes, calls $14290, pops. The
   new routine works out |dx|,|dy| and the quadrant once, keeps the distance
   on the stack only while dividing, and uses the same table lookup. Same
   d0 (angle), d1 (distance), d2, a0 and flags (N/Z/V/C from the distance as
   the original's final move.l; X from the quadrant dispatch).
3. sprite list insert walk ($15778, inside $156C6): sprites go into a
   doubly linked list kept sorted by key (forward link = attr byte 3 at
   $E164+8i, back link = word at $E3E6+4i, key at $E3E4+4i, node 0 = head).
   The original walks from the head to the first node with key <= new key
   (O(list)). Every node below the count was inserted by this routine, so
   node n-1 is the previous insert; the new walk starts there and goes
   forward (its key > new key) or backward along the back links (key <=
   new key). The list is sorted, so the insertion point is the same node;
   pieces of one object (same key) now take one step. The link-up code after
   the walk is the original's. Same RAM writes, d0/d1/d4, a0/a1 and flags; d5
   is used as scratch (low word only) and restored by the original pops.
4. VRAM slot search skip loop ($159A8, inside $15990): for each of the 128
   bitmap words ($E526) the original compares the word's free count byte
   ($E626) with the tile count and, when too small, adds 2 to a0 and loops
   (cmp/bgt.w/addq/dbra, 36 cycles a word). The new loop is cmp.b (a1)+,d1 /
   dble (18 cycles); a0 is recomputed from a1 only when a word is tried
   (a0 = $E526 + 2*index), and set to $E626 when all words are skipped, as
   the original leaves it. d0 counts down exactly as the original dbra.
"""
import struct

FREE = (0x3F0000, 0x400000)
U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]

ATAN_TAB = 0x1F6AA          # 32 thresholds (binary-search layout) used by $14290
KTAB = 0x3F0000             # 32766 bytes: 4 * search result for every quotient 0..$7FFD
ATAB = 0x3F8000             # 32 longs: final a0 of the original search for each result
CODE = 0x3F8100             # new routines
CODE_WALK = 0x3F8200
CODE_SLOT = 0x3F8280


class Code:
    """Word emitter with labels; short (8-bit) and word branches fixed up at the end."""
    def __init__(self, org):
        self.org = org; self.b = bytearray(); self.lab = {}; self.fix = []

    def here(self):
        return self.org + len(self.b)

    def w(self, *ws):
        for v in ws:
            self.b += struct.pack('>H', v & 0xFFFF)

    def l(self, *ls):
        for v in ls:
            self.b += struct.pack('>I', v & 0xFFFFFFFF)

    def label(self, n):
        assert n not in self.lab, n
        self.lab[n] = self.here()

    def bs(self, cc, n):            # Bcc.s  (cc: 0 bra, 2 hi, 6 ne, 7 eq, 10 pl, 12 ge)
        self.fix.append(('s', len(self.b), n)); self.w(0x6000 | cc << 8)

    def bw(self, cc, n):            # Bcc.w
        self.w(0x6000 | cc << 8); self.fix.append(('w', len(self.b), n)); self.w(0)

    def done(self):
        for k, at, n in self.fix:
            t = self.lab[n] if isinstance(n, str) else n
            if k == 's':
                d = t - (self.org + at + 2)
                assert -128 <= d < 128 and d != 0, (n, d)
                self.b[at + 1] = d & 0xFF
            else:
                d = t - (self.org + at)
                assert -32768 <= d < 32768
                self.b[at:at + 2] = struct.pack('>h', d)
        return bytes(self.b)


# ---------------------------------------------------------------- atan model
def atan_search(rom, q):
    """The original search $142B8-$14322 as the code walks it: at each of the
    five levels cmp.w (a0),d1 (signed); >= adds (a0 step, d0 step), < adds 2
    to a0. Returns (d0 result, final a0) for quotient q (0 <= q < $7FFE)."""
    S = lambda v: v - 0x10000 if v & 0x8000 else v
    a0 = ATAN_TAB; d0 = 0
    for sa, sd in [(0x20, 0x10), (0x10, 8), (8, 4), (4, 2), (2, 1)]:
        if S(q) >= S(U16(rom, a0)):
            a0 += sa; d0 += sd
        else:
            a0 += 2
    return d0, a0


def atan_tables(rom):
    ktab = bytearray(); ares = {}
    for q in range(0x7FFE):
        k, a0 = atan_search(rom, q)
        assert ares.setdefault(k, a0) == a0          # the final a0 depends on the result only
        ktab.append(4 * k)
    assert sorted(ares) == list(range(32))
    atab = b''.join(struct.pack('>I', ares[k]) for k in range(32))
    return bytes(ktab), atab


# ---------------------------------------------------------------- code
def code_atan_search(at):
    """In place at $142B8 (falls in from the original divide; q in d1.w, 0..$7FFD)."""
    c = Code(at)
    c.w(0x7000)                     # moveq #0,d0        (d0 upper word is already 0 here)
    c.w(0x41F9); c.l(KTAB)          # lea KTAB,a0
    c.w(0x1030, 0x1000)             # move.b 0(a0,d1.w),d0   -> 4*k
    c.w(0x41F9); c.l(ATAB)          # lea ATAB,a0
    c.w(0x2070, 0x0000)             # movea.l 0(a0,d0.w),a0  -> original final a0
    c.w(0xE448)                     # lsr.w #2,d0            -> k
    c.bs(0, 0x14324)                # bra.s $14324 (original quadrant dispatch)
    return c.done()


DIST = (0x2041, 0xE689, 0x4481, 0xD288, 0xE289, 0xD280, 0x2F01, 0x2208)
# movea.l d1,a0 ; lsr.l #3,d1 ; neg.l d1 ; add.l a0,d1 ; lsr.l #1,d1 ; add.l d0,d1 ; move.l d1,-(a7) ; move.l a0,d1
# pushes max + (min - min>>3)>>1 == (2*max + min - min>>3) >> 1, the original $1425E distance; d1 = min again


def code_dist_angle(at):
    """Replacement for $1427C (entered by jmp/jsr; returns to the caller)."""
    c = Code(at)
    c.w(0x2F08)                     # move.l a0,-(a7)        keep a0 for the special path
    c.w(0x4242)                     # clr.w d2
    c.w(0x48C0, 0x6A04, 0x4480, 0x5842)      # ext.l d0 ; bpl.s +4 ; neg.l d0 ; addq.w #4,d2
    c.w(0x48C1, 0x6A04, 0x4481, 0x5042)      # ext.l d1 ; bpl.s +4 ; neg.l d1 ; addq.w #8,d2
    c.w(0xB041)                     # cmp.w d1,d0
    c.bs(2, 'big_x')                # bhi.s
    c.bs(6, 'swap')                 # bne.s
    c.w(*DIST)                      # |dx| == |dy|: distance with max = min, angle result $20
    c.bw(0, 'special')
    c.label('swap')
    c.w(0xC340, 0x5442)             # exg d1,d0 ; addq.w #2,d2
    c.label('big_x')                # d0 = max, d1 = min (longs, upper words 0)
    c.w(*DIST)
    c.w(0x4841, 0xE289, 0x82C0)     # swap d1 ; lsr.l #1,d1 ; divu.w d0,d1
    c.w(0xB27C, 0x7FFE)             # cmp.w #$7ffe,d1
    c.bs(12, 'special')             # bge.s
    c.w(0x7000)                     # moveq #0,d0
    c.w(0x41F9); c.l(KTAB); c.w(0x1030, 0x1000)          # lea KTAB,a0 ; move.b 0(a0,d1.w),d0
    c.w(0x41F9); c.l(ATAB); c.w(0x2070, 0x0000)          # lea ATAB,a0 ; movea.l 0(a0,d0.w),a0
    c.w(0xE448)                     # lsr.w #2,d0
    c.w(0x221F)                     # move.l (a7)+,d1        distance
    c.w(0x588F)                     # addq.l #4,a7           drop the saved a0
    c.label('dispatch')
    c.w(0xD442, 0xD442)             # add.w d2,d2 ; add.w d2,d2   (as $14324)
    c.w(0x4EFB, 0x2002)             # jmp 2(pc,d2.w)  -> handlers, 8 bytes each, same order as $1432C
    c.label('h0'); c.bs(0, 'tail'); c.w(0x4E71, 0x4E71, 0x4E71)
    c.w(0x4440, 0xD07C, 0x0040); c.bs(0, 'tail')        # neg.w d0 ; add.w #$40,d0
    c.w(0x4440, 0xD07C, 0x0080); c.bs(0, 'tail')        # neg.w d0 ; add.w #$80,d0
    c.w(0xD07C, 0x0040); c.bs(0, 'tail'); c.w(0x4E71)   # add.w #$40,d0
    c.w(0x4440, 0xD07C, 0x0100); c.bs(0, 'tail')        # neg.w d0 ; add.w #$100,d0
    c.w(0xD07C, 0x00C0); c.bs(0, 'tail'); c.w(0x4E71)   # add.w #$c0,d0
    c.w(0xD07C, 0x0080); c.bs(0, 'tail'); c.w(0x4E71)   # add.w #$80,d0
    c.w(0x4440, 0xD07C, 0x00C0)                          # neg.w d0 ; add.w #$c0,d0 (falls into tail)
    c.label('tail')
    c.w(0x4A81, 0x4E75)             # tst.l d1 ; rts   (= flags of the original's final move.l (a7)+,d1)
    c.label('special')              # (also q >= $7FFE)
    c.w(0x303C, 0x0020)             # move.w #$20,d0
    c.w(0x221F)                     # move.l (a7)+,d1
    c.w(0x205F)                     # movea.l (a7)+,a0       a0 unchanged, as the original
    c.bs(0, 'dispatch')
    code = c.done()
    assert c.lab['h0'] == c.lab['dispatch'] + 8 and c.lab['tail'] == c.lab['h0'] + 62
    return code


WALK_DONE = bytes.fromhex('11b000034003e24c33b110024002e44c11840003338410023a1f381f4e75')   # original $15792-$157AF


def code_sprite_walk(at, tail='link'):
    """Replacement for the walk $15778-$15791 (entered by jmp). tail='link'
    appends the original link-up + pops ($15792-$157AF); tail='insert' the
    link-up without the pops + rts; tail='rts' just rts (walk-only tests)."""
    c = Code(at)
    c.w(0x7000)                     # moveq #0,d0
    c.w(0x3A04, 0xE24D, 0x5945)     # move.w d4,d5 ; lsr.w #1,d5 ; subq.w #4,d5     d5 = 4m, m = n-1 (previous insert)
    c.bs(7, 'walk')                 # beq.s: m = 0 (empty list) -> from the head, as the original
    c.w(0xB471, 0x5000)             # cmp.w 0(a1,d5.w),d2
    c.bs(4, 'back')                 # bcc.s: new key >= key(m): insertion point is at or before m
    c.w(0x3005, 0xD040)             # move.w d5,d0 ; add.w d0,d0                   prev = m (d0 = 8m)
    c.label('walk')                 # the original forward loop
    c.w(0x1230, 0x0003, 0x4881, 0xD241, 0xD241)   # move.b 3(a0,d0.w),d1 ; ext.w d1 ; add.w d1,d1 ; add.w d1,d1
    c.bs(7, 'done')                 # beq.s (end of list)
    c.w(0xB471, 0x1000)             # cmp.w 0(a1,d1.w),d2
    c.bs(4, 'done')                 # bcc.s
    c.w(0x3001, 0xD040)             # move.w d1,d0 ; add.w d0,d0
    c.bs(0, 'walk')
    c.label('back')                 # d5 = 4*cur, key(cur) <= new key
    c.w(0x3031, 0x5002)             # move.w 2(a1,d5.w),d0   back link p
    c.bs(7, 'bhead')                # beq.s: p = head
    c.w(0xD040, 0xD040)             # add.w d0,d0 ; add.w d0,d0
    c.w(0xB471, 0x0000)             # cmp.w 0(a1,d0.w),d2
    c.bs(5, 'bfound')               # bcs.s: new key < key(p): insert after p
    c.w(0x3A00)                     # move.w d0,d5
    c.bs(0, 'back')
    c.label('bfound')
    c.w(0xD040)                     # add.w d0,d0            d0 = 8p
    c.label('bhead')
    c.w(0x3205)                     # move.w d5,d1           d1 = 4*next (next = cur)
    c.label('done')
    if tail == 'link':
        c.b += WALK_DONE
    elif tail == 'insert':
        c.b += WALK_DONE[:-6] + b'\x4e\x75'
    else:
        c.w(0x4E75)
    return c.done()


def code_slot_skip(at):
    """Replacement for the skip loop at $159A8 (entered by jmp from $159A8,
    also re-entered by the original dbra at $15A46 after a word did not fit)."""
    c = Code(at)
    c.label('loop')
    c.w(0xB219)                     # cmp.b (a1)+,d1
    c.w(0x5FC8); c.fix.append(('w', len(c.b), 'loop')); c.w(0)   # dble d0,loop
    c.bs(14, 'all')                 # bgt.s: every word skipped (d0 = -1)
    c.w(0x41F1, 0x9800)             # lea 0(a1,a1.l),a0
    c.w(0x41E8, 0x18D8)             # lea $18D8(a0),a0     a0 = $FFFFE526 + 2*index  (a1 = $FFFFE627 + index)
    c.w(0x4EF9); c.l(0x159AE)       # jmp $159AE: try this word (original code)
    c.label('all')
    c.w(0x41F8, 0xE626)             # lea $E626.w,a0       as the original after 128 skips
    c.w(0x4EF9); c.l(0x15A4A)       # jmp $15A4A (addq.w #1,d0 ; pops ; tst.w d0 ; rts)
    return c.done()


# original bytes at every site this module writes (checked against the clean ROM and the build)
SITE_ATAN_SEARCH = (0x142B8, bytes.fromhex('424041f90001f6aab2506c3041e80002b2506c3441e80002b250'))
SITE_DIST_ANGLE = (0x1427C, bytes.fromhex('3f003f0161dc'))
DIST_ANGLE_CALLERS = [0x4F46, 0x579A, 0x15452, 0x15468]       # jsr $1427C.l -> jsr new
SITE_SLOT = (0x159A8, bytes.fromhex('b2196e000098'))
SITE_WALK = (0x15778, bytes.fromhex('7000600ab471100064103001d040123000034881d241d24166ea') + WALK_DONE)


def build(orig):
    """-> list of (addr, bytes, original bytes there or None for free space), report."""
    ktab, atab = atan_tables(orig)
    s_code = code_atan_search(SITE_ATAN_SEARCH[0])
    assert len(s_code) == len(SITE_ATAN_SEARCH[1])
    da = code_dist_angle(CODE)
    assert CODE + len(da) <= CODE_WALK
    wk = code_sprite_walk(CODE_WALK)
    assert CODE_WALK + len(wk) <= CODE_SLOT
    sl = code_slot_skip(CODE_SLOT)
    w = [(KTAB, ktab, None), (ATAB, atab, None), (CODE, da, None), (CODE_WALK, wk, None), (CODE_SLOT, sl, None),
         (SITE_SLOT[0], b'\x4e\xf9' + struct.pack('>I', CODE_SLOT), SITE_SLOT[1]),
         (SITE_WALK[0], b'\x4e\xf9' + struct.pack('>I', CODE_WALK), SITE_WALK[1][:6]),
         (SITE_ATAN_SEARCH[0], s_code, SITE_ATAN_SEARCH[1]),
         (SITE_DIST_ANGLE[0], b'\x4e\xf9' + struct.pack('>I', CODE), SITE_DIST_ANGLE[1])]
    for a in DIST_ANGLE_CALLERS:
        w.append((a, b'\x4e\xb9' + struct.pack('>I', CODE), b'\x4e\xb9' + struct.pack('>I', 0x1427C)))
    assert orig[SITE_WALK[0]:SITE_WALK[0] + len(SITE_WALK[1])] == SITE_WALK[1]
    return w, {'dist_angle': CODE}


def apply(orig, b):
    import os
    if os.environ.get('HK_SPEED') == 'off':          # QA only: same build without these patches (before/after timing)
        return {'routines': [], 'disabled': 'HK_SPEED=off'}
    assert orig[ATAN_TAB:ATAN_TAB + 64] == b[ATAN_TAB:ATAN_TAB + 64]
    assert b[FREE[0]:FREE[1]] == b'\xff' * (FREE[1] - FREE[0]), 'speed tables area $3F0000-$3FFFFF not free'
    writes, rep = build(orig)
    for a, data, old in writes:
        if old is not None:
            assert orig[a:a + len(old)] == old, 'not the original bytes at %X' % a
            assert b[a:a + len(old)] == old, 'site changed by another patch: %X' % a
        else:
            assert FREE[0] <= a and a + len(data) <= FREE[1]
        b[a:a + len(data)] = data
    return {'routines': [
        {'name': 'atan search', 'at': '$142B8', 'how': 'binary search -> KTAB/ATAB lookup ($3F0000/$3F8000), then the original dispatch'},
        {'name': 'distance+angle', 'at': '$1427C', 'how': 'jmp $%06X (one pass, table lookup); its 4 jsr callers call it directly' % rep['dist_angle']},
        {'name': 'sprite list insert walk', 'at': '$15778', 'how': 'jmp $%06X (walk from the previous insert, both directions)' % CODE_WALK},
        {'name': 'VRAM slot search skip loop', 'at': '$159A8', 'how': 'jmp $%06X (cmp.b/dble loop, a0 from a1 on a hit)' % CODE_SLOT}],
        'free_used': '$%06X-$%06X' % (FREE[0], max(a + len(d) for a, d, o in writes if o is None) - 1)}


# ---------------------------------------------------------------- proofs (tools/hk_speed_prove.py)
def tests(orig, built):
    """Each test runs 'orig' and 'new' on the same inputs in the harness ROM
    (the built ROM plus 'extra' blobs: relocated copies of the original code)."""
    HA = 0x3E2000
    blk = orig[0x1425E:0x1436C]         # $1425E distance, $1427C dist+angle, $14290 atan + handlers (pc-relative)
    reloc = lambda a: HA + (a - 0x1425E)
    sweep_setup = HA + 0x200            # d0.w = (n & $3FF) - $200, d1.w = (n >> 10 & $3FF) - $200
    sw = bytes.fromhex('203900ff0010 2200 024003ff 04400200 e089 e489 024103ff 04410200'
                       ' 33c000ff0012 33c100ff0016 4e75'.replace(' ', ''))
    q_setup = HA + 0x240                # every quotient: m = n & $7FFF (sign bit 15) against max $7FFF
    qs = bytes.fromhex('203900ff0010 3200 02417fff 0800000f 6702 4441 343c7fff 08000010 6702 4442'
                       ' 08000012 6704 343c8000 08000011 6702 c342 33c200ff0012 33c100ff0016 4e75'.replace(' ', ''))
    # (sign bit 16), or $8000 (bit 18); bit 17 swaps dx/dy
    small = {'d0': (15, 0xFFFFFFFF, 0, 0), 'd1': (15, 0xFFFFFFFF, 0, 0)}   # wide magnitude spread, both signs
    extra = [(HA, blk), (sweep_setup, sw), (q_setup, qs)]
    orig_k = atan_tables(orig)[0][0x1234]
    t = []
    for name, o, n in (('atan', reloc(0x14290), 0x14290), ('dist_angle', reloc(0x1427C), CODE)):
        t.append({'name': name + '_allq', 'orig': o, 'new': n, 'regs': {'d0': (0, 0, 0, 1)}, 'setup': q_setup,
                  'extra': extra, 'cases': 1 << 19, 'note': 'every quotient 0..$7FFF, all sign/order combinations'})
        t.append({'name': name + '_sweep1024', 'orig': o, 'new': n, 'regs': {'d0': (0, 0, 0, 1)}, 'setup': sweep_setup,
                  'extra': extra, 'cases': 1 << 20, 'note': 'exhaustive dx,dy in -512..511'})
        t.append({'name': name + '_random', 'orig': o, 'new': n, 'regs': small, 'extra': extra, 'cases': 2000000,
                  'note': 'random registers, dx/dy magnitudes spread by random shifts'})
        t.append({'name': name + '_control', 'orig': o, 'new': n, 'regs': {'d0': (0, 0, 0, 1)}, 'setup': q_setup,
                  'extra': extra, 'cases': 1 << 16, 'poke': [(KTAB + 0x1234, bytes([orig_k ^ 4]))],
                  'note': 'NEGATIVE CONTROL: one KTAB entry altered; must report mismatches'})
        t.append({'name': name + '_full16', 'orig': o, 'new': n, 'regs': {'d0': (0, 0xFFFFFFFF, 0, 0), 'd1': (0, 0xFFFFFFFF, 0, 0)},
                  'extra': extra, 'cases': 2000000, 'note': 'uniform random 32-bit registers'})
    # sprite list: setup builds a random sorted list with the ORIGINAL insert code, then one more node
    SW = 0x3E3000
    oins = SW + 0x300                   # original $15778-$157A9 (walk + link-up) + rts
    owalk = SW + 0x380                  # original walk $15778-$15791 + rts
    ins_blob = orig[0x15778:0x157AA] + b'\x4e\x75'
    walk_blob = orig[0x15778:0x15792] + b'\x4e\x75'
    c = Code(SW)
    c.w(0x4EB9); c.l(0x1568E)                                  # jsr $1568E: empty list, count 1
    c.w(0x41F8, 0xE164, 0x43F8, 0xE3E4)                        # lea $E164.w,a0 ; lea $E3E4.w,a1
    c.bw(1, 'rnd'); c.w(0x3C00, 0x0246, 0x0003, 0xDC46)        # bsr rnd ; move.w d0,d6 ; andi.w #3,d6 ; add.w d6,d6
    c.w(0x45FA); c.fix.append(('w', len(c.b), 'km')); c.w(0)   # lea km(pc),a2
    c.w(0x3C32, 0x6000)                                        # move.w 0(a2,d6.w),d6    key mask 3/$1F/$FF/$FFFF
    c.bw(1, 'rnd'); c.w(0x3A00, 0x0245, 0x003F)                # K = (r & $3F) + (r' & $F): 0..78 nodes
    c.bw(1, 'rnd'); c.w(0x0240, 0x000F, 0xDA40)
    c.bs(0, 'chk')
    c.label('ins')
    c.w(0x3838, 0xE524, 0x5278, 0xE524, 0xE74C)               # n = count ; count++ ; d4 = 8n
    c.bw(1, 'rnd'); c.w(0xC046, 0x3400)                        # key = r & mask -> d2
    c.w(0x3204, 0xE249, 0x3382, 0x1000)                        # key(n) = d2
    c.w(0x4EB9); c.l(oins)                                     # original walk + link-up
    c.label('chk'); c.w(0x51CD); c.fix.append(('w', len(c.b), 'ins')); c.w(0)   # dbra d5,ins
    c.w(0x3838, 0xE524, 0xE74C)                                # the tested node: d4 = 8*count
    c.bw(1, 'rnd'); c.w(0xC046)
    c.w(0x33C0); c.l(0xFF001A); c.w(0x33C4); c.l(0xFF0022)     # IN d2.w = key, IN d4.w = 8n
    c.w(0x23FC); c.l(0xFFFFE164); c.l(0xFF0030); c.w(0x23FC); c.l(0xFFFFE3E4); c.l(0xFF0034)   # IN a0, a1
    c.w(0x3204, 0xE249, 0x3380, 0x1000)                        # key(n) = key (as the original, before the walk)
    c.w(0x4E75)
    c.label('rnd')
    c.w(0x2039); c.l(0xFF0800); c.bs(6, 'seeded'); c.w(0x203C); c.l(0x1234567B)
    c.label('seeded')
    c.w(0x2200, 0xE189, 0xEB89, 0xB380, 0x2200, 0x4241, 0x4841, 0xE289, 0xB380, 0x2200, 0xEB89, 0xB380)
    c.w(0x23C0); c.l(0xFF0800); c.w(0x4E75)
    c.label('km'); c.w(0x0003, 0x001F, 0x00FF, 0xFFFF)
    sblob = c.done()
    assert len(sblob) < 0x300
    nwalk = SW + 0x400; nins = SW + 0x480
    ex2 = [(SW, sblob), (oins, ins_blob), (owalk, walk_blob), (nwalk, code_sprite_walk(nwalk, 'rts')),
           (nins, code_sprite_walk(nins, 'insert'))]
    lst = [(0xFFE164, 0x290), (0xFFE3E4, 0x148), (0xFFE524, 2)]
    t.append({'name': 'sprite_walk', 'orig': owalk, 'new': nwalk, 'setup': SW, 'extra': ex2, 'mem': lst,
              'out_mask': {'d5': 0xFFFF0000}, 'ccr_mask': 0, 'cases': 1000000,
              'note': 'random sorted lists of 0..78 nodes (keys masked to 2/5/8/16 bits), walk only; d5.w is scratch '
                      '(restored by the pops), flags are overwritten by the link-up'})
    t.append({'name': 'sprite_insert', 'orig': oins, 'new': nins, 'setup': SW, 'extra': ex2, 'mem': lst,
              'out_mask': {'d5': 0xFFFF0000}, 'ccr_mask': 0x10, 'cases': 1000000,
              'note': 'walk + original link-up, RAM compared; N/Z/V/C come from the pops that follow'})
    t.append({'name': 'sprite_control', 'orig': oins, 'new': nins, 'setup': SW, 'extra': ex2, 'mem': lst,
              'out_mask': {'d5': 0xFFFF0000}, 'ccr_mask': 0x10, 'cases': 100000,
              'poke': [(nins + 0x0E, b'\x65')],
              'note': 'NEGATIVE CONTROL: start-direction test flipped (bcc -> bcs); must report mismatches'})
    # VRAM slot search $15990: random bitmaps ($E526, 128 words) and free counts ($E626), d1 = 1..16 tiles
    SS = 0x3E4000
    c = Code(SS)
    c.bw(1, 'rnd'); c.w(0x3C00, 0x0246, 0x0003, 0xDC46, 0xDC46)        # d6 = 4*(r & 3)
    c.w(0x45FA); c.fix.append(('w', len(c.b), 'cm')); c.w(0)           # lea cm(pc),a2
    c.w(0x2C32, 0x6000)                                                # move.l 0(a2,d6.w),d6   count mask
    c.bw(1, 'rnd'); c.w(0x3A00, 0x0245, 0x0003)                        # d5 = extra OR passes 0..3 (bitmap density)
    c.w(0x41F8, 0xE526, 0x7E3F)                                        # lea $E526.w,a0 ; moveq #63,d7
    c.label('bm'); c.bw(1, 'rnd'); c.w(0x2400, 0x3805); c.bs(0, 'bc')  # move.l d0,d2 ; move.w d5,d4
    c.label('bo'); c.bw(1, 'rnd'); c.w(0x8480)                         # or.l d0,d2
    c.label('bc'); c.w(0x51CC); c.fix.append(('w', len(c.b), 'bo')); c.w(0)   # dbra d4,bo
    c.w(0x20C2); c.w(0x51CF); c.fix.append(('w', len(c.b), 'bm')); c.w(0)    # move.l d2,(a0)+ ; dbra d7,bm
    c.w(0x7E1F)                                                        # moveq #31,d7
    c.label('ct'); c.bw(1, 'rnd'); c.w(0xC086, 0x20C0); c.w(0x51CF); c.fix.append(('w', len(c.b), 'ct')); c.w(0)
    c.bw(1, 'rnd'); c.w(0x0240, 0x000F, 0x5240)                        # d1 = (r & 15) + 1
    c.w(0x33C0); c.l(0xFF0016); c.w(0x4E75)
    c.label('rnd')
    c.w(0x2039); c.l(0xFF0800); c.bs(6, 'seeded'); c.w(0x203C); c.l(0x2468ACE1)
    c.label('seeded')
    c.w(0x2200, 0xE189, 0xEB89, 0xB380, 0x2200, 0x4241, 0x4841, 0xE289, 0xB380, 0x2200, 0xEB89, 0xB380)
    c.w(0x23C0); c.l(0xFF0800); c.w(0x4E75)
    c.label('cm'); c.l(0x03030303, 0x0F0F0F0F, 0x1F1F1F1F, 0xFFFFFFFF)
    sblob = c.done()
    oslot = SS + 0x200
    ex3 = [(SS, sblob), (oslot, orig[0x15990:0x15A54])]
    t.append({'name': 'slot_search', 'orig': oslot, 'new': 0x15990, 'setup': SS, 'extra': ex3,
              'mem': [(0xFFE526, 0x180)], 'cases': 1000000,
              'note': 'whole $15990 (original relocated vs patched), random bitmaps of 4 densities and free counts '
                      'masked to 2/4/5/8 bits, d1 = 1..16'})
    t.append({'name': 'slot_control', 'orig': oslot, 'new': 0x15990, 'setup': SS, 'extra': ex3,
              'mem': [(0xFFE526, 0x180)], 'cases': 50000, 'poke': [(CODE_SLOT + 0x0E, b'\x18\xDA')],
              'note': 'NEGATIVE CONTROL: a0 off by 2 on a hit; must report mismatches'})
    return t
