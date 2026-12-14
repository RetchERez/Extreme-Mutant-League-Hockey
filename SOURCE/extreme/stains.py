#!/usr/bin/env python3
"""Lasting blood stains on the ice (Hockey) and field (Football). Opt-in: build_v11.py --stains.

Hockey (all addresses from the clean ROM; QA scripts and captures in qa/stains/):
- The rink is plane B ($E000, 64x32 cells), drawn from one ROM map at $24D08 (64 x 113 cells,
  header $24CFC: pattern pointer $28588, first tile 1, $3DE tiles, width $40, height $71).
  Plain ice is the word $2125 (palette 1, blank tile $125); index 0 shows the backdrop (ice colour).
- Plane scrolling is generic: struct $B0B2 (plane B) = +0 VRAM base, +4/+6 camera pixel,
  +$C map pointer, +$10/+$12 window cell position, +$14 draw callback ($14E6A, stored by $14CC6).
  The callback gets d0 = plane size (w<<16|h), d2/d3 = map cell (x<<16|y), d4 = size (w<<16|h),
  a1 = map, a5 = struct, and queues one VRAM DMA per row through $14806 (a0 src, d1 VRAM, d0 bytes).
  Plane cell = map cell mod plane size; all 32 rows of the window are live.
- Death: state 18 sub 0 ($8A74, via table $1BC66) clears the velocity and starts the death
  animation, then ends at $8AC4 with addq.b #1,$71(a5); rts. Species = byte 7 of the record at
  +$36 (1 skeleton, 2 robot, 3 troll, 4 goalie). World -> map pixel: x+$100, y+$1CD ($5AC2).

What the patch does:
- $24CFC: pattern pointer -> a copy of the rink patterns + 16 stain tiles, count $3DE -> $3EE,
  so the stain tiles load (tiles $3DF-$3EE) and are reserved in the tile allocator wherever the rink is.
- $8AC4: jmp to the death hook: 1-2 splats of 2x2 cells around the body (blood / oil / bone remains); each splat is
  one RAM list entry (top-left cell, style, mask of its cells that are plain ice, death frame); only the masked
  cells are ever written, and they are queued to VRAM at once when on the live window.
- $14CD0: draw callback -> wrapper: original draw first, then one queued word per stain cell inside the drawn
  rectangle (DMA queue is FIFO, so the stain lands after the row; list order = death order, so the newest splat wins
  a shared cell). One unsigned compare rejects a splat whose two rows miss the rectangle.
- Nametable words come from a ROM table (4 words per style), so styles can reuse the tiles flipped: bone remains have
  4 styles (bone + skull, mirrored; two bones, mirrored) from one 2x2 set, no upside-down skull.
- The list is cleared when the period byte $FFB076 changes (new period / new game); 165 splats (~80 deaths) fit.
- Replays (the game's own, top-level state $B05E = 7): every entry carries the absolute number of the recorded frame
  of its death ($9D2C ring drop / $9D04 stream reset keep the frame base); the hook in the replay frame draw ($9F86)
  hides splats whose death is later than the replayed frame (each hidden cell gets what should show there: the
  newest shown splat covering it, else the ROM ice word) and shows them again when the replay reaches it; the replay
  exit ($9F5E) shows every hidden splat again, oldest first.

Football: see the comment block above fb_code (plane A cells over the field, per-frame pass at the end of the
camera follow $C6EBE and after the full redraw $C4F88, death hook $C95D8, replay hooks $1248/$138C/$13BA/$1A52;
cleared when the half or the field changes and whenever the game block is wiped (new game, demo, back to setup: FB_NEWGAME_SITES); 128 splats per half in RAM $FF0000-$FF031E; bone remains in 4 styles
from 4 tiles, $7DA/$7DB + $7E0/$7E1). The pass skips its walk when nothing it reads changed (camera cell, buffer
origin, replay step, list, play) for FB_PASSES passes in a row, so a still camera costs ~60 cycles.
In-field speech screens (coach, referee, player intros) and the score panels: the hook at $DBF34 takes every stain
off in the field redraw before the bubble is drawn, and the pass keeps them off while bubble or panel cells sit in
plane A rows 6-7 (their captions are sprites at the same priority as the stains), then draws them back.

Hockey keeps a JMP to the draw callback at v1.0's address $327F3A: the game holds that pointer in RAM, so save states
made on v1.0 keep working (code starts at $327F40).
"""
import struct, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'replay'))
from asm68k import Asm, listing, W, L, ea  # noqa: E402

U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]

# ------------------------------------------------------------------ art
# 16x16 stains drawn as 2x2 tiles (TL, TR, BL, BR). Characters map to palette indices per game.
ART = {
    'blood_a': [
        '................',
        '......oo........',
        '.....orro..oo...',
        '....orrrro.oro..',
        '..oorrrrrrorro..',
        '.orrrrrrrrrrro..',
        '.orrrdrrrrrrro..',
        '..orrrrrrrdrrro.',
        '..orrrrrrrrrrro.',
        '.orrrrrrdrrrro..',
        '.orrdrrrrrrro...',
        '..orrrrrrrrro...',
        '...oorrrorro....',
        '.....oo.ooo..o..',
        '............oro.',
        '.............o..'],
    'blood_b': [
        '..o.............',
        '.oro....oo......',
        '..o....orro.....',
        '......orrro.oo..',
        '...oooorrrrorro.',
        '..orrrrrrrrrrro.',
        '.orrrrrdrrrrro..',
        '.orrrrrrrrrrro..',
        '..orrrrrrrrrrro.',
        '..orrrdrrrrrrro.',
        '...orrrrrrrrro..',
        '....oorrrrroo...',
        '......ooroo..o..',
        '........o...oro.',
        '.............o..',
        '................'],
    'oil': [
        '................',
        '.....kkkk.......',
        '...kkkkkkkk.....',
        '..kkkggkkkkk.kk.',
        '..kkgskkkkkkkkk.',
        '.kkkkkkkkkkkkk..',
        '.kkkkkkkkgkkkk..',
        '.kkkkkkkkskkkkk.',
        '..kkkkkkkkkkkkk.',
        '..kkkkgkkkkkkk..',
        '...kkkkkkkkkk...',
        '....kkkkkkk.....',
        '......kkk..kk...',
        '...........kk...',
        '................',
        '................'],
    'bone': [
        '.kk.......kk....',
        'kwwk.....kwwk...',
        'kwwwkkkkkkwsk...',
        '.kswwwwwwwwsk...',
        'kwssskkkkksswk..',
        'kssk.gggg.kssk..',
        '.kk.......gkk...',
        '................',
        '........kkkkk...',
        '.kk....kwwwwwk..',
        'kwsk..kwwwwwwsk.',
        'kssk..kwkkwkksk.',
        '.kkg..kwkkwkksk.',
        '..g...kswwkwssk.',
        '.......kswwssk..',
        '........kkkkkg..'],
}
SETS = ('blood_a', 'blood_b', 'oil', 'bone')
# Football guts (2026-12-13, user: brains and intestines, 'whatever is gorey enough'): every other flesh death leaves a
# tangle of intestines (salmon/pink, palette line 3) in blood instead of the second blood layout. Football draws only the top half and turns it
# 180 degrees for the bottom, so the heap is the top half twice. Same 2 tiles as blood_b: no new VRAM.
ART['guts'] = [
    '................',
    '..ooo....oooo...',
    '.opppo..oppsso..',
    'opsssmooopssmmo.',
    'osmoosmosmoosmo.',
    'osmrrosmsmorrsmo',
    '.ommorrommorrrmo',
    '..oorrrrrrrrrooo',
    'ooorrrrrrrrroo..',
    'omrrrommorrommo.',
    'omsrromsmsorrmso',
    '.omsoomsomsoomso',
    '.ommsspooomssspo',
    '..ossppo..opppo.',
    '...oooo....ooo..',
    '................',
]
FB_SETS = ('blood_a', 'guts', 'oil', 'bone')
HK_SETS = FB_SETS            # 2026-12-13: Hockey flesh deaths leave the same gut pile (full 16x16) in place of blood_b
HK_PAL3 = {'.': 0, 'o': 5, 'r': 7, 'd': 15, 'p': 12, 's': 12, 'm': 13}   # Hockey palette line 3 (same in all 23 arenas)
HK_LINE3 = {1}               # tile sets drawn with palette line 3
FB_PAL3 = {'.': 0, 'o': 15, 'r': 10, 'd': 3, 'p': 2, 's': 7, 'm': 5}   # palette line 3 (same in every match): guts set
FB_LINE3 = {1}                                  # kinds drawn with palette line 3
# Bone remains: 4 styles from the one 2x2 bone set (no extra tiles in Hockey). Per cell (TL, TR, BL, BR):
# (quadrant of the 16x16 art 0 TL 1 TR 2 BL 3 BR, flip 1 = H, 2 = V, 3 = both). Bone + skull, mirrored; two bones
# (bottom row = the top row turned 180 degrees, no skull), mirrored. No upside-down skull.
BONE_STYLES = (((0, 0), (1, 0), (2, 0), (3, 0)),
               ((1, 1), (0, 1), (3, 1), (2, 1)),
               ((0, 0), (1, 0), (1, 3), (0, 3)),
               ((1, 1), (0, 1), (0, 2), (1, 2)))


def tiles16(rows, pal):
    """16x16 art -> 4 Genesis tiles (TL, TR, BL, BR), 32 bytes each."""
    out = b''
    for ty in (0, 8):
        for tx in (0, 8):
            for y in range(8):
                r = rows[ty + y][tx:tx + 8]
                px = [pal[ch] for ch in r]
                out += bytes((px[i] << 4) | px[i + 1] for i in range(0, 8, 2))
    return out


# Hockey palette 1 entries that are the same in all 23 arenas (measured, qa/stains/REPORT.md):
# 1 = $208 maroon, 4 = $048 brown, 10 = $42E red, 12 = $EEE, 13 = $888, 14 = $444, 15 = $000
HK_PAL = {'.': 0, 'o': 1, 'r': 10, 'd': 1, 'k': 15, 'g': 14, 's': 13, 'w': 12}


class A(Asm):
    """asm68k.Asm plus the few extra forms used here."""
    def lsl_w(self, n, d): self.shift('lsl', 'w', n, d)
    def lsr_w(self, n, d): self.shift('lsr', 'w', n, d)
    def asr_w(self, n, d): self.shift('asr', 'w', n, d)
    def asr_l(self, n, d): self.shift('asr', 'l', n, d)

    def movem_load(self, mask_d, mask_a, src_a):
        """movem.l (aN),regs (no increment)"""
        self.raw(W(0x4CD0 | int(src_a[1])) + W(mask_d | (mask_a << 8)))

    def movea_w(self, src, a):
        m, r, x = ea(src, 'w'); self.raw(W(0x3040 | (int(a[1]) << 9) | (m << 3) | r) + x)

    def suba_l_self(self, a):
        self.raw(W(0x91C8 | (int(a[1]) << 9) | int(a[1])))  # suba.l aN,aN


# ------------------------------------------------------------------ hockey
HK_MAP, HK_HDR, HK_ICE = 0x24D08, 0x24CFC, 0x2125
HK_PB = 0xFFFFB0B2           # plane B scroll struct
HK_PERIOD = 0xFFFFB076       # period byte
HK_ALTVIEW = 0xFFFFBDBA      # nonzero = other rink view ($5AC2 swaps axes); no stains then
HK_DMA = 0x14806
HK_DRAW = 0x14E6A
HK_DEATH_SITE = 0x8AC4       # addq.b #1,$71(a5); rts
HK_TICK_SITE = 0x8ACA        # lea $18(a5),a5; btst #7,6(a5): second death step, run every update while the body's animation plays
HK_LAND = {1: 6, 2: 12, 3: 3, 4: 5}   # species: animation frame ($22 of the player) in which the remains land; the stains
                             # appear then (2026-12-13; they used to appear at the death call, about 22 frames before a troll bursts)
HK_CB_SITE = 0x14CD0         # long immediate of move.l #$14E6A,$14(a5)
# splat layouts (dx, dy of the 16x16 top-left from the feet, style); the game leaves the corpse
# (about 54x24 px, its own red pool or bone pile included) on the ice, so splats sit at its edges.
# Styles: 0 blood_a, 1 blood_b, 2 oil, 3-6 bone (BONE_STYLES). Every other death of a kind uses layout B.
SPLATS = {'flsa': [(-40, -22, 0), (24, -14, 1)],
          'flsb': [(-36, -12, 1), (22, -24, 0)],
          'robo': [(-8, -20, 2)],
          'robb': [(-8, -20, 2)],
          'skla': [(-38, -20, 3), (22, -14, 5)],
          'sklb': [(-34, -12, 6), (20, -24, 4)]}
HK_V10_WRAP = 0x327F3A       # v1.0's wrap entry (build/final/xmlh_v1.0.json): JMP stub kept there for old save states
HK_MAGIC = 0x5B1A            # header word $FFF408: list layout marker
HK_N = 165                   # splats kept (6 bytes each: top-left cell | hidden<<15, style, cell mask, death frame)
ES = 6
# replay (the game's own, $9DD0; top-level state $B05E = 7). Stream: struct $C2BE (+$A head, +$C read cursor,
# buffer $FF0000, $8000 bytes), $C2CE = frames held. Frame i of a replay (1 = oldest) = absolute BASE + i.
HK_STATE, HK_FRAMES, HK_CUR = 0xFFFFB05E, 0xFFFFC2CE, 0xFFFFC2CA
HK_RF_SITE = 0x9F86          # jsr $14548 (first read of a replay frame, in $9F82)
HK_DROP_SITE = 0x9D2C        # subq.w #1,$c2ce.w; movea.l (a7)+,a5 (ring dropped its oldest frame)
HK_RST_SITE = 0x9D04         # clr.w $c2ce.w; clr.w $c2d2.w (stream reset)
HK_SKIPF = 0xFFFFF822        # set by src/replay/hk_autoreplay.py while the auto replay skips ahead with the display off
HK_NEWGAME_SITE = 0xB2C4     # jsr $24F8 (period := 0) in $B2B0, the clock set-up of the game init $B172 (bsr at $B17A):
                             # once per new game, attract demo and playoff games included
HK_EXIT_SITE = 0x9F5E        # lea $c2be.w,a5; move.w -6(a6),$c(a5) (replay exit)


def style_quads():
    """per style: 4 x (set index, quadrant, flip) for the cells TL, TR, BL, BR"""
    out = [[(s, q, 0) for q in range(4)] for s in range(3)]
    for st in BONE_STYLES:
        out.append([(3, q, f) for q, f in st])
    return out


def hk_words(t0):
    """ROM word table: 4 nametable words per style (palette 1 like the ice, guts palette 3, flips per cell)"""
    return b''.join(W((0x6000 if s in HK_LINE3 else 0x2000) | (f << 11) | (t0 + 4 * s + q)) for sty in style_quads() for s, q, f in sty)


def _btst_dyn(d, disp, a):
    """btst dN,disp(aM)"""
    return W(0x0100 | (int(d[1]) << 9) | (5 << 3) | int(a[1])) + W(disp)


def hk_code(org, ram, t0, tbl=None):
    CNT, PER, BASE, ANYHID, NDEATH, MAG, ENT = ram, ram + 2, ram + 4, ram + 6, ram + 7, ram + 8, ram + 16
    PEND = ram + 12                        # word: bit n = player record n died and his stains have not landed yet
    DIRTY = ram + 10                       # rows were drawn without stains during an auto-replay skip-ahead
    T = tbl or {}
    WT = T.get('words', 0)
    a = A(org)
    # ---- chkper: clear the list when the period byte changes (stored +1, so 0 = never set)
    a.label('chkper')
    a.cmpi('w', HK_MAGIC, MAG)             # not our layout (power-on RAM, or a save state made on v1.0 whose list held
    a.br('beq', 'chk_m')                   # single cells): start empty
    a.move('w', '#%d' % HK_MAGIC, MAG)
    a.clr('w', CNT)
    a.clr('b', ANYHID)
    a.label('chk_m')
    a.move('w', '#0', 'd0')
    a.move('b', HK_PERIOD, 'd0')
    a.addq('w', 1, 'd0')
    a.cmp('w', PER, 'd0')
    a.br('beq', 'chk_ok')
    a.move('w', 'd0', PER)
    a.clr('w', CNT)
    a.label('chk_ok')
    a.cmpi('w', HK_N, CNT)                 # never trust a count past the list
    a.br('bls', 'chk_ret')
    a.clr('w', CNT)
    a.label('chk_ret')
    a.rts()

    # ---- cells(a2 = entry, src mode): queue every masked cell of the entry whose row is on the live window.
    # mode 'own' = the entry's own words, 'top' = what should show there now (newest shown splat, else the ice).
    # Saves every register it uses (the game's DMA queue call $14806 changes d0-d3/a0/a1).
    def cells(lbl, mode):
        a.label(lbl)
        a.movem_push(0xFF, 0x1F)
        a.tst('w', HK_ALTVIEW)
        a.br('bne', lbl + '_out')
        a.cmpi('l', HK_MAP, HK_PB + 0xC)
        a.br('bne', lbl + '_out')
        for k in range(4):
            sk = '%s_s%d' % (lbl, k)
            a.btst(k, '$3(a2)')
            a.br('beq', sk)
            a.move('w', '(a2)', 'd0')
            a.andi('w', 0x1FFF, 'd0')
            off = (k & 1) + (k >> 1) * 64
            if off: a.addi('w', off, 'd0')
            a.move('w', 'd0', 'd4')            # cell index
            a.move('w', 'd0', 'd1')
            a.andi('w', 63, 'd0')              # cx
            a.lsr_w(6, 'd1')                   # cy
            a.move('w', 'd1', 'd2')
            a.sub('w', HK_PB + 0x12, 'd2')     # live window? (cy - pos.y) unsigned < 32
            a.cmpi('w', 32, 'd2')
            a.br('bcc', sk)
            a.andi('w', 31, 'd1')
            a.lsl_w(6, 'd1')
            a.add('w', 'd0', 'd1')
            a.add('w', 'd1', 'd1')
            a.add('w', HK_PB, 'd1')            # + plane VRAM base
            if mode == 'own':
                a.moveq(0, 'd0')
                a.move('b', '$2(a2)', 'd0')
                a.lsl_w(3, 'd0')
                a.lea(WT + 2 * k, 'a0')
                a.raw(W(0xD0C0))               # adda.w d0,a0
            else:
                a.move('w', 'd4', 'd0')
                a.br('bsr', 'topsrc')          # a0 = source word for cell d0
            a.moveq(2, 'd0')
            a.jsr(HK_DMA)
            a.label(sk)
        a.label(lbl + '_out')
        a.movem_pop(0xFF, 0x1F)
        a.rts()
    cells('qown', 'own')
    cells('qtop', 'top')

    # ---- topsrc: d0 = cell index -> a0 = word that should show there: the newest shown splat covering it, else the
    # ROM rink map word (plain ice). Keeps every other register.
    a.label('topsrc')
    a.movem_push(0x0E, 0x02)               # d1-d3/a1
    a.move('w', CNT, 'd1')
    a.subq('w', 1, 'd1')
    a.br('bmi', 'ts_none')
    a.move('w', 'd1', 'd2')
    a.mulu('#%d' % ES, 'd2')
    a.lea(ENT, 'a1')
    a.raw(W(0xD3C2))                       # adda.l d2,a1 (newest entry)
    a.label('ts_lp')
    a.move('w', '(a1)', 'd2')
    a.br('bmi', 'ts_nx')                   # hidden
    a.move('w', 'd0', 'd3')
    a.sub('w', 'd2', 'd3')                 # cell - top-left: 0/1 = top row, 64/65 = bottom row
    a.cmpi('w', 1, 'd3')
    a.br('bls', 'ts_k')
    a.subi('w', 64, 'd3')
    a.cmpi('w', 1, 'd3')
    a.br('bhi', 'ts_nx')
    a.addq('w', 2, 'd3')
    a.label('ts_k')
    a.raw(_btst_dyn('d3', 3, 'a1'))        # btst d3,3(a1): is that cell part of the splat?
    a.br('beq', 'ts_nx')
    a.moveq(0, 'd2')
    a.move('b', '$2(a1)', 'd2')
    a.lsl_w(3, 'd2')
    a.add('w', 'd3', 'd3')
    a.add('w', 'd3', 'd2')
    a.lea(WT, 'a0')
    a.raw(W(0xD0C2))                       # adda.w d2,a0
    a.br('bra', 'ts_out')
    a.label('ts_nx')
    a.raw(W(0x5D89))                       # subq.l #6,a1
    a.dbra('d1', 'ts_lp')
    a.label('ts_none')
    a.lea(HK_MAP, 'a0')
    a.move('w', 'd0', 'd2')
    a.add('w', 'd2', 'd2')
    a.raw(W(0xD0C2))                       # adda.w d2,a0
    a.label('ts_out')
    a.movem_pop(0x0E, 0x02)
    a.rts()

    # ---- death hook (jmp from $8AC4; a5 = player)
    # ---- land: lay the stains of player a5 (called by tick). The two nops stand where the death hook's addq was, so
    # 'wrap' below keeps its address: the game stores that pointer in RAM, and save states of build 466DC65E hold it
    a.label('land')
    a.nop(); a.nop()
    a.movem_push(0xFF, 0x1F)
    a.br('bsr', 'chkper')
    a.tst('w', HK_ALTVIEW)
    a.br('bne', 'd_out')
    a.cmpi('l', HK_MAP, HK_PB + 0xC)
    a.br('bne', 'd_out')
    a.addq('b', 1, NDEATH)
    a.raw(W(0x206D) + W(0x36))            # movea.l $36(a5),a0
    a.moveq(0, 'd0')
    a.move('b', '$7(a0)', 'd0')
    a.andi('w', 15, 'd0')
    a.br('bsr', 'pick')                    # a2 = splat list for this body
    a.move('l', '(a5)', 'd0')
    a.asr_l(8, 'd0')
    a.addi('w', 0x100, 'd0')
    a.movea_w('d0', 'a3')                  # map pixel x of the feet
    a.move('l', '$8(a5)', 'd0')
    a.asr_l(8, 'd0')
    a.addi('w', 0x1CD, 'd0')
    a.movea_w('d0', 'a4')                  # map pixel y
    a.label('d_sp')
    a.move('w', '(a2)+', 'd4')             # dx (end = $7FFF)
    a.cmpi('w', 0x7FFF, 'd4')
    a.br('beq', 'd_out')
    a.move('w', '(a2)+', 'd5')             # dy
    a.move('w', '(a2)+', 'd3')             # style
    a.raw(W(0xD84B))                       # add.w a3,d4
    a.raw(W(0xDA4C))                       # add.w a4,d5
    a.asr_w(3, 'd4')                       # cx of the top-left cell
    a.asr_w(3, 'd5')                       # cy
    a.tst('w', 'd4')
    a.br('bmi', 'd_sp')
    a.tst('w', 'd5')
    a.br('bmi', 'd_sp')
    a.moveq(0, 'd6')                       # cell mask: inside the map and plain ice
    a.lea(HK_MAP, 'a0')
    for k in range(4):
        sk = 'd_m%d' % k
        a.move('w', 'd4', 'd0')
        if k & 1: a.addq('w', 1, 'd0')
        a.cmpi('w', 64, 'd0')
        a.br('bcc', sk)
        a.move('w', 'd5', 'd1')
        if k >> 1: a.addq('w', 1, 'd1')
        a.cmpi('w', 113, 'd1')
        a.br('bcc', sk)
        a.lsl_w(6, 'd1')
        a.add('w', 'd0', 'd1')
        a.add('w', 'd1', 'd1')
        a.cmpi('w', HK_ICE, '0(a0,d1.w)')
        a.br('bne', sk)
        a.bset(k, 'd6')
        a.label(sk)
    a.tst('b', 'd6')
    a.br('beq', 'd_sp')
    a.move('w', CNT, 'd0')                 # append (the list stops growing when full)
    a.cmpi('w', HK_N, 'd0')
    a.br('bcc', 'd_out')
    a.addq('w', 1, CNT)
    a.mulu('#%d' % ES, 'd0')
    a.movea_w('d0', 'a1')                  # (offset < 32 KiB)
    a.raw(W(0xD3FC) + L(ENT))              # adda.l #ENT,a1
    a.move('w', 'd5', 'd0')
    a.lsl_w(6, 'd0')
    a.add('w', 'd4', 'd0')
    a.move('w', 'd0', '(a1)')
    a.move('b', 'd3', '$2(a1)')
    a.move('b', 'd6', '$3(a1)')
    a.move('w', BASE, 'd0')                # death frame = BASE + frames held + 1 (the one being recorded)
    a.add('w', HK_FRAMES, 'd0')
    a.addq('w', 1, 'd0')
    a.move('w', 'd0', '$4(a1)')
    a.move('l', 'a2', '-(a7)')
    a.raw(W(0x2449))                       # movea.l a1,a2
    a.br('bsr', 'qown')
    a.raw(W(0x245F))                       # movea.l (a7)+,a2
    a.br('bra', 'd_sp')
    a.label('d_out')
    a.movem_pop(0xFF, 0x1F)
    a.rts()

    # ---- draw callback wrapper: original draw first, then the stain cells inside the drawn rectangle
    a.label('wrap')
    a.movem_push(0xFF, 0x7F)
    a.jsr(HK_DRAW)
    a.movem_load(0xFF, 0x7F, 'a7')
    a.tst('b', HK_SKIPF)                   # auto replay skipping ahead (display off): no stain cells now, one pass
    a.br('beq', 'w_go')                    # when it ends (rf below); their DMA entries cost ~2 frames per splat there
    a.move('b', '#1', DIRTY)
    a.br('bra', 'w_out')
    a.label('w_go')
    a.cmpa('l', '#%d' % HK_MAP, 'a1')
    a.br('bne', 'w_out')
    a.cmpi('l', 0x00400020, 'd0')          # plane B is 64x32
    a.br('bne', 'w_out')
    a.tst('w', HK_ALTVIEW)
    a.br('bne', 'w_out')
    a.br('bsr', 'chkper')
    a.move('w', CNT, 'd7')
    a.br('beq', 'w_out')
    a.subq('w', 1, 'd7')
    a.lea(ENT, 'a2')
    a.movea_w('d3', 'a3')                  # y0
    a.move('l', 'd3', 'd5')
    a.swap('d5')                           # x0
    a.move('l', 'd4', 'd6')
    a.swap('d6')                           # w ; d4.w = h
    a.move('w', 'd3', 'd0')                # a4 = (y0 - 1) * 64, a6 = (h + 1) * 64: an entry whose rows cy, cy+1
    a.subq('w', 1, 'd0')                   # miss the rectangle fails one unsigned compare (hidden ones too)
    a.lsl_w(6, 'd0')
    a.movea_w('d0', 'a4')
    a.move('w', 'd4', 'd0')
    a.addq('w', 1, 'd0')
    a.lsl_w(6, 'd0')
    a.movea_w('d0', 'a6')
    a.label('w_lp')
    a.move('w', '(a2)', 'd0')
    a.raw(W(0x904C))                       # sub.w a4,d0
    a.raw(W(0xB04E))                       # cmp.w a6,d0
    a.br('bcc', 'w_nx')
    for k in range(4):
        sk = 'w_s%d' % k
        a.btst(k, '$3(a2)')
        a.br('beq', sk)
        a.move('w', '(a2)', 'd0')
        off = (k & 1) + (k >> 1) * 64
        if off: a.addi('w', off, 'd0')
        a.move('w', 'd0', 'd1')
        a.andi('w', 63, 'd0')              # cx
        a.lsr_w(6, 'd1')                   # cy
        a.move('w', 'd0', 'd2')
        a.sub('w', 'd5', 'd2')
        a.cmp('w', 'd6', 'd2')
        a.br('bcc', sk)
        a.move('w', 'd1', 'd2')
        a.raw(W(0x944B))                   # sub.w a3,d2
        a.cmp('w', 'd4', 'd2')
        a.br('bcc', sk)
        a.andi('w', 31, 'd1')
        a.lsl_w(6, 'd1')
        a.add('w', 'd0', 'd1')
        a.add('w', 'd1', 'd1')
        a.add('w', '(a5)', 'd1')
        a.moveq(0, 'd0')
        a.move('b', '$2(a2)', 'd0')
        a.lsl_w(3, 'd0')
        a.lea(WT + 2 * k, 'a0')
        a.raw(W(0xD0C0))                   # adda.w d0,a0
        a.moveq(2, 'd0')
        a.jsr(HK_DMA)
        a.label(sk)
    a.label('w_nx')
    a.addq('l', ES, 'a2')
    a.dbra('d7', 'w_lp')
    a.label('w_out')
    a.movem_pop(0xFF, 0x7F)
    a.rts()

    # ---- replay frame hook (jsr from $9F86 in $9F82, a5 = $C2BE, a6 = replay frame):
    # splats from deaths later than the replayed frame are hidden, the rest shown; then the original read
    a.label('rf')
    a.movem_push(0xFF, 0x7F)
    a.cmpi('w', 7, HK_STATE)
    a.br('bne', 'rf_out')
    a.br('bsr', 'chkper')
    a.move('w', CNT, 'd7')
    a.br('beq', 'rf_out')
    a.move('l', '$40(a7)', 'd1')           # who called $9F82
    a.move('w', '-$a(a6)', 'd5')
    a.cmpi('l', 0x9ED0, 'd1')              # play / step forward: draws frame index+1
    a.br('beq', 'rf_fw')
    a.cmpi('l', 0x9F42, 'd1')
    a.br('beq', 'rf_fw')
    a.cmpi('l', 0x9F0A, 'd1')              # rewind: frame index
    a.br('beq', 'rf_have')
    # any other caller (first picture $9E32, auto replay skip-ahead): count frames from the oldest
    a.lea(0xFFFF0000, 'a0')
    a.move('w', '-$6(a6)', 'd1')           # read cursor saved at replay start = oldest frame
    a.move('w', HK_CUR, 'd2')
    a.moveq(1, 'd5')
    a.label('rf_wl')
    a.cmp('w', 'd2', 'd1')
    a.br('beq', 'rf_have')
    a.move('w', '0(a0,d1.w)', 'd0')
    a.andi('w', 0xFFF0, 'd0')
    a.lsr_w(3, 'd0')
    a.add('w', 'd0', 'd1')
    a.addq('w', 2, 'd1')
    a.andi('w', 0x7FFF, 'd1')
    a.addq('w', 1, 'd5')
    a.cmp('w', HK_FRAMES, 'd5')
    a.br('bls', 'rf_wl')
    a.br('bra', 'rf_out')                  # lost: leave everything as it is
    a.label('rf_fw')
    a.addq('w', 1, 'd5')
    a.label('rf_have')
    a.add('w', BASE, 'd5')                 # absolute frame being drawn
    a.subq('w', 1, 'd7')
    a.lea(ENT, 'a2')
    a.label('rf_lp')
    a.move('w', '$4(a2)', 'd0')
    a.sub('w', 'd5', 'd0')                 # death frame - drawn frame
    a.br('bgt', 'rf_hide')
    a.tst('w', '(a2)')                     # due: shown already?
    a.br('bpl', 'rf_nx')
    a.andi('w', 0x1FFF, '(a2)')
    a.br('bsr', 'qown')
    a.br('bra', 'rf_nx')
    a.label('rf_hide')
    a.tst('w', '(a2)')
    a.br('bmi', 'rf_nx')
    a.raw(W(0x0052) + W(0x8000))           # ori.w #$8000,(a2)
    a.move('b', '#1', ANYHID)
    a.br('bsr', 'qtop')                    # what was under it (an older splat or the ice)
    a.label('rf_nx')
    a.addq('l', ES, 'a2')
    a.dbra('d7', 'rf_lp')
    a.tst('b', DIRTY)                      # first replay frame drawn after the skip-ahead: every shown splat once
    a.br('beq', 'rf_out')                  # (oldest first, so newer ones end on top)
    a.tst('b', HK_SKIPF)
    a.br('bne', 'rf_out')
    a.clr('b', DIRTY)
    a.move('w', CNT, 'd7')
    a.subq('w', 1, 'd7')
    a.lea(ENT, 'a2')
    a.label('rf_dl')
    a.tst('w', '(a2)')
    a.br('bmi', 'rf_dn')
    a.br('bsr', 'qown')
    a.label('rf_dn')
    a.addq('l', ES, 'a2')
    a.dbra('d7', 'rf_dl')
    a.label('rf_out')
    a.movem_pop(0xFF, 0x7F)
    a.jmp(0x14548)

    # ---- replay exit (jsr from $9F5E): replaced code, then show every hidden splat again (oldest first)
    # ---- new game ($B2C4: jsr $24F8 in the game init's clock set-up): forget the period key, so the first chkper
    # of this game (the rink draw) empties the list; a demo or the last game played in the same period number would
    # otherwise carry its splats in (qa/pol_stains3)
    a.label('ngame')
    a.clr('w', PER)
    a.raw(W(0x4EF9) + L(0x24F8))           # jmp $24F8 (the replaced call; returns to $B2CA)
    a.label('rx')
    a.lea(0xFFFFC2BE, 'a5')
    a.move('w', '-$6(a6)', '$c(a5)')
    a.tst('b', ANYHID)
    a.br('beq', 'rx_ret')
    a.clr('b', ANYHID)
    a.movem_push(0xFF, 0x7F)
    a.br('bsr', 'chkper')
    a.move('w', CNT, 'd7')
    a.br('beq', 'rx_out')
    a.subq('w', 1, 'd7')
    a.lea(ENT, 'a2')
    a.label('rx_lp')
    a.tst('w', '(a2)')
    a.br('bpl', 'rx_nx')
    a.andi('w', 0x1FFF, '(a2)')
    a.br('bsr', 'qown')
    a.label('rx_nx')
    a.addq('l', ES, 'a2')
    a.dbra('d7', 'rx_lp')
    a.label('rx_out')
    a.movem_pop(0xFF, 0x7F)
    a.label('rx_ret')
    a.rts()

    # ---- ring dropped its oldest frame (jmp from $9D2C): frame numbers stay absolute
    a.label('drop')
    a.subq('w', 1, HK_FRAMES)
    a.addq('w', 1, BASE)
    a.raw(W(0x2A5F))                       # movea.l (a7)+,a5
    a.rts()
    # ---- stream reset (jsr from $9D04)
    a.label('rst')
    a.move('w', 'd0', '-(a7)')
    a.move('w', HK_FRAMES, 'd0')
    a.raw(W(0xD179) + L(BASE))             # add.w d0,BASE
    a.move('w', '(a7)+', 'd0')
    a.clr('w', HK_FRAMES)
    a.clr('w', 0xFFFFC2D2)
    a.rts()

    # ---- death hook (jmp from $8AC4; a5 = player): remember that his stains are still to come
    a.label('death')
    a.addq('b', 1, '$71(a5)')
    a.movem_push(0xFF, 0x1F)
    a.br('bsr', 'pidx')
    a.move('w', PEND, 'd1')
    a.raw(W(0x01C1))                       # bset d0,d1
    a.move('w', 'd1', PEND)
    a.movem_pop(0xFF, 0x1F)
    a.rts()
    # pidx: a5 = player record -> d0 = 0-11 (6 x $76 bytes from $FFB46E, 6 from $FFB918)
    a.label('pidx')
    a.move('l', 'a5', 'd0')
    a.subi('w', 0xB46E, 'd0')
    a.cmpi('w', 0x4AA, 'd0')
    a.br('bcs', 'px_1')
    a.subi('w', 0x4AA - 6 * 0x76, 'd0')
    a.label('px_1')
    a.raw(W(0x0280) + L(0xFFFF))           # andi.l #$FFFF,d0
    a.raw(W(0x80FC) + W(0x76))             # divu.w #$76,d0
    a.rts()
    # ---- tick (jsr from $8ACA, a5 = dead player, every update of his death animation)
    a.label('tick')
    a.movem_push(0xFF, 0x1F)
    a.br('bsr', 'pidx')
    a.move('w', PEND, 'd1')
    a.raw(W(0x0101))                       # btst d0,d1
    a.br('beq', 'tk_out')
    a.btst(7, '$1e(a5)')                   # animation over: land now whatever the frame
    a.br('beq', 'tk_go')
    a.raw(W(0x206D) + W(0x36))             # movea.l $36(a5),a0
    a.move('b', '$7(a0)', 'd2')
    a.andi('w', 15, 'd2')
    a.move('b', '$22(a5)', 'd3')
    for sp_, k_ in sorted(HK_LAND.items()):
        a.cmpi('w', sp_, 'd2')
        a.br('bne', 'tk_n%d' % sp_)
        a.cmpi('b', k_, 'd3')
        a.br('bcs', 'tk_out')
        a.label('tk_n%d' % sp_)
    a.label('tk_go')
    a.raw(W(0x0181))                       # bclr d0,d1
    a.move('w', 'd1', PEND)
    a.br('bsr', 'land')
    a.label('tk_out')
    a.movem_pop(0xFF, 0x1F)
    a.raw(bytes.fromhex('4bed0018082d00070006'))   # the replaced code; its Z flag is the result
    a.rts()
    # ---- pick: d0 = species -> a2 = splat list (each kind alternates two layouts by the death count)
    a.label('pick')
    for sp, la, lb in ((2, 'robo', 'robb'), (1, 'skla', 'sklb'), (None, 'flsa', 'flsb')):
        nx = 'pk_%s' % la
        if sp is not None:
            a.cmpi('w', sp, 'd0')
            a.br('bne', nx)
        a.lea(T.get('t_' + la, 0), 'a2')
        a.btst(0, NDEATH)
        a.br('beq', nx + '_r')
        a.lea(T.get('t_' + lb, 0), 'a2')
        a.label(nx + '_r')
        a.rts()
        if sp is not None:
            a.label(nx)
    for name, rows in SPLATS.items():
        a.label('t_' + name)
        for dx, dy, st in rows:
            a.raw(W(dx) + W(dy) + W(st))
        a.raw(W(0x7FFF))
    a.label('words')
    a.raw(hk_words(t0))
    return a


def apply_hockey(orig, b, base=0x320000, ram=0xFFFFF400):
    """Patch b (4 MiB XMLH build) in place. Returns (end, report)."""
    assert len(b) == 0x400000
    end_lim = 0x340000
    assert b[base:end_lim] == b'\xff' * (end_lim - base), 'stains ROM area not free'
    # original bytes at every site
    assert orig[HK_HDR:HK_HDR + 12] == bytes.fromhex('00028588000103de00400071')
    assert b[HK_HDR:HK_HDR + 12] == orig[HK_HDR:HK_HDR + 12]
    assert b[HK_DEATH_SITE:HK_DEATH_SITE + 6] == bytes.fromhex('522d00714e75') == orig[HK_DEATH_SITE:HK_DEATH_SITE + 6]
    assert b[HK_CB_SITE - 2:HK_CB_SITE + 6] == bytes.fromhex('2b7c00014e6a0014') == orig[HK_CB_SITE - 2:HK_CB_SITE + 6]
    for at, hx in ((HK_RF_SITE, '4eb900014548'), (HK_DROP_SITE, '5378c2ce2a5f'), (HK_RST_SITE, '4278c2ce4278c2d2'),
                   (HK_EXIT_SITE, '4bf8c2be3b6efffa000c'), (HK_NEWGAME_SITE, '4eb9000024f8')):
        assert b[at:at + len(hx) // 2].hex() == hx == orig[at:at + len(hx) // 2].hex(), hex(at)
    n_rink = U16(orig, HK_HDR + 6); assert n_rink == 0x3DE
    t0 = 1 + n_rink                                     # first stain tile ($3DF)
    pats = bytes(orig[0x28588:0x28588 + 32 * n_rink])
    art = b''.join(tiles16(ART[s], HK_PAL3 if i in HK_LINE3 else HK_PAL) for i, s in enumerate(HK_SETS))
    assert len(art) == 16 * 32
    pat_at = base
    b[pat_at:pat_at + len(pats) + len(art)] = pats + art
    # v1.0 had its plane B draw callback ('wrap') at $327F3A and the game keeps that pointer in RAM ($FFB0AE/$FFB0C6):
    # a save state made on v1.0 (all the qa/states Hockey states) would jump into the middle of the new code. Keep a
    # JMP to the new wrap at that exact address and start the code after it.
    assert pat_at + len(pats) + len(art) <= HK_V10_WRAP
    code_at = HK_V10_WRAP + 6
    a = hk_code(code_at, ram, t0)
    a.bytes()
    a = hk_code(code_at, ram, t0, a.labels)    # second pass: splat table addresses known
    code = a.bytes()
    b[code_at:code_at + len(code)] = code
    b[HK_V10_WRAP:HK_V10_WRAP + 6] = W(0x4EF9) + L(a.labels['wrap'])
    end = code_at + len(code)
    assert end <= end_lim
    lst = listing(code[:a.labels['t_flsa'] - code_at], code_at)
    # hook sites
    struct.pack_into('>IH', b, HK_HDR, pat_at, 1)
    struct.pack_into('>H', b, HK_HDR + 6, n_rink + 16)
    b[HK_DEATH_SITE:HK_DEATH_SITE + 6] = W(0x4EF9) + L(a.labels['death'])
    assert b[HK_TICK_SITE:HK_TICK_SITE + 10].hex() == '4bed0018082d00070006' == orig[HK_TICK_SITE:HK_TICK_SITE + 10].hex()
    b[HK_TICK_SITE:HK_TICK_SITE + 10] = W(0x4EB9) + L(a.labels['tick']) + W(0x4E71) * 2
    struct.pack_into('>I', b, HK_CB_SITE, a.labels['wrap'])
    b[HK_RF_SITE:HK_RF_SITE + 6] = W(0x4EB9) + L(a.labels['rf'])
    b[HK_DROP_SITE:HK_DROP_SITE + 6] = W(0x4EF9) + L(a.labels['drop'])
    b[HK_RST_SITE:HK_RST_SITE + 8] = W(0x4EB9) + L(a.labels['rst']) + W(0x4E71)
    b[HK_EXIT_SITE:HK_EXIT_SITE + 10] = W(0x4EB9) + L(a.labels['rx']) + W(0x4E71) * 2
    b[HK_NEWGAME_SITE:HK_NEWGAME_SITE + 6] = W(0x4EB9) + L(a.labels['ngame'])
    return end, {'rom': [hex(base), hex(end)], 'ram': [hex(ram & 0xFFFFFF), hex((ram + 16 + ES * HK_N - 1) & 0xFFFFFF)],
                 'tiles': [hex(t0), hex(t0 + 15)], 'cells_max': HK_N,
                 'entry': {k: hex(v) for k, v in a.labels.items() if k in ('death', 'wrap', 'chkper', 'addcell')},
                 'sites': [hex(x) for x in (HK_HDR, HK_DEATH_SITE, HK_TICK_SITE, HK_CB_SITE, HK_RF_SITE, HK_DROP_SITE, HK_RST_SITE, HK_EXIT_SITE, HK_NEWGAME_SITE)], 'listing_lines': len(lst)}


# ------------------------------------------------------------------ football
# Field = plane B ($C000, from the byte map at ($E694), 110 x 192 cells, world px >> 3). Stains go on plane A
# ($E000, 64x32, RAM copy $FF7EF8), whose cells over the field are blank tile $780 except the hazard shapes of
# list ($E68C); the plane is high priority over the field, its transparent pixels show the ground through.
# Buffer slot of world cell (X, Y): row ((FD30>>3) + Y - (FD06>>3)) & 31, col ((-FD2C>>3) + X - (FD04>>3)) & 63
# (from the row/column builders $C590C/$C5CE8 called by the scroll update $C5574 with these arguments).
FB_PAL = {'.': 0, 'o': 15, 'r': 10, 'd': 9, 'k': 15, 'g': 14, 's': 13, 'w': 12}   # CRAM line 2 (same in every match seen)
FB_T0 = 0x7D4                # VRAM tiles $7D4-$7DB ($FA80-$FB7F, just past the sprite table $F800-$FA7F). Measured never
                             # non-zero and never referenced by plane A/B/window/sprites (qa/stains/fb_vramfree.py, power-on
                             # menus + 4 fields x 12000 frames). The first choice $688 (window nametable $D000) is NOT free:
                             # the game opens a top window (reg $12 = 9 or 17 rows) in some camera modes.
FB_NT = 8                    # 2 tiles per blood/oil kind (top half of the 16x16 art; the bottom row is the top row turned
                             # 180 degrees) + the bone top half
FB_T1 = 0x7E0                # VRAM tiles $7E0-$7E1 ($FC00-$FC3F): the bone bottom half (skull). Same measurement as $7D4
FB_NT1 = 2                   # (qa/stains/vfree2.log: free run $7E0 x 6, never non-zero, never referenced); not the
                             # hscroll table (reg 13 = 0 -> $0000) nor the sprite table (reg 5 $7C -> $F800-$FA7F)


def fb_art():
    """block 0 (8 tiles at FB_T0): blood_a, blood_b, oil top halves, bone TL/TR; block 1 (FB_T1): bone BL/BR"""
    a0 = b''.join(tiles16(ART[s], FB_PAL3 if s == 'guts' else FB_PAL)[:64] for s in FB_SETS)
    a1 = tiles16(ART['bone'], FB_PAL)[64:128]
    return a0, a1


def fb_tile(s, q):
    if s < 3: return FB_T0 + 2 * s + q
    return (FB_T0 + 6 + q) if q < 2 else (FB_T1 + q - 2)


def fb_styles():
    """per kind: 4 x (set, quadrant, flip). 0-2 blood_a/blood_b/oil (bottom row = top row turned 180 degrees, as in
    v1.0), 3-6 bone styles"""
    out = [[(s, 0, 0), (s, 1, 0), (s, 1, 3), (s, 0, 3)] for s in range(3)]
    for st in BONE_STYLES:
        out.append([(3, q, f) for q, f in st])
    return out


def fb_word(kind, k):
    """plane-A word of cell k (0 TL, 1 TR, 2 BL, 3 BR) of a splat of this kind (high priority, palette line 2)"""
    s, q, f = fb_styles()[kind][k]
    return (0xE000 if kind in FB_LINE3 else 0xC000) | (f << 11) | fb_tile(s, q)


FB_NKIND = 7
FB_BUF, FB_BLANK = 0xFFFF7EF8, 0x780
FB_DEATH_SITE = 0xC95D8      # clr.w d3; move.b $37(a2),d3 (right after the kill routine sets state 17, a2 = actor)
FB_PASS_SITE = 0xC5062       # moveq #1,d0; move.b d0,$E6BC.w (full redraw $C4F88, after rows/columns are built)
FB_OVL_SITE = 0xDBF34        # jsr $C4F88 at the start of $DBF26, which draws the in-field speech screen (coach, referee, player
                             # intro: bubble $DBDC4, portrait, sprite caption) right after this field redraw; the text takes
                             # several frames, so the stains go off here, before the bubble is drawn
FB_FOLLOW_SITE = 0xC6F94     # addq.l #8,a7; movem.l (a7)+,d3-d4/a2-a4 (end of the per-frame camera follow $C6EBE)
FB_PSTART_SITE = 0x1248      # move.l #$FFFF1504,$E6BE (replay recorder start = every play)
FB_STEP_SITE = 0x138C        # addq.b #1,$E6C2 (one replay step recorded)
FB_RSTEP_SITE = 0x13BA       # move.b 81(a7),d3; move.w 82(a7),d7 (replay applies step d3)
FB_REXIT_SITE = 0x1A52       # lea $128(a7),a7; movem.l (a7)+,d3-d7/a2-a5 (the replay's only exit)
FB_N = 128                   # splats kept per half (6 bytes: x cell, y cell, kind, play number, step number); 128 divides
                             # the byte write index, so a full list overwrites exactly the oldest
FB_RAM = 0xFFFF0000          # header 12 bytes + 128 x 6 + pass signature 21 bytes + force byte = $FF0000-$FF0321, inside $FF0000-$FF0A79
FB_MAGIC = 0xB0E5
FB_OVL_ROWS = (6, 7)         # overlay test (pcore): screen rows / columns of the coach bubble, tools/pol2_ovltest.py
FB_OVL_COLS = tuple(range(6, 31, 4))
FB_OVL_NEED = 4
FB_PASSES = 2                # passes run after any change of what the pass depends on (then skipped until the next change)
FB_QUARTER = 0xFFFFE30C
FB_NEWGAME_SITES = (0xC0016, 0xD7DAA, 0xDAE1E)   # the game's three `jsr $DFC2C` (memset) calls that zero the game block
                             # $FFE30C-$FFE3AD (quarter at +0): $C0016 = attract demo set-up $BFFD4 (it then sets quarter 3),
                             # $D7DAA = setup screen entry (boot and after every game), $DAE1E = end of a demo / of a game on
                             # the way back to setup (QA diag ROM tools/pol4_fb_diag.py, qa/pol_stains4/diag_*). No field is
                             # on screen at any of them.


# ---- kickable bones and skulls (user 2026-12-13: "bodyparts on field ... players run through them and they get pushed")
# Grid kicks: every update (the pass, $C6F94 / $C5062), a player or ref (actor slots 0-14) that moved 2-24 px and whose feet
# ($2/$6 = world x/y) are inside a bone splat's 16x16 box knocks it FB_KICK cells the way he runs; the old cells are blanked
# (only where they still hold the splat's own words) and the pass runs again, which draws it at the new cell. Blood and oil
# pools (kinds 0-2) stay. No kicks in a replay or while a speech screen / score panel is up.
# Fresh-part sprites: the FB_NANIM most recent kicks fly as one 16x16 sprite each for FB_ANIM_T updates (hop arc, flips
# as it tumbles) while the splat is hidden (kind bit 7), then land as plane art. The sprite is added at the sprite-list
# flush (fb_sprord.HOOK) into the gore side buffer with the gore bit, so it draws behind bodies and yields to them.
# Sprite art: the bone 16x16 in sprite tile order at VRAM tiles $7E2-$7E5 (inside the free run $7E0 x 6, same measurement
# as FB_T1). RAM $FF0A20-$FF0A73 (inside $FF0000-$FF0A79): previous actor positions 15 x 4, then 2 flight slots x 12.
FB_KICK = 2
FB_NACT = 15
FB_NANIM = 2
FB_ANIM_T = 8
FB_ARC = (0, 4, 7, 8, 8, 7, 4, 1)
FB_FLIPS = (0x0000, 0x0800, 0x1800, 0x1000)
FB_TS = 0x7E2
FB_PREV, FB_ANIM = 0xFFFF0A20, 0xFFFF0A5C
FB_LIVE = 0xFFFF0A74      # 2 = the field pass ran this update with the field shown (no replay, no speech panel); the
                          # flight sprites draw only while it lasts (they count down only in the pass, so without it a part
                          # in flight when the screen changed would hang on the next screen); cleared on every game wipe
FB_DOWN = {2, 3, 4, 5, 15, 17, 18, 24}     # lying / falling / dead: no kicks
SP_DEFCNT, SP_DEF = 0xFFFF0501, 0xFFFF0502  # fb_sprord side buffer (count, entries)


def fb_sprite_art():
    t = tiles16(ART['bone'], FB_PAL)
    return t[0:32] + t[64:96] + t[32:64] + t[96:128]     # TL, BL, TR, BR (sprite column order)


def fb_code(org, ram, art_at, tbl=None, prof=None):
    CNT, KEY, PLAY, INRP, ABS, CUR, WR, MAG, ENT = ram, ram + 2, ram + 4, ram + 5, ram + 6, ram + 8, ram + 9, ram + 10, ram + 12
    SIG = ENT + 6 * FB_N                   # last pass inputs: X0 Y0 col row step CNT WR PLAY INRP OVL (10 words), then countdown
    CDN = SIG + 20
    FORCE = CDN + 1                        # set by the speech-screen hook: next pass treats the overlay as up
    T = tbl or {}
    WT = T.get('words', 0)
    a = A(org)

    # ---- fkey: empty the list when the half or the field changes (or the header is not ours: power-on RAM)
    a.label('fkey')
    a.moveq(0, 'd0')
    a.move('b', FB_QUARTER, 'd0')
    a.lsr_w(1, 'd0')
    a.add('w', 0xFFFFE696, 'd0')           # low word of the field map pointer
    a.addq('w', 1, 'd0')
    a.cmpi('w', FB_MAGIC, MAG)
    a.br('bne', 'fk_new')
    a.cmpi('w', FB_N, CNT)
    a.br('bhi', 'fk_new')
    a.cmp('w', KEY, 'd0')
    a.br('beq', 'fk_ok')
    a.label('fk_new')
    for j in range(FB_NANIM):
        a.clr('b', FB_ANIM + 12 * j)       # no part in flight on a new list
    a.move('w', 'd0', KEY)
    a.move('w', '#%d' % FB_MAGIC, MAG)
    a.clr('w', CNT)
    a.clr('b', WR)
    a.label('fk_ok')
    a.rts()

    # ---- death (jsr from $C95D8; a2 = actor): replaced code, then one splat
    a.label('death')
    a.clr('w', 'd3')
    a.move('b', '$37(a2)', 'd3')
    a.movem_push(0xFF, 0x7F)
    a.br('bsr', 'fkey')
    a.moveq(0, 'd1')                       # kind: group 1 skeleton -> bone (4 styles), 3 robot -> oil, else blood a/b
    a.move('b', '$37(a2)', 'd1')
    a.moveq(0, 'd2')
    a.add('b', WR, 'd2')
    a.andi('w', 3, 'd2')
    a.addq('w', 3, 'd2')                   # 3 + (write index & 3)
    a.cmpi('b', 1, 'd1')
    a.br('beq', 'de_k')
    a.moveq(2, 'd2')
    a.cmpi('b', 3, 'd1')
    a.br('beq', 'de_k')
    a.moveq(0, 'd2')
    a.btst(0, WR)                          # flesh: alternate the two blood layouts
    a.br('beq', 'de_k')
    a.moveq(1, 'd2')
    a.label('de_k')
    a.move('w', '$2(a2)', 'd0')            # x
    a.move('w', '$6(a2)', 'd1')            # y
    a.subq('w', 8, 'd0')
    a.subi('w', 12, 'd1')
    a.cmpi('w', 2, 'd2')                   # oil sits a little lower
    a.br('bne', 'de_xy')
    a.addq('w', 2, 'd1')
    a.label('de_xy')
    a.asr_w(3, 'd0')
    a.asr_w(3, 'd1')
    a.cmpi('w', 109, 'd0')                 # 2x2 cells inside the 110 x 192 field
    a.br('bcc', 'de_out')
    a.cmpi('w', 191, 'd1')
    a.br('bcc', 'de_out')
    a.moveq(0, 'd3')                       # slot: append, or overwrite the oldest when full
    a.move('w', CNT, 'd3')
    a.cmpi('w', FB_N, 'd3')
    a.br('bcs', 'de_new')
    a.moveq(0, 'd3')
    a.move('b', WR, 'd3')
    a.label('de_wr')
    a.cmpi('w', FB_N, 'd3')
    a.br('bcs', 'de_have')
    a.subi('w', FB_N, 'd3')
    a.br('bra', 'de_wr')
    a.label('de_new')
    a.addq('w', 1, CNT)
    a.label('de_have')
    a.addq('b', 1, WR)
    a.mulu('#%d' % 6, 'd3')
    a.lea(ENT, 'a0')
    a.raw(W(0xD1C3))                       # adda.l d3,a0
    a.move('b', 'd0', '(a0)')
    a.move('b', 'd1', '$1(a0)')
    a.move('b', 'd2', '$2(a0)')
    a.move('b', PLAY, '$3(a0)')
    a.move('w', ABS, '$4(a0)')
    a.label('de_out')
    a.movem_pop(0xFF, 0x7F)
    a.rts()

    # ---- vwrite: d1 = byte offset in plane A, d0 = cell word (interrupts held off around the two port writes)
    a.label('vwrite')
    a.move('l', 'd1', '-(a7)')
    a.raw(W(0x40E7))                       # move sr,-(a7)
    a.raw(W(0x007C) + W(0x0700))           # ori #$0700,sr
    a.andi('l', 0xFFF, 'd1')
    a.addi('w', 0x2000, 'd1')              # $E000 + offset -> command $4xxx0003
    a.swap('d1')
    a.move('w', '#3', 'd1')
    a.raw(W(0x0081) + L(0x40000000))       # ori.l #$40000000,d1
    a.move('l', 'd1', 0xC00004)
    a.move('w', 'd0', 0xC00000)
    a.raw(W(0x46DF))                       # move (a7)+,sr
    a.move('l', '(a7)+', 'd1')
    a.rts()

    # ---- fart: stain art present in VRAM? (first long of every tile of both blocks), else upload both blocks
    def vcmd(addr, write):
        return (0x40000000 if write else 0) | ((addr & 0x3FFF) << 16) | (addr >> 14)
    blocks = ((FB_T0 * 32, FB_NT, art_at), (FB_T1 * 32, FB_NT1 + 4, art_at + 32 * FB_NT))   # + 4 sprite tiles at FB_TS
    a.label('fart')
    a.raw(W(0x40E7))
    a.raw(W(0x007C) + W(0x0700))
    for i, (va, nt, src) in enumerate(blocks):
        a.lea(src, 'a0')
        a.move('l', '#%d' % vcmd(va, False), 'd1')   # VRAM read command
        a.moveq(nt - 1, 'd2')
        a.label('fa_lp%d' % i)
        a.move('l', 'd1', 0xC00004)
        a.move('l', 0xC00000, 'd0')
        a.cmp('l', '(a0)', 'd0')
        a.br('bne', 'fa_up')
        a.raw(W(0xD1FC) + L(32))           # adda.l #32,a0 (first long of every tile)
        a.addi('l', 32 << 16, 'd1')
        a.dbra('d2', 'fa_lp%d' % i)
    a.br('bra', 'fa_ret')
    a.label('fa_up')
    a.move('w', '#$8F02', 0xC00004)
    for i, (va, nt, src) in enumerate(blocks):
        a.move('l', '#%d' % vcmd(va, True), 0xC00004)
        a.lea(src, 'a0')
        a.move('w', '#%d' % (nt * 16 - 1), 'd2')
        a.label('fa_wl%d' % i)
        a.move('w', '(a0)+', 0xC00000)
        a.dbra('d2', 'fa_wl%d' % i)
    a.label('fa_ret')
    a.raw(W(0x46DF))
    a.rts()

    # ---- per-frame pass (jsr from $C5062): draw due stains into blank plane-A cells of the visible field,
    # take back stains a replay has not reached yet; then the replaced code
    a.label('pass')
    a.move('b', '#%d' % FB_PASSES, CDN)    # full redraw: always run the next passes
    a.br('bsr', 'pcore')
    a.moveq(1, 'd0')
    a.move('b', 'd0', 0xFFFFE6BC)
    a.rts()
    # ---- end of the per-frame camera follow $C6EBE (jmp from $C6F94): replaced code, pass, rts
    a.label('ovh')                         # start of the speech-screen draw $DBF26: the field redraw it calls runs the
    a.move('b', '#1', FORCE)               # pass ($C5062) with the overlay forced on, so no stain is drawn back; the
    a.raw(W(0x4EF9) + L(0xC4F88))          # pass keeps them off while the bubble is up (OVL), the game holds this screen
                                           # without the camera follow in player intros. jmp: returns to $DBF3A
    a.label('ngame')                       # game block wiped (new game / demo / back to setup): forget the list and its
    a.clr('l', CNT)
    a.clr('b', FB_LIVE)                    # and any part in flight
    for j in range(FB_NANIM):
        a.clr('b', FB_ANIM + 12 * j)                        # key (count + key words), so nothing from a game that ended in the first half
    a.raw(W(0x4EF9) + L(0xDFC2C))          # (forfeit, demo) carries in; jmp: the memset returns to the caller
    a.label('fend')
    a.addq('l', 8, 'a7')
    a.raw(W(0x4CDF) + W(0x1C18))           # movem.l (a7)+,d3-d4/a2-a4
    a.br('bsr', 'pcore')
    a.rts()
    a.label('pcore')
    a.movem_push(0xFF, 0x7F)
    if prof:                               # QA-only timing (tools/pol_fb_prof.py): V counter + vblank count at entry
        a.moveq(0, 'd0')
        a.move('b', 0xC00008, 'd0')
        a.move('w', 'd0', prof)
        a.move('w', 0xFFFFF4E6, prof + 2)
    a.br('bsr', 'fkey')
    a.move('w', CNT, 'd7')
    a.br('beq', 'p_out')
    a.br('bsr', 'fart')
    a.move('w', 0xFFFFFD04, 'd0')
    a.asr_w(3, 'd0')
    a.movea_w('d0', 'a3')                  # X0
    a.move('w', 0xFFFFFD06, 'd0')
    a.asr_w(3, 'd0')
    a.movea_w('d0', 'a4')                  # Y0
    a.move('w', 0xFFFFFD2C, 'd5')
    a.neg('w', 'd5')
    a.asr_w(3, 'd5')                       # buffer column of X0
    a.move('w', 0xFFFFFD30, 'd6')
    a.asr_w(3, 'd6')                       # buffer row of Y0
    a.move('w', '#$7FFF', 'd4')            # replay: absolute step on screen
    a.tst('b', INRP)
    a.br('beq', 'p_go')
    a.moveq(0, 'd0')
    a.move('b', 0xFFFFE6C2, 'd0')
    a.sub('b', CUR, 'd0')                  # steps between the shown one and the newest (mod 256)
    a.andi('w', 0xFF, 'd0')
    a.move('w', ABS, 'd4')
    a.sub('w', 'd0', 'd4')
    a.label('p_go')
    # in-field overlay up (coach / referee speech bubble and portrait, score panels): the game draws them into plane A
    # as high-priority cells in palettes 1-3 at the top of the screen, with sprite captions under them. Sample the
    # plane-A RAM copy at screen rows FB_OVL_ROWS x cols FB_OVL_COLS; with FB_OVL_NEED such cells every stain on screen
    # is taken off (hide path) until they are gone, then the pass draws them again (OVL is part of the signature).
    a.moveq(0, 'd2')
    for sr in FB_OVL_ROWS:
        for sc in FB_OVL_COLS:
            lb = 'ov_%d_%d' % (sr, sc)
            a.move('w', 'd6', 'd1')
            a.addi('w', sr, 'd1')
            a.andi('w', 31, 'd1')
            a.lsl_w(7, 'd1')
            a.move('w', 'd5', 'd0')
            a.addi('w', sc, 'd0')
            a.andi('w', 63, 'd0')
            a.add('w', 'd0', 'd0')
            a.add('w', 'd0', 'd1')
            a.lea(FB_BUF, 'a0')
            a.raw(W(0xD0C1))               # adda.w d1,a0
            a.move('w', '(a0)', 'd0')
            a.br('bpl', lb)                # low priority: field
            a.move('w', 'd0', 'd1')
            a.andi('w', 0x6000, 'd1')
            a.br('beq', lb)                # palette 0: field art (yard numbers, pits)
            a.andi('w', 0x7FF, 'd0')
            a.cmpi('w', FB_T0, 'd0')
            a.br('bcs', lb + 'y')
            a.cmpi('w', FB_T0 + FB_NT, 'd0')
            a.br('bcs', lb)                # a stain
            a.cmpi('w', FB_T1, 'd0')
            a.br('bcs', lb + 'y')
            a.cmpi('w', FB_T1 + FB_NT1, 'd0')
            a.br('bcs', lb)
            a.label(lb + 'y')
            a.addq('w', 1, 'd2')
            a.label(lb)
    a.moveq(0, 'd0')
    a.cmpi('w', FB_OVL_NEED, 'd2')
    a.br('bcs', 'ov_no')
    a.moveq(1, 'd0')
    a.label('ov_no')
    a.tst('b', FORCE)
    a.br('beq', 'ov_nf')
    a.moveq(1, 'd0')
    a.clr('b', FORCE)
    a.label('ov_nf')
    a.movea_w('d0', 'a1')                  # a1 = overlay flag until the walk (signature below)
    a.br('bsr', 'kick')                    # kickable bones (needs a1 overlay, a3 a4 d5 d6 camera; keeps every register)
    # skip the walk when nothing it depends on changed (camera cell, buffer origin, replay step, list) for the last
    # FB_PASSES passes: the game's row/column builders only write plane A when the camera cell changes (they can run
    # after this pass in the same update, hence a few passes per change), and a full redraw forces a run ($C5062)
    a.lea(SIG, 'a0')
    a.moveq(0, 'd1')                       # d1 = 1 when anything differs
    for n_, src in enumerate(('a3', 'a4', 'd5', 'd6', 'd4', CNT, WR, PLAY, INRP, 'a1')):
        if src == CNT:
            a.move('w', src, 'd0')
        elif isinstance(src, int):
            a.moveq(0, 'd0')
            a.move('b', src, 'd0')
        else:
            a.move('w', src, 'd0')
        a.cmp('w', '(a0)', 'd0')
        a.br('beq', 'sg_%d' % n_)
        a.move('w', 'd0', '(a0)')
        a.moveq(1, 'd1')
        a.label('sg_%d' % n_)
        a.addq('l', 2, 'a0')
    a.tst('w', 'd1')
    a.br('beq', 'sg_same')
    a.move('b', '#%d' % FB_PASSES, CDN)
    a.label('sg_same')
    a.tst('b', CDN)
    a.br('beq', 'p_out')
    a.subq('b', 1, CDN)
    a.subq('w', 1, 'd7')
    a.lea(ENT, 'a2')
    a.label('p_lp')
    a.moveq(0, 'd1')                       # whole splat off the maintained window: next (rows first, the rarer hit)
    a.move('b', '$1(a2)', 'd1')
    a.raw(W(0x924C))                       # sub.w a4,d1 -> dy
    a.move('w', 'd1', 'd0')
    a.addq('w', 2, 'd0')
    a.cmpi('w', 32, 'd0')                  # dy in -2..29
    a.br('bcc', 'p_ne')
    a.moveq(0, 'd0')
    a.move('b', '(a2)', 'd0')
    a.raw(W(0x904B))                       # sub.w a3,d0 -> dx
    a.move('w', 'd0', 'd2')
    a.addq('w', 1, 'd2')
    a.cmpi('w', 42, 'd2')                  # dx in -1..40
    a.br('bcc', 'p_ne')
    a.movea_w('d0', 'a5')                  # a5 = dx, a6 = dy
    a.movea_w('d1', 'a6')
    a.moveq(1, 'd3')                       # shown?
    a.move('b', '$3(a2)', 'd0')
    a.cmp('b', PLAY, 'd0')                 # an earlier play: always
    a.br('bne', 'p_vis')
    a.cmp('w', '$4(a2)', 'd4')
    a.br('bge', 'p_vis')
    a.moveq(0, 'd3')
    a.label('p_vis')
    a.tst('w', SIG + 18)                   # overlay up: hide every splat
    a.br('beq', 'p_vis2')
    a.moveq(0, 'd3')
    a.label('p_vis2')
    a.btst(7, '$2(a2)')                    # kicked part in flight: off (its sprite is shown instead)
    a.br('beq', 'p_vis3')
    a.moveq(0, 'd3')
    a.label('p_vis3')
    a.moveq(0, 'd2')                       # a1 = the 4 words of this kind
    a.move('b', '$2(a2)', 'd2')
    a.andi('w', 0x7F, 'd2')
    a.lsl_w(3, 'd2')
    a.lea(WT, 'a1')
    a.raw(W(0xD2C2))                       # adda.w d2,a1
    for k in range(4):
        kx, ky = k & 1, k >> 1
        sk = 'p_s%d' % k
        a.raw(W(0x300D))                   # move.w a5,d0
        if kx: a.addq('w', 1, 'd0')
        a.cmpi('w', 41, 'd0')              # columns X0 .. X0+40
        a.br('bcc', sk)
        a.raw(W(0x320E))                   # move.w a6,d1
        a.addq('w', ky + 1, 'd1')
        a.cmpi('w', 31, 'd1')              # rows Y0-1 .. Y0+29
        a.br('bcc', sk)
        a.subq('w', 1, 'd1')
        a.add('w', 'd6', 'd1')
        a.andi('w', 31, 'd1')
        a.lsl_w(7, 'd1')
        a.add('w', 'd5', 'd0')
        a.andi('w', 63, 'd0')
        a.add('w', 'd0', 'd0')
        a.add('w', 'd0', 'd1')             # byte offset in the plane
        a.lea(FB_BUF, 'a0')
        a.raw(W(0xD0C1))                   # adda.w d1,a0
        a.move('w', '$%x(a1)' % (2 * k) if k else '(a1)', 'd0')
        a.tst('w', 'd3')
        a.br('beq', sk + 'h')
        a.cmp('w', '(a0)', 'd0')
        a.br('beq', sk)
        a.move('w', '(a0)', 'd2')
        a.andi('w', 0x7FF, 'd2')
        a.cmpi('w', FB_BLANK, 'd2')
        a.br('bne', sk)                    # something of the game's own is there
        a.move('w', 'd0', '(a0)')
        a.br('bsr', 'vwrite')
        a.br('bra', sk)
        a.label(sk + 'h')
        a.cmp('w', '(a0)', 'd0')
        a.br('bne', sk)
        a.move('w', '#%d' % FB_BLANK, 'd0')
        a.move('w', 'd0', '(a0)')
        a.br('bsr', 'vwrite')
        a.label(sk)
    a.label('p_ne')
    a.addq('l', 6, 'a2')
    a.dbra('d7', 'p_lp')
    a.label('p_out')
    a.clr('b', FORCE)                      # (an empty list leaves the pass before the overlay test)
    if prof:                               # lines = (vblanks now - then) * 262 + V now - V then; sum, count, max at prof+4/8/12
        def lin(d):
            a.cmpi('w', 0xEA, d)
            a.br('bls', 'pl_%s' % d)
            a.addq('w', 6, d)
            a.label('pl_%s' % d)
        a.moveq(0, 'd0')
        a.move('b', 0xC00008, 'd0')
        lin('d0')
        a.move('w', prof, 'd1')
        lin('d1')
        a.sub('w', 'd1', 'd0')
        a.move('w', 0xFFFFF4E6, 'd1')
        a.sub('w', prof + 2, 'd1')
        a.br('beq', 'pl_clean')            # a vblank inside the pass: its handler time is in the count, keep apart
        a.addq('l', 1, prof + 14)
        a.br('bra', 'pl_nomax')
        a.label('pl_clean')
        a.ext('l', 'd0')
        a.br('bmi', 'pl_nomax')            # (V counter read across a mode change: drop)
        a.raw(W(0xD1B9) + L(prof + 4))     # add.l d0,prof+4
        a.addq('l', 1, prof + 8)
        a.cmp('w', prof + 12, 'd0')
        a.br('ble', 'pl_nomax')
        a.move('w', 'd0', prof + 12)
        a.label('pl_nomax')
    a.movem_pop(0xFF, 0x7F)
    a.rts()

    # ---- kick: flights, then actors through bone splats (see FB_KICK above). In: a1 overlay, a3 X0, a4 Y0, d5, d6
    a.label('kick')
    a.movem_push(0xFF, 0x7F)
    a.raw(W(0x2C49))                       # movea.l a1,a6 (overlay flag)
    a.lea(FB_ANIM, 'a0')                   # flights: count down, land (show the splat again, pass runs)
    a.moveq(FB_NANIM - 1, 'd7')
    a.label('k_al')
    a.tst('b', '(a0)')
    a.br('beq', 'k_an')
    a.subq('b', 1, '(a0)')
    a.br('bne', 'k_an')
    a.moveq(0, 'd0')
    a.move('b', '$1(a0)', 'd0')
    a.cmp('w', CNT, 'd0')
    a.br('bcc', 'k_land')
    a.mulu('#6', 'd0')
    a.lea(ENT, 'a2')
    a.raw(W(0xD4C0))                       # adda.w d0,a2
    a.bclr(7, '$2(a2)')
    a.label('k_land')
    a.move('b', '#%d' % FB_PASSES, CDN)
    a.label('k_an')
    a.raw(W(0xD0FC) + W(12))               # adda.w #12,a0
    a.dbra('d7', 'k_al')
    a.tst('b', INRP)                       # no kicks in a replay or under a speech screen / score panel
    a.br('bne', 'k_out')
    a.raw(W(0x300E))                       # move.w a6,d0
    a.br('bne', 'k_out')
    a.move('b', '#2', FB_LIVE)             # field shown, live play: flight sprites may draw (kspr)
    a.lea(0xFFFFF504, 'a2')                # actors
    a.lea(FB_PREV, 'a5')
    a.moveq(FB_NACT - 1, 'd7')
    a.label('k_act')
    a.move('w', '$2(a2)', 'd0')            # x
    a.move('w', '$6(a2)', 'd1')            # y
    a.move('w', '(a5)', 'd2')
    a.move('w', '$2(a5)', 'd3')
    a.move('w', 'd0', '(a5)')
    a.move('w', 'd1', '$2(a5)')
    a.sub('w', 'd0', 'd2')                 # d2 = old - new = -dx
    a.neg('w', 'd2')
    a.sub('w', 'd1', 'd3')
    a.neg('w', 'd3')                       # d2 dx, d3 dy
    a.moveq(0, 'd4')
    a.move('b', '(a2)', 'd4')              # state
    a.cmpi('w', 31, 'd4')
    a.br('bhi', 'k_nx')
    a.lea(T.get('k_down', 0), 'a0')        # lying / falling / dead: no kicks
    a.tst('b', '0(a0,d4.w)')
    a.br('bne', 'k_nx')
    a.move('w', 'd2', 'd4')                # |dx| + |dy| in 2..48, each <= 24
    a.br('bpl', 'k_ax')
    a.neg('w', 'd4')
    a.label('k_ax')
    a.cmpi('w', 24, 'd4')
    a.br('bhi', 'k_nx')
    a.move('w', 'd3', 'd6')
    a.br('bpl', 'k_ay')
    a.neg('w', 'd6')
    a.label('k_ay')
    a.cmpi('w', 24, 'd6')
    a.br('bhi', 'k_nx')
    a.movea_w('d6', 'a4')                  # a4 = |dy| (camera Y0 no longer needed here: saved on the stack)
    a.add('w', 'd4', 'd6')
    a.cmpi('w', 2, 'd6')
    a.br('bcs', 'k_nx')
    a.movea_w('d4', 'a3')                  # a3 = |dx|
    a.move('w', CNT, 'd6')                 # splats
    a.br('beq', 'k_nx')
    a.subq('w', 1, 'd6')
    a.lea(ENT, 'a1')
    a.label('k_sl')
    a.move('b', '$2(a1)', 'd4')            # bone kinds only (3..6), not in flight
    a.br('bmi', 'k_sn')
    a.cmpi('b', 3, 'd4')
    a.br('bcs', 'k_sn')
    a.moveq(0, 'd4')
    a.move('b', '(a1)', 'd4')
    a.lsl_w(3, 'd4')
    a.neg('w', 'd4')
    a.add('w', 'd0', 'd4')                 # feet x - box x in -2..17
    a.addq('w', 2, 'd4')
    a.cmpi('w', 20, 'd4')
    a.br('bcc', 'k_sn')
    a.moveq(0, 'd4')
    a.move('b', '$1(a1)', 'd4')
    a.lsl_w(3, 'd4')
    a.neg('w', 'd4')
    a.add('w', 'd1', 'd4')                 # feet y - box y in 0..17
    a.cmpi('w', 18, 'd4')
    a.br('bcc', 'k_sn')
    a.br('bsr', 'kone')
    a.br('bra', 'k_nx')                    # one kick per actor per update
    a.label('k_sn')
    a.addq('l', 6, 'a1')
    a.dbra('d6', 'k_sl')
    a.label('k_nx')
    a.raw(W(0xD4FC) + W(128))              # adda.w #128,a2
    a.addq('l', 4, 'a5')
    a.dbra('d7', 'k_act')
    a.label('k_out')
    a.movem_pop(0xFF, 0x7F)
    a.rts()

    # ---- kone: kick splat a1 by dx d2 / dy d3 (a3 |dx|, a4 |dy|). Camera from the caller's saved registers.
    a.label('kone')
    a.movem_push(0xFF, 0x7F)
    a.moveq(0, 'd4')                       # dir x: sign(dx) if 2|dx| >= |dy|
    a.raw(W(0x300B))                       # move.w a3,d0
    a.add('w', 'd0', 'd0')
    a.raw(W(0xB04C))                       # cmp.w a4,d0
    a.br('bcs', 'ko_x0')
    a.tst('w', 'd2')
    a.br('beq', 'ko_x0')
    a.moveq(FB_KICK, 'd4')
    a.tst('w', 'd2')
    a.br('bpl', 'ko_x0')
    a.moveq(-FB_KICK, 'd4')
    a.label('ko_x0')
    a.moveq(0, 'd5')                       # dir y: sign(dy) if 2|dy| >= |dx|
    a.raw(W(0x300C))                       # move.w a4,d0
    a.add('w', 'd0', 'd0')
    a.raw(W(0xB04B))                       # cmp.w a3,d0
    a.br('bcs', 'ko_y0')
    a.tst('w', 'd3')
    a.br('beq', 'ko_y0')
    a.moveq(FB_KICK, 'd5')
    a.tst('w', 'd3')
    a.br('bpl', 'ko_y0')
    a.moveq(-FB_KICK, 'd5')
    a.label('ko_y0')
    a.moveq(0, 'd0')
    a.move('b', '(a1)', 'd0')              # old cell
    a.moveq(0, 'd1')
    a.move('b', '$1(a1)', 'd1')
    a.move('w', 'd0', 'd2')                # new cell, clamped to 0..108 / 0..190
    a.add('w', 'd4', 'd2')
    a.br('bpl', 'ko_c1')
    a.moveq(0, 'd2')
    a.label('ko_c1')
    a.cmpi('w', 108, 'd2')
    a.br('ble', 'ko_c2')
    a.moveq(108, 'd2')
    a.label('ko_c2')
    a.move('w', 'd1', 'd3')
    a.add('w', 'd5', 'd3')
    a.br('bpl', 'ko_c3')
    a.moveq(0, 'd3')
    a.label('ko_c3')
    a.cmpi('w', 190, 'd3')
    a.br('ble', 'ko_c4')
    a.move('w', '#190', 'd3')
    a.label('ko_c4')
    a.cmp('w', 'd0', 'd2')
    a.br('bne', 'ko_mv')
    a.cmp('w', 'd1', 'd3')
    a.br('beq', 'ko_out')
    a.label('ko_mv')
    # blank the old 4 cells where they still hold this splat's words (window test as the pass)
    a.movem_push(0x3F, 0x00)               # d0-d5
    a.move('w', 0xFFFFFD04, 'd4')
    a.asr_w(3, 'd4')                       # X0
    a.move('w', 0xFFFFFD06, 'd5')
    a.asr_w(3, 'd5')                       # Y0
    a.move('w', 'd0', 'd6')
    a.sub('w', 'd4', 'd6')                 # d6 = dx cells
    a.move('w', 'd1', 'd7')
    a.sub('w', 'd5', 'd7')                 # d7 = dy cells
    a.move('w', 0xFFFFFD2C, 'd4')
    a.neg('w', 'd4')
    a.asr_w(3, 'd4')                       # buffer column of X0
    a.move('w', 0xFFFFFD30, 'd5')
    a.asr_w(3, 'd5')                       # buffer row of Y0
    a.moveq(0, 'd2')
    a.move('b', '$2(a1)', 'd2')
    a.andi('w', 0x7F, 'd2')
    a.lsl_w(3, 'd2')
    a.lea(WT, 'a2')
    a.raw(W(0xD4C2))                       # adda.w d2,a2
    for k in range(4):
        kx, ky = k & 1, k >> 1
        sk = 'ko_b%d' % k
        a.move('w', 'd6', 'd2')
        if kx: a.addq('w', 1, 'd2')
        a.cmpi('w', 41, 'd2')
        a.br('bcc', sk)
        a.move('w', 'd7', 'd3')
        a.addq('w', ky + 1, 'd3')
        a.cmpi('w', 31, 'd3')
        a.br('bcc', sk)
        a.subq('w', 1, 'd3')
        a.add('w', 'd5', 'd3')
        a.andi('w', 31, 'd3')
        a.lsl_w(7, 'd3')
        a.add('w', 'd4', 'd2')
        a.andi('w', 63, 'd2')
        a.add('w', 'd2', 'd2')
        a.add('w', 'd2', 'd3')
        a.lea(FB_BUF, 'a0')
        a.raw(W(0xD0C3))                   # adda.w d3,a0
        a.move('w', '$%x(a2)' % (2 * k) if k else '(a2)', 'd2')
        a.cmp('w', '(a0)', 'd2')
        a.br('bne', sk)
        a.move('w', '#%d' % FB_BLANK, '(a0)')
        a.move('w', '#%d' % FB_BLANK, 'd0')
        a.moveq(0, 'd1')
        a.move('w', 'd3', 'd1')
        a.br('bsr', 'vwrite')
        a.label(sk)
    a.movem_pop(0x3F, 0x00)
    a.move('b', 'd2', '(a1)')              # new cell
    a.move('b', 'd3', '$1(a1)')
    a.move('b', '#%d' % FB_PASSES, CDN)    # the pass draws it there
    # flight: a free slot (timer 0) takes it, else it just hops
    a.lea(FB_ANIM, 'a0')
    a.moveq(FB_NANIM - 1, 'd7')
    a.label('ko_fs')
    a.tst('b', '(a0)')
    a.br('beq', 'ko_fl')
    a.raw(W(0xD0FC) + W(12))               # adda.w #12,a0
    a.dbra('d7', 'ko_fs')
    a.br('bra', 'ko_out')
    a.label('ko_fl')
    a.move('b', '#%d' % FB_ANIM_T, '(a0)')
    a.move('l', 'a1', 'd4')                # splat index = (a1 - ENT) / 6
    a.raw(W(0x0484) + L(ENT & 0xFFFFFFFF)) # subi.l #ENT,d4
    a.raw(W(0x88FC) + W(6))                # divu.w #6,d4
    a.move('b', 'd4', '$1(a0)')
    a.lsl_w(3, 'd0'); a.move('w', 'd0', '$2(a0)')   # from (px)
    a.lsl_w(3, 'd1'); a.move('w', 'd1', '$4(a0)')
    a.lsl_w(3, 'd2'); a.move('w', 'd2', '$6(a0)')   # to (px)
    a.lsl_w(3, 'd3'); a.move('w', 'd3', '$8(a0)')
    a.bset(7, '$2(a1)')                    # hidden while it flies
    a.label('ko_out')
    a.movem_pop(0xFF, 0x7F)
    a.rts()

    # ---- kspr (jmp from fb_sprord.HOOK at the sprite-list flush): one 16x16 sprite per flight into the gore side buffer
    a.label('kspr')
    a.movem_push(0xFF, 0x7F)
    a.tst('b', FB_LIVE)                    # field pass not run lately (other screen, replay, speech panel): no flights
    a.br('beq', 'ks_x')
    a.subq('b', 1, FB_LIVE)
    a.lea(FB_ANIM, 'a0')
    a.moveq(FB_NANIM - 1, 'd7')
    a.label('ks_l')
    a.moveq(0, 'd6')
    a.move('b', '(a0)', 'd6')
    a.br('beq', 'ks_n')
    a.neg('w', 'd6')
    a.addq('w', FB_ANIM_T, 'd6')           # t = 0..7
    a.move('w', '$6(a0)', 'd0')            # x = x0 + (x1 - x0) * t / 8
    a.sub('w', '$2(a0)', 'd0')
    a.muls('d6', 'd0')
    a.asr_l(3, 'd0')
    a.add('w', '$2(a0)', 'd0')
    a.move('w', '$8(a0)', 'd1')            # y likewise, minus the hop
    a.sub('w', '$4(a0)', 'd1')
    a.muls('d6', 'd1')
    a.asr_l(3, 'd1')
    a.add('w', '$4(a0)', 'd1')
    a.lea(T.get('ks_arc', 0), 'a1')
    a.moveq(0, 'd2')
    a.move('b', '0(a1,d6.w)', 'd2')
    a.sub('w', 'd2', 'd1')
    a.sub('w', 0xFFFFFD04, 'd0')           # screen + 128
    a.addi('w', 128, 'd0')
    a.sub('w', 0xFFFFFD06, 'd1')
    a.addi('w', 128, 'd1')
    a.cmpi('w', 112, 'd0'); a.br('bcs', 'ks_n')
    a.cmpi('w', 448, 'd0'); a.br('bcc', 'ks_n')
    a.cmpi('w', 112, 'd1'); a.br('bcs', 'ks_n')
    a.cmpi('w', 352, 'd1'); a.br('bcc', 'ks_n')
    a.moveq(0, 'd3')
    a.move('b', SP_DEFCNT, 'd3')
    a.cmpi('w', 80, 'd3')
    a.br('bcc', 'ks_n')
    a.move('w', 'd3', 'd4')
    a.lsl_w(3, 'd4')
    a.lea(SP_DEF, 'a2')
    a.raw(W(0xD4C4))                       # adda.w d4,a2
    a.move('w', 'd1', '(a2)')
    a.move('b', '#5', '$2(a2)')                 # 16x16 (side-buffer entries carry no gore bit; links set at the append)
    a.clr('b', '$3(a2)')
    a.move('w', 'd6', 'd4')                # flips tumble: every 2 updates
    a.lsr_w(1, 'd4')
    a.andi('w', 3, 'd4')
    a.add('w', 'd4', 'd4')
    a.lea(T.get('ks_flp', 0), 'a1')
    a.move('w', '0(a1,d4.w)', 'd4')
    a.addi('w', 0xC000 | FB_TS, 'd4')      # priority, palette line 2 (the stains' line), tile
    a.move('w', 'd4', '$4(a2)')
    a.move('w', 'd0', '$6(a2)')
    a.addq('b', 1, SP_DEFCNT)
    a.label('ks_n')
    a.raw(W(0xD0FC) + W(12))               # adda.w #12,a0
    a.dbra('d7', 'ks_l')
    a.label('ks_x')
    a.movem_pop(0xFF, 0x7F)
    a.rts()

    # ---- play start (jsr from $1248): replaced move, new play number, step count 0
    a.label('pstart')
    a.move('l', '#$FFFF1504', 0xFFFFE6BE)
    a.addq('b', 1, PLAY)
    a.clr('w', ABS)
    a.rts()
    # ---- one step recorded (jsr from $138C)
    a.label('step')
    a.addq('b', 1, 0xFFFFE6C2)
    a.addq('w', 1, ABS)
    a.rts()
    # ---- replay applies step d3 (jsr from $13BA; stack +4)
    a.label('rstep')
    a.move('b', '$55(a7)', 'd3')
    a.move('w', '$56(a7)', 'd7')
    a.move('b', 'd3', CUR)
    a.move('b', '#1', INRP)
    a.rts()
    # ---- replay exit (jmp from $1A52)
    a.label('rexit')
    a.clr('b', INRP)
    a.raw(W(0x4FEF) + W(0x128))            # lea $128(a7),a7
    a.raw(W(0x4CDF) + W(0x3CF8))           # movem.l (a7)+,d3-d7/a2-a5
    a.rts()
    a.label('words')
    a.raw(b''.join(W(fb_word(kd, k)) for kd in range(FB_NKIND) for k in range(4)))
    a.label('ks_arc')
    a.raw(bytes(FB_ARC))
    a.label('ks_flp')
    a.raw(b''.join(W(f) for f in FB_FLIPS))
    a.label('k_down')
    a.raw(bytes(1 if i in FB_DOWN else 0 for i in range(32)))
    return a


def apply_football(orig, b, base=0x220000, ram=FB_RAM, prof=None):
    """Patch b (XMLF build, 4 MiB after --blood) in place. Returns (end, report)."""
    end_lim = 0x240000
    assert len(b) >= end_lim
    assert b[base:end_lim] == b'\xff' * (end_lim - base), 'stains ROM area not free'
    sites = {FB_DEATH_SITE: '4243162a0037', FB_PASS_SITE: '700111c0e6bc', FB_PSTART_SITE: '23fcffff1504ffffe6be',
             FB_STEP_SITE: '5239ffffe6c2', FB_FOLLOW_SITE: '508f4cdf1c18', FB_OVL_SITE: '4eb9000c4f88', FB_RSTEP_SITE: '162f00513e2f0052', FB_REXIT_SITE: '4fef01284cdf3cf8'}
    for at in FB_NEWGAME_SITES:
        sites[at] = '4eb9000dfc2c'
    for at, hx in sites.items():
        assert b[at:at + len(hx) // 2].hex() == hx == orig[at:at + len(hx) // 2].hex(), hex(at)
    a0, a1 = fb_art()
    art = a0 + a1 + fb_sprite_art()            # block 1 = bone bottom half + the 4 sprite tiles (VRAM $7E0-$7E5)
    assert len(a0) == 32 * FB_NT and len(a1) == 32 * FB_NT1
    b[base:base + len(art)] = art
    code_at = base + len(art)
    a = fb_code(code_at, ram, base, prof=prof); a.bytes()
    a = fb_code(code_at, ram, base, a.labels, prof=prof)       # second pass: word table address known
    code = a.bytes()
    b[code_at:code_at + len(code)] = code
    end = code_at + len(code)
    assert end <= end_lim
    lst = listing(code[:a.labels['words'] - code_at], code_at)
    J = lambda t: W(0x4EB9) + L(t)
    b[FB_DEATH_SITE:FB_DEATH_SITE + 6] = J(a.labels['death'])
    b[FB_PASS_SITE:FB_PASS_SITE + 6] = J(a.labels['pass'])
    b[FB_FOLLOW_SITE:FB_FOLLOW_SITE + 6] = W(0x4EF9) + L(a.labels['fend'])
    b[FB_OVL_SITE:FB_OVL_SITE + 6] = J(a.labels['ovh'])
    b[FB_PSTART_SITE:FB_PSTART_SITE + 10] = J(a.labels['pstart']) + W(0x4E71) * 2
    b[FB_STEP_SITE:FB_STEP_SITE + 6] = J(a.labels['step'])
    b[FB_RSTEP_SITE:FB_RSTEP_SITE + 8] = J(a.labels['rstep']) + W(0x4E71)
    b[FB_REXIT_SITE:FB_REXIT_SITE + 8] = W(0x4EF9) + L(a.labels['rexit']) + W(0x4E71)
    for at in FB_NEWGAME_SITES:
        b[at:at + 6] = J(a.labels['ngame'])
    kspr_hook = None                           # fb_sprord (--hitblood) flush calls its 6-byte HOOK slot (rts nop nop) first
    if b[0xC7FBC:0xC7FBE] == W(0x4EF9):
        fl = struct.unpack_from('>I', b, 0xC7FBE)[0]
        if b[fl - 6:fl] == W(0x4E75) + W(0x4E71) * 2:
            b[fl - 6:fl] = W(0x4EF9) + L(a.labels['kspr']); kspr_hook = hex(fl - 6)
    return end, {'kick_sprite_hook': kspr_hook, 'kick_ram': [hex(FB_PREV & 0xFFFFFF), hex(FB_LIVE & 0xFFFFFF)],'rom': [hex(base), hex(end)], 'ram': [hex(ram & 0xFFFFFF), hex((ram + 12 + 6 * FB_N + 22 - 1) & 0xFFFFFF)],
                 'tiles': [hex(FB_T0), hex(FB_T0 + FB_NT - 1), hex(FB_T1), hex(FB_T1 + FB_NT1 - 1)], 'splats_max': FB_N,
                 'entry': {k: hex(v) for k, v in a.labels.items() if k in ('death', 'pass', 'ngame', 'fend', 'pcore', 'fart', 'pstart', 'step', 'rstep', 'rexit', 'words', 'kick', 'kone', 'kspr')},
                 'sites': [hex(x) for x in sites], 'listing_lines': len(lst)}


if __name__ == '__main__':
    a = hk_code(0x327C00, 0xFFFFF400, 0x3DF); a.bytes(); a = hk_code(0x327C00, 0xFFFFF400, 0x3DF, a.labels)
    print('\n'.join(listing(a.bytes()[:a.labels['t_flsa'] - 0x327C00], 0x327C00)))
    print({k: hex(v) for k, v in a.labels.items()})
