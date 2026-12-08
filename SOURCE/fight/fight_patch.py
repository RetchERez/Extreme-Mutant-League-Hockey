#!/usr/bin/env python3
"""Hockey fight gore (opt-in --fight in build_v11.py).

1. Faces get damaged as health drops (3 stages: below 75 %, 50 %, 25 % of $7800).
   Damaged copies of every head block (fight_art.py) live in upper ROM. A virtual tile index
   range $0800.. (ROM $10000.., game code, never used as sprite tiles) names them:
   - H1 $DDC6 (fighter draw): store the fighter's stage in RAM, indexed by its palette line
     (left fighter line 1, right line 2; attr byte $38(a5) bits 5-6).
   - H2 $156BA (per sprite piece, before the tile cache): a head block base becomes the
     virtual index for the stage of the piece's palette line (d3 = attr byte).
   - H3 $151BA (tile cache miss, source address): a virtual index points at the damaged art.
     The RAM-tile re-DMA branch at $15218 is moved to the hook too.
2. Chunks fly off on landed punches (H4 $DF92) - see PARTICLES below.
3. Fights start more often (table $1C6CE).
All hook sites are checked against the original bytes first.
"""
import struct, sys, zlib
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(HERE.parent / 'replay'))
import fight_art as FA
from asm68k import Asm as _Asm, listing, W, L


class Asm(_Asm):
    def moveq(self, v, d):
        assert -128 <= v <= 127, v
        super().moveq(v, d)

VLO = 0x0800                 # first virtual tile index
ART = 0x3C0000               # damaged art (one 128 KiB DMA window, never crossed)
KINDS = ('skel', 'robot', 'troll')
# fight chance per check, by Death Index (random 0-$FFFF below this starts a fight)
CHANCE_OLD = (0x80, 0xC0, 0x120, 0x1B0, 0x288)
CHANCE_NEW = (0x100, 0x160, 0x200, 0x280, 0x340)

ORIG = {0xDDC6: '362d0038307c0000',
        0x156BA: '302d00044eb9000150ce4e75',
        0x151BA: 'b87c0800640688bcfffff800eb8c2044',
        0x15214: 'b87c080065a6',
        0x1C6CE: '008000c0012001b00288',
        0xD8CA: '4beeffee4eb90000ee50',
        0xD932: '4eb9000157b0',
        0xDF92: '526d0042397c00140046'}
NP = 24; PSZ = 14             # particles: x, y (1/16 px, sprite coords), vx, vy, frame offset (0 = free), life, attr
HEAD_AT = {'skel': (10, -74), 'robot': (25, -76), 'troll': (26, -52)}   # head centre in the hit frames (anim 3)
ANIMSET = {'skel': 0x1D0F4, 'robot': 0x1D108, 'troll': 0x1D11C}


SQUIRT = ((0x5142, 0xF), (0x5172, 0xA), (0x517B, 0x9), (0x5166, 0xE), (0x5152, 0xE), (0x515A, 0xE))   # squirt frames at $21520
WIN = 0x20000                # a DMA source never crosses a 128 KiB boundary


def art(b):
    """damaged blocks -> (rows [base, key1, key2, key3], art bytes, particle keys, key addresses).
    The game's tile cache keys on a block's first tile index and DMAs the whole block from
    index*32, so every damaged copy only needs one free key ($0800+: game code, never a tile);
    H3 looks the key up in a table of art addresses."""
    rows = []; data = bytearray(); addrs = []
    def put(blk):
        nonlocal data
        at = ART + len(data)
        if at // WIN != (at + len(blk) - 1) // WIN: data += bytes([0xFF]) * (WIN - at % WIN)
        addrs.append(ART + len(data)); data += blk
        return VLO + len(addrs) - 1
    for k in KINDS:
        sz = FA.block_sizes(b, k); heads = set(FA.HEAD[k])
        for base in sorted(heads):                                   # faces only (gloves tried, dropped by the user)
            px = FA.read_block(b, base, sz[base]); vs = []
            i = FA.HEAD[k].index(base) if base in heads else 500 + base
            for st in (1, 2, 3):
                d = FA.damage(k, px, st, 1000 * FA.SET_OF[k] + i) if base in heads else px
                blk = FA.pack_block(d, sz[base]); assert len(blk) % 32 == 0
                vs.append(put(blk))
            rows.append([base, 0] + vs + [0] + vs)
    # the game's blood squirt (anim $2154A, flat red) becomes black oil on a robot fighter
    for base, size in SQUIRT:
        px = FA.read_block(b, base, size); assert any(v == FA.RED for r in px for v in r)
        k = put(FA.pack_block(FA.oil(px), size))
        rows.append([base, 0, 0, 0, 0, k, k, k, k])
    ptile = {}
    for name, px in FA.PARTS.items():
        ptile[name] = put(FA.pack_tile(px))
    return rows, bytes(data), ptile, addrs


def apply(b, org=0x3B0000, ram=0xFFF900, chance=True, particles=True):
    assert len(b) == 0x400000 and b[org:0x400000] == b'\xff' * (0x400000 - org)
    for a, h in ORIG.items():
        assert b[a:a + len(h) // 2].hex() == h, hex(a)
    rows, data, ptile, addrs = art(b)
    vhi = VLO + len(addrs)
    assert ART + len(data) <= 0x400000 and vhi <= 0x1100           # keys stay inside game code ($10000-$21FFF)
    assert len({r[0] for r in rows}) == len(rows)
    lo = min(r[0] for r in rows); hi = max(r[0] for r in rows) + 1
    STAGE = ram                                                  # 4 bytes, by palette line

    a = Asm(org)
    # ---- H1: fighter draw. In: a5 fighter. Replaces move.w $38(a5),d3 / movea.w #0,a0
    a.label('h1')
    a.move('w', '$38(a5)', 'd3')
    a.move('w', 'd0', '-(a7)'); a.move('w', 'd1', '-(a7)')
    a.move('w', '$30(a5)', 'd0')
    a.moveq(0, 'd1'); a.cmp('w', '#$5a00', 'd0'); a.br('bge', 'h1s')
    a.moveq(1, 'd1'); a.cmp('w', '#$3c00', 'd0'); a.br('bge', 'h1s')
    a.moveq(2, 'd1'); a.cmp('w', '#$1e00', 'd0'); a.br('bge', 'h1s')
    a.moveq(3, 'd1')
    a.label('h1s')
    a.move('w', 'd3', 'd0'); a.andi('w', 0x60, 'd0'); a.shift('lsr', 'w', 5, 'd0')
    a.lea(STAGE, 'a0'); a.move('b', 'd1', '(a0,d0.w)')
    a.moveq(0, 'd1'); a.cmpi('l', ANIMSET['robot'], '$24(a5)'); a.br('bne', 'h1r'); a.moveq(1, 'd1')
    a.label('h1r')
    a.move('b', 'd1', '8(a0,d0.w)')                              # robot fighter on this line
    a.move('w', '(a7)+', 'd1'); a.move('w', '(a7)+', 'd0')
    a.raw(W(0x307C) + W(0))                                       # movea.w #0,a0
    a.rts()
    # ---- H2: piece tile -> virtual index. In: a5 piece, d1 tile count, d3 attr byte
    a.label('h2')
    a.move('w', '$4(a5)', 'd0')
    a.cmp('w', '#%d' % lo, 'd0'); a.br('bcs', 'h2go')
    a.cmp('w', '#%d' % hi, 'd0'); a.br('bcc', 'h2go')
    a.move('w', 'd1', '-(a7)'); a.move('w', 'd2', '-(a7)')
    a.move('w', 'd3', 'd2'); a.andi('w', 0x60, 'd2'); a.shift('lsr', 'w', 5, 'd2')
    a.lea(STAGE, 'a0'); a.moveq(0, 'd1'); a.move('b', '(a0,d2.w)', 'd1')
    a.cmp('b', '#3', 'd1'); a.br('bhi', 'h2pop')
    a.tst('b', '8(a0,d2.w)'); a.br('beq', 'h2nr'); a.addq('w', 4, 'd1')
    a.label('h2nr')
    a.move('w', 'd0', '-(a7)')
    a.subi('w', lo, 'd0'); a.add('w', 'd0', 'd0')
    a.lea(0, 'a0'); tbl_fix = len(a.items) - 1                    # lea DIRECT,a0 (patched below)
    a.move('w', '(a0,d0.w)', 'd0'); a.br('beq', 'h2no')          # byte offset of the block's row, 0 = not damaged
    a.lea(0, 'a0'); rows_fix = len(a.items) - 1                   # lea ROWS-8,a0
    a.adda('w', 'd0', 'a0'); a.add('w', 'd1', 'd1'); a.move('w', '(a0,d1.w)', 'd0'); a.br('beq', 'h2no')   # 0: keep
    a.addq('l', 2, 'a7'); a.br('bra', 'h2pop')
    a.label('h2no')
    a.move('w', '(a7)+', 'd0')
    a.label('h2pop')
    a.move('w', '(a7)+', 'd2'); a.move('w', '(a7)+', 'd1')
    a.label('h2go')
    a.jmp(0x150CE)
    # ---- H3: cache miss source. In: d4.l tile index (high word 0). Out: a0 source
    a.label('h3')
    a.cmp('w', '#%d' % VLO, 'd4'); a.br('bcs', 'h3n')
    a.cmp('w', '#%d' % vhi, 'd4'); a.br('bcc', 'h3n')
    a.subi('w', VLO, 'd4'); a.add('w', 'd4', 'd4'); a.add('w', 'd4', 'd4')
    a.lea(0, 'a0'); addr_fix = len(a.items) - 1                   # lea ADDRS,a0
    a.adda('w', 'd4', 'a0'); a.move('l', '(a0)', 'd4'); a.move('l', 'd4', 'a0'); a.rts()
    a.label('h3n')
    a.cmp('w', '#$800', 'd4'); a.br('bcc', 'h3r')
    a.raw(W(0x88BC) + L(0xFFFFF800))                              # or.l #$fffff800,d4
    a.label('h3r')
    a.shift('lsl', 'l', 5, 'd4'); a.move('l', 'd4', 'a0'); a.rts()
    # ---- particles -------------------------------------------------------------------
    PARTS = ram + 0x10; RNG = ram + 4; CNT = ram + 6
    assert PARTS + NP * PSZ <= 0xFFFA80
    CAMX, CAMY = 0xFFB0B6, 0xFFB0B8
    # FINIT ($D8CA, fight screen start, after both fighters are built): clear all particles
    a.label('finit')
    a.move('l', 'a0', '-(a7)'); a.move('w', 'd0', '-(a7)')
    a.lea(PARTS, 'a0'); a.move('w', '#%d' % (NP * PSZ // 2 - 1), 'd0')
    a.label('fi_l'); a.clr('w', '(a0)+'); a.dbra('d0', 'fi_l')
    a.move('w', '(a7)+', 'd0'); a.move('l', '(a7)+', 'a0')
    a.raw(W(0x4BEE) + W(0xFFEE))                                  # lea -$12(a6),a5
    a.jmp(0xEE50)
    # RND: xorshift16 in d0 (own state, the game's random sequence is not touched)
    a.label('rnd')
    a.move('w', RNG, 'd0'); a.br('bne', 'rn1'); a.move('w', '#$1d2b', 'd0')
    a.label('rn1')
    for kind, n in (('lsl', 7), ('lsr', 9), ('lsl', 8)):
        a.move('w', 'd0', '-(a7)')
        if n > 8: a.shift(kind, 'w', 8, 'd0'); a.shift(kind, 'w', n - 8, 'd0')
        else: a.shift(kind, 'w', n, 'd0')
        a.eor('w', 'd0', '(a7)'); a.move('w', '(a7)+', 'd0')
    a.move('w', 'd0', RNG); a.rts()
    # H4 ($DF92, punch lands). a5 attacker, a4 defender, d2 = the game's roll (< $800 = power hit)
    a.label('h4')
    a.addq('w', 1, '$42(a5)'); a.move('w', '#$14', '$46(a4)')     # the two replaced instructions
    a.raw(W(0x48E7) + W(0xFFF0))                                  # movem.l d0-d7/a0-a3,-(a7)
    a.moveq(8, 'd7'); a.move('w', '$34(a5)', 'd1')
    a.cmp('w', '#$800', 'd2'); a.br('bcc', 'h4np'); a.moveq(14, 'd7'); a.shift('lsl', 'w', 2, 'd1')
    a.label('h4np')
    a.cmp('w', '$30(a4)', 'd1'); a.br('bcs', 'h4nk'); a.moveq(22, 'd7')   # this punch knocks him out
    a.label('h4nk')
    a.move('l', '$24(a4)', 'd0'); a.lea(0, 'a2'); fix_skel = len(a.items) - 1
    a.cmp('l', '#%d' % ANIMSET['robot'], 'd0'); a.br('bne', 'h4t1'); a.lea(0, 'a2'); fix_robot = len(a.items) - 1
    a.label('h4t1')
    a.cmp('l', '#%d' % ANIMSET['troll'], 'd0'); a.br('bne', 'h4t2'); a.lea(0, 'a2'); fix_troll = len(a.items) - 1
    a.label('h4t2')
    a.move('w', '$38(a4)', 'd6')
    a.move('l', '(a4)', 'd4'); a.shift('asr', 'l', 8, 'd4'); a.sub('w', CAMX, 'd4'); a.addi('w', 0x80, 'd4')
    a.move('w', '(a2)', 'd0'); a.btst(3, 'd6'); a.br('beq', 'h4nf'); a.neg('w', 'd0')   # drawn mirrored
    a.label('h4nf')
    a.add('w', 'd0', 'd4')
    a.move('l', '$8(a4)', 'd5'); a.shift('asr', 'l', 8, 'd5'); a.sub('w', CAMY, 'd5'); a.addi('w', 0x80, 'd5')
    a.add('w', '$2(a2)', 'd5')
    a.shift('lsl', 'w', 4, 'd4'); a.shift('lsl', 'w', 4, 'd5')
    a.moveq(1, 'd3'); a.move('l', '(a4)', 'd0'); a.sub('l', '(a5)', 'd0'); a.br('bpl', 'h4dr'); a.moveq(-1, 'd3')
    a.label('h4dr')
    a.andi('w', 0x60, 'd6'); a.or_('w', '#$80', 'd6')            # priority + the defender's palette line
    a.subq('w', 1, 'd7')
    a.lea(PARTS, 'a0'); a.moveq(NP - 1, 'd1')
    a.label('h4sp')
    a.tst('w', '$8(a0)'); a.br('beq', 'h4got')
    a.lea('14(a0)', 'a0'); a.dbra('d1', 'h4sp'); a.br('bra', 'h4end')
    a.label('h4got')
    a.br('bsr', 'rnd'); a.move('w', 'd0', 'd2'); a.andi('w', 0xFF, 'd2'); a.subi('w', 0x80, 'd2'); a.add('w', 'd4', 'd2'); a.move('w', 'd2', '(a0)')
    a.br('bsr', 'rnd'); a.move('w', 'd0', 'd2'); a.andi('w', 0xFF, 'd2'); a.subi('w', 0x80, 'd2'); a.add('w', 'd5', 'd2'); a.move('w', 'd2', '$2(a0)')
    a.br('bsr', 'rnd'); a.move('w', 'd0', 'd2'); a.andi('w', 0x0F, 'd2'); a.addi('w', 8, 'd2')
    a.tst('w', 'd3'); a.br('bpl', 'h4vx'); a.neg('w', 'd2')
    a.label('h4vx')
    a.move('w', 'd2', '$4(a0)')
    a.br('bsr', 'rnd'); a.move('w', 'd0', 'd2'); a.andi('w', 0x1F, 'd2'); a.addi('w', 28, 'd2'); a.neg('w', 'd2'); a.move('w', 'd2', '$6(a0)')
    a.move('w', CNT, 'd0'); a.addq('w', 1, 'd0'); a.cmp('w', '#10', 'd0'); a.br('bcs', 'h4c'); a.moveq(0, 'd0')
    a.label('h4c')
    a.move('w', 'd0', CNT); a.add('w', 'd0', 'd0'); a.move('w', '4(a2,d0.w)', '$8(a0)')
    a.move('w', '#90', '$a(a0)')
    a.br('bsr', 'rnd'); a.andi('w', 8, 'd0'); a.or_('w', 'd6', 'd0'); a.move('w', 'd0', '$c(a0)')   # random mirror
    a.lea('14(a0)', 'a0'); a.subq('w', 1, 'd1'); a.br('bmi', 'h4end')
    a.dbra('d7', 'h4sp')
    a.label('h4end')
    a.raw(W(0x4CDF) + W(0x0FFF))                                  # movem.l (a7)+,d0-d7/a0-a3
    a.rts()
    # PFRAME ($D932, once per fight-screen frame, after both fighters): move and draw particles
    a.label('pf')
    a.raw(W(0x48E7) + W(0xFFFE))                                  # movem.l d0-d7/a0-a6,-(a7)
    a.move('w', '64(a7)', 'd7')                                   # frames elapsed (pushed at $D8E6)
    a.cmp('w', '#3', 'd7'); a.br('bls', 'pf1'); a.moveq(3, 'd7')
    a.label('pf1')
    a.subq('w', 1, 'd7'); a.br('bmi', 'pfdraw')
    a.label('pfstep')
    a.lea(PARTS, 'a0'); a.moveq(NP - 1, 'd6')
    a.label('pfl')
    a.tst('w', '$8(a0)'); a.br('beq', 'pfn')
    a.move('w', '$4(a0)', 'd0')
    a.move('w', '(a0)', 'd1'); a.add('w', 'd0', 'd1'); a.move('w', 'd1', '(a0)')
    a.move('w', '$6(a0)', 'd0'); a.move('w', '$2(a0)', 'd1'); a.add('w', 'd0', 'd1'); a.move('w', 'd1', '$2(a0)')
    a.addq('w', 4, '$6(a0)')                                      # gravity
    a.subq('w', 1, '$a(a0)'); a.br('ble', 'pfk')
    a.cmpi('w', 0x160 * 16, '$2(a0)'); a.br('bge', 'pfk')
    a.cmpi('w', 0x50 * 16, '(a0)'); a.br('blt', 'pfk')
    a.cmpi('w', 0x1D0 * 16, '(a0)'); a.br('bgt', 'pfk')
    a.br('bra', 'pfn')
    a.label('pfk')
    a.clr('w', '$8(a0)')
    a.label('pfn')
    a.lea('14(a0)', 'a0'); a.dbra('d6', 'pfl')
    a.dbra('d7', 'pfstep')
    a.label('pfdraw')
    a.lea(PARTS, 'a4'); a.moveq(NP - 1, 'd6')
    a.label('pfd')
    a.move('w', '$8(a4)', 'd0'); a.br('beq', 'pfdn')
    a.lea(0, 'a5'); fix_frames = len(a.items) - 1
    a.adda('w', 'd0', 'a5')
    a.move('w', '(a4)', 'd0'); a.shift('asr', 'w', 4, 'd0')
    a.move('w', '$2(a4)', 'd1'); a.shift('asr', 'w', 4, 'd1')
    a.moveq(0, 'd2'); a.move('w', '$c(a4)', 'd3')
    a.raw(W(0x48E7) + W(0x0208))                                  # movem.l d6/a4,-(a7)
    a.jsr(0xA07E)
    a.raw(W(0x4CDF) + W(0x1040))                                  # movem.l (a7)+,d6/a4
    a.label('pfdn')
    a.lea('14(a4)', 'a4'); a.dbra('d6', 'pfd')
    a.raw(W(0x4CDF) + W(0x7FFF))                                  # movem.l (a7)+,d0-d7/a0-a6
    a.jmp(0x157B0)
    # ---- data
    while a.here() % 4: a.nop()
    a.label('frames')                                             # 1-piece sprite frames, 8 bytes each
    fidx = {}
    for i, (name, t) in enumerate(ptile.items()):
        fidx[name] = 8 * (i + 1)
        a.raw(W(1) + bytes([0xFC, 0xFC, 0x00, 0x00]) + W(t))
    for k, fx in (('skel', fix_skel), ('robot', fix_robot), ('troll', fix_troll)):
        a.label('set_' + k)
        hx, hy = HEAD_AT[k]
        a.raw(W(hx) + W(hy) + b''.join(W(fidx[n]) for n in FA.SETS[k]))
    # ---- table
    while a.here() % 4: a.nop()
    a.label('rows')                                               # 8 keys per block: stage 0-3, then stage 0-3 on a robot
    for r in rows: a.raw(b''.join(W(v) for v in r[1:]))
    a.label('direct')                                             # by tile - lo: byte offset of the row + 16, or 0
    off = {r[0]: 16 * i + 16 for i, r in enumerate(rows)}
    a.raw(b''.join(W(off.get(t, 0)) for t in range(lo, hi)))
    while a.here() % 4: a.nop()
    a.label('addrs')
    a.raw(b''.join(L(x) for x in addrs))
    a.items[tbl_fix] = W(0x41F9) + L(a.labels['direct'])          # lea direct.l,a0
    a.items[rows_fix] = W(0x41F9) + L(a.labels['rows'] - 16)      # lea rows-16.l,a0: row + 2*(stage + 4*robot)
    a.items[addr_fix] = W(0x41F9) + L(a.labels['addrs'])          # lea addrs.l,a0
    for k, fx in (('skel', fix_skel), ('robot', fix_robot), ('troll', fix_troll)):
        a.items[fx] = W(0x45F9) + L(a.labels['set_' + k])          # lea set.l,a2
    a.items[fix_frames] = W(0x4BF9) + L(a.labels['frames'] - 8)    # lea frames-8,a5

    code = a.bytes(); end = org + len(code)
    lst = listing(code[:a.labels['frames'] - org], org)
    assert not any('invalid' in l or 'dc.w' in l for l in lst)
    b[org:end] = code
    b[ART:ART + len(data)] = data

    # ---- hook sites
    def put(at, bs, n):
        assert len(bs) <= n; b[at:at + n] = bs + W(0x4E71) * ((n - len(bs)) // 2)
    put(0xDDC6, W(0x4EB9) + L(a.labels['h1']), 8)                 # jsr h1 ; nop
    put(0x156BA, W(0x4EF9) + L(a.labels['h2']), 12)               # jmp h2 ; nops
    put(0x151BA, W(0x4EB9) + L(a.labels['h3']) + W(0x6008), 16)   # jsr h3 ; bra.s $151CA ; nops
    b[0x15218:0x1521A] = W(0x6500 | ((0x151BA - 0x1521A) & 0xFF))  # bcs.b $151BA (RAM tiles re-DMA via h3)
    if particles:
        put(0xD8CA, W(0x4EB9) + L(a.labels['finit']), 10)        # jsr finit ; nop nop
        put(0xD932, W(0x4EB9) + L(a.labels['pf']), 6)             # jsr pf
        put(0xDF92, W(0x4EB9) + L(a.labels['h4']), 10)            # jsr h4 ; nop nop
    assert listing(bytes(b[0x15218:0x1521A]), 0x15218)[0].endswith('$151ba')
    if chance:
        for i, v in enumerate(CHANCE_NEW): struct.pack_into('>H', b, 0x1C6CE + 2 * i, v)
    rep = {'code': [hex(org), hex(end)], 'art': [hex(ART), hex(ART + len(data))], 'virtual_tiles': [hex(VLO), hex(vhi)],
           'blocks': len(rows), 'keys': len(addrs), 'ram': hex(ram), 'chance': [hex(v) for v in (CHANCE_NEW if chance else CHANCE_OLD)],
           'labels': {k: hex(v) for k, v in a.labels.items()}}
    return end, rep, lst


if __name__ == '__main__':
    src, out = sys.argv[1], sys.argv[2]
    b = bytearray(Path(src).read_bytes())
    end, rep, lst = apply(b)
    print('\n'.join(lst)); print(rep)
