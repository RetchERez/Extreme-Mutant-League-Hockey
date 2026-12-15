#!/usr/bin/env python3
"""Football: gore sprites yield to bodies (part of --hitblood, 2026-12-13).

Why (user: "visual glitches during tackles"; qa/tackle): the game builds one sprite list per frame
(RAM $FFE3E4, 80 entries, count $FFE67C, flushed to VRAM by $C7FBC). Each player's pieces go in
as it is drawn ($C71BE for actors, $DA9F0 for other objects), and the list is cut at 80, so every
blood / spray piece of a player drawn early took a slot from players drawn later: those lost
pieces or vanished for the frame. Seeded play from the same state, 40000 frames:
    frames in play with the list full: clean-art build 60, core blood 264, + hit spray 1495
    lines over 20 sprites (the VDP drops the rest of the line): 9379 / 15698 / 22660
Fix: every piece the gore build added to a player frame (core blood, gibs, hit spray; pieces past
the clean ROM's count, tools in hitblood.py) carries bit 7 in its first byte. The game copies that
byte straight into the list's size byte ($DAAD6 / $C734E: move.b (a3),2(a2)); it only ever
uses bits 0-3 there (andi #12 / #15 / #3), and the clean game never sets bits 4-7 (checked over
15000 frames, qa/tackle). After each draw call made in game time, SCAN moves the marked entries
out of the list into a side buffer (bit 7 cleared there) and closes the gap (moved entries get
their link rewritten, as the game writes it), so the next player has the room. At the flush the
side buffer is appended while the list has room, then the game's own flush runs.
Timing rule (qa/kick, qa/scramble): the game draws some sprites from its vblank handler and flushes
the list there, and that handler must finish its VRAM transfers inside vblank. A first version that
scanned in those calls and renumbered all 80 links at the flush (~10000 extra cycles in vblank)
scrambled the screen (192 events in 40000 frames; a bare delay loop in the same place did the same).
Now draw calls at interrupt level >= 6 (the vblank handler; the game's main loop runs at mask 4, 2026-12-14 fix) skip the scan, the flush only scans the few entries added
since the last scan and appends the side buffer, and game-time scans run with interrupts masked
(a few hundred cycles), so the vblank flush never cuts into one. Result: bodies first, gore after them; when the list or a
line is full it is gore that is not drawn. Gore now draws behind other players' bodies (it was
already behind its own body).

RAM: $FF0500 scan position, $FF0501 side count, $FF0502-$FF0781 side buffer (80 x 8): inside
$FF0000-$FF0A79 (never touched or read by the game: qa/RAM_CLAIMS.md), clear of stains
$FF0000-$FF0321 and the QA-only profile bytes $FF0400-$FF0413. Garbage (power-on) is safe:
side count > 80 or scan position > list count reset both to 0.
Size-byte masks (in place, 4 bytes each): $C7472, $DABCE, $DAD5A, see MASKS (the only reads of the size byte
that used it unmasked: table index for the tile count; all others mask with &12 / &15 / &3).
Hooks (whole instructions replaced, originals re-run in the stubs):
  $C752A (6) actor draw $C71BE exit  movem.l -36(a6),d3-d7/a2-a5 -> jmp DRAW_X
  $DADA4 (8) object draw $DA9F0 exit lea 16(a7),a7; movem.l (a7)+,... -> jmp EMIT_X + nop
  $C7FBC (6) list flush entry        tst.b $E67C.w; beq $C8012 -> jmp FLUSH (empty list: side buffer dropped, game path)
  $C676A (6) list reset, screen set-up moveq #0,d0; move.b d0,$E67C.w -> jsr RST1 (same + side buffer emptied)
  $C7BEA (10) list reset in the tile-cache reset $C7B48  move.b d0,$E67C.w; move.w d0,$FFFF74 -> jsr RST2 + 2 nop
  (without the reset hooks, a screen set-up's flush of an empty list ($D239E) appended stale gore and queued a sprite
  DMA the game never does; it took the DMA budget of the field art upload: scrambled end zone in mode 20, qa/kick)
"""
import struct, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'replay'))
from asm68k import Asm, listing  # noqa: E402

SAT, CNT = 0xFFE3E4, 0xFFE67C
SCANPOS, DEFCNT, DEF = 0xFF0500, 0xFF0501, 0xFF0502
MAXDEF = 80
GORE = 0x80
import os
# QA-only builds (never shipped): SPRORD_QA_SNAP=1 copies each flushed list (gore bit still set) to
# $FF0790 (count $FF078F, flush counter $FF078E); SPRORD_QA_NOREORDER=1 keeps v1.0 order (scan does
# nothing, flush only snapshots), for the A/B measure (tools/sprord_measure.py)
QA_SNAP = os.environ.get('SPRORD_QA_SNAP') == '1'
QA_NOREORDER = os.environ.get('SPRORD_QA_NOREORDER') == '1'
QA_TAIL = os.environ.get('SPRORD_QA_TAIL') == '1'   # QA only: $FF09F4 += tail entries scanned at the flush, $FF09F6 += 1, $FF09F8 += GD
SNAP, SNAPN, SNAPK = 0xFF0790, 0xFF078F, 0xFF078E
GD, KSF = 0xFF0782, 0xFF0783        # v2: gore block size (top of the list RAM), kick-sprite pass done for this list
BUDGET, VRAM_SAT, DMA = 0xFFE678, 0xFFFFA0, 0xDA0A8   # the game's DMA budget word, SAT VRAM address word, DMA routine (dest, src, words)
SAT_LONG = 0xFFFFE3E4
H_DRAW, H_EMIT, H_FLUSH = 0xC752A, 0xDADA4, 0xC7FBC
H_RST1, H_RST2 = 0xC676A, 0xC7BEA   # the game's own list resets (screen set-up $C676A; tile-cache reset $C7B48 at $C7BEA)
ORIG = {H_DRAW: bytes.fromhex('4CEE3CF8FFDC4E5E4E75'),         # movem.l -36(a6),d3-d7/a2-a5; unlk a6; rts
        H_EMIT: bytes.fromhex('4FEF00104CDF3C784E75'),         # lea 16(a7),a7; movem.l (a7)+,d3-d6/a2-a5; rts
        H_FLUSH: bytes.fromhex('4A38E67C6750'),                # tst.b $E67C.w; beq $C8012
        H_RST1: bytes.fromhex('700011C0E67C'),                 # moveq #0,d0; move.b d0,$E67C.w
        H_RST2: bytes.fromhex('11C0E67C33C0FFFFFF74')}         # move.b d0,$E67C.w; move.w d0,$FFFFFF74
FLUSH_EMPTY, FLUSH_GO = 0xC8012, 0xC7FC2
# The three tile requests that index the per-size tile-count table with the raw size byte (sign-extended, no mask):
# move.b (aN),d2; ext.w d2 -> moveq #15,d2; and.b (aN),d2 (same value for every clean byte 0-15, gore bit ignored).
# Found 2026-12-13 (qa/scramble): with the gore bit and no mask the table read went 128 bytes back, the tile cache
# got a garbage tile count and uploaded junk over VRAM (scrambled screen, 192 events in 40000 frames).
MASKS = {0xC7472: (bytes.fromhex('14114882'), bytes.fromhex('740FC411')),   # actor draw, uncached-art path
         0xDABCE: (bytes.fromhex('14104882'), bytes.fromhex('740FC410')),   # object draw, branch $DAB58
         0xDAD5A: (bytes.fromhex('14104882'), bytes.fromhex('740FC410'))}   # object draw, branch $DACF4


def snap(a):
    """QA: copy the list (CNT entries) and then the gore block (GD entries, chain order 79 down) to SNAP; count to SNAPN."""
    a.movem_push(0b00000111, 0b00000011)
    a.addq('b', 1, SNAPK); a.lea(SAT, 'a0'); a.lea(SNAP, 'a1')
    a.moveq(0, 'd0'); a.move('b', CNT, 'd0'); a.move('w', 'd0', 'd2')
    a.label('q_l'); a.tst('w', 'd0'); a.br('beq', 'q_g'); a.move('l', '(a0)+', '(a1)+'); a.move('l', '(a0)+', '(a1)+'); a.subq('w', 1, 'd0'); a.br('bra', 'q_l')
    a.label('q_g'); a.moveq(0, 'd0'); a.move('b', GD, 'd0'); a.add('w', 'd0', 'd2'); a.lea(SAT + 8 * 79, 'a0')
    a.label('q_l2'); a.tst('w', 'd0'); a.br('beq', 'q_e'); a.move('l', '(a0)', '(a1)+'); a.move('l', '4(a0)', '(a1)+'); a.raw(bytes.fromhex('41E8FFF8')); a.subq('w', 1, 'd0'); a.br('bra', 'q_l2')
    a.label('q_e'); a.move('b', 'd2', SNAPN)
    a.movem_pop(0b00000111, 0b00000011)


def code(org):
    a = Asm(org)
    QA_FULL = QA_SNAP or QA_NOREORDER            # QA builds keep bit 7 until the flush so the snapshot can see it
    # ---------------- SCAN (interrupts masked by the caller), v2 2026-12-14:
    # 1. bodies the game wrote over the gore block (list grew into it) win: GD shrinks to 80 - CNT;
    # 2. list[scanpos..count): unmarked entries stay (closed up; a moved entry gets link = new index + 1, as the
    #    game writes it), marked ones go to the side buffer (bit 7 cleared in release builds);
    # 3. SPILL: side-buffer entries go to the top of the list RAM, slot 79 - GD, while that slot is past the bodies
    #    (no room: dropped, as v1 dropped them at the append). The gore block is one chain 79 -> 78 -> ... -> 80-GD
    #    (link 0 at its tail), so gore keeps the order it was drawn in and the vblank flush has nothing to copy.
    # Cost scales with the entries added since the last scan only, and all of it runs in game time.
    a.label('scan')
    a.movem_push(0b00011111, 0b00000111)         # d0-d4 / a0-a2
    a.moveq(0, 'd0'); a.move('b', CNT, 'd0')
    a.moveq(0, 'd4'); a.move('b', GD, 'd4')
    a.cmpi('w', 80, 'd4'); a.br('bls', 's_g0'); a.moveq(0, 'd4'); a.label('s_g0')
    a.moveq(80, 'd1'); a.sub('w', 'd4', 'd1'); a.cmp('w', 'd1', 'd0'); a.br('bls', 's_g1')
    a.moveq(80, 'd4'); a.sub('w', 'd0', 'd4'); a.br('bcc', 's_g1'); a.moveq(0, 'd4'); a.label('s_g1')
    a.moveq(0, 'd1'); a.move('b', SCANPOS, 'd1')
    a.moveq(0, 'd2'); a.move('b', DEFCNT, 'd2')
    a.cmpi('w', MAXDEF, 'd2'); a.br('bls', 's_ok1'); a.moveq(0, 'd2'); a.label('s_ok1')
    a.cmp('w', 'd0', 'd1'); a.br('bls', 's_ok2'); a.moveq(0, 'd1'); a.moveq(0, 'd2'); a.label('s_ok2')
    if QA_NOREORDER:                              # QA: v1.0 order, nothing moved (kick sprites still spill)
        a.move('w', 'd0', 'd3')
    else:
        a.move('w', 'd1', 'd3'); a.shift('lsl', 'w', 3, 'd3'); a.lea(SAT, 'a0'); a.adda('w', 'd3', 'a0'); a.move('l', 'a0', 'a1')
        a.move('w', 'd2', 'd3'); a.shift('lsl', 'w', 3, 'd3'); a.lea(DEF, 'a2'); a.adda('w', 'd3', 'a2')
        a.move('w', 'd1', 'd3')                  # d3 = write index
        a.label('s_loop')
        a.cmp('w', 'd0', 'd1'); a.br('bcc', 's_done')
        a.btst(7, '2(a0)'); a.br('beq', 's_keep')
        a.cmpi('w', MAXDEF, 'd2'); a.br('bcc', 's_drop')
        a.move('l', '(a0)+', '(a2)+'); a.move('l', '(a0)+', '(a2)+')
        if not QA_FULL:
            a.andi('b', 15, '-6(a2)')
        a.addq('w', 1, 'd2'); a.br('bra', 's_next')
        a.label('s_drop'); a.addq('l', 8, 'a0'); a.br('bra', 's_next')
        a.label('s_keep')
        a.cmpa('l', 'a0', 'a1'); a.br('beq', 's_same')
        a.move('l', '(a0)+', '(a1)+'); a.move('l', '(a0)+', '(a1)+'); a.addq('w', 1, 'd3'); a.move('b', 'd3', '-5(a1)')
        a.br('bra', 's_next')
        a.label('s_same'); a.addq('l', 8, 'a0'); a.addq('l', 8, 'a1'); a.addq('w', 1, 'd3')
        a.label('s_next'); a.addq('w', 1, 'd1'); a.br('bra', 's_loop')
        a.label('s_done')
    a.move('b', 'd3', CNT); a.move('b', 'd3', SCANPOS)
    # spill d2 side-buffer entries (from the start of DEF) into the gore block
    a.tst('w', 'd2'); a.br('beq', 'p_done')
    a.lea(DEF, 'a2')
    a.label('p_loop')
    a.moveq(79, 'd1'); a.sub('w', 'd4', 'd1')    # slot = 79 - GD
    a.cmp('w', 'd3', 'd1'); a.br('bcs', 'p_done')   # slot below the bodies' end: no room, the rest is dropped
    a.move('w', 'd1', 'd0'); a.shift('lsl', 'w', 3, 'd0'); a.lea(SAT, 'a0'); a.adda('w', 'd0', 'a0')
    a.move('l', '(a2)+', '(a0)+'); a.move('l', '(a2)+', '(a0)+')
    a.clr('b', '-5(a0)')                          # new tail: link 0
    a.tst('w', 'd4'); a.br('beq', 'p_first')
    a.move('b', 'd1', '3(a0)')                    # the old tail (slot + 1) now links to it
    a.label('p_first')
    a.addq('w', 1, 'd4'); a.subq('w', 1, 'd2'); a.br('bne', 'p_loop')
    a.label('p_done')
    a.clr('b', DEFCNT); a.move('b', 'd4', GD)
    a.movem_pop(0b00011111, 0b00000111)
    a.rts()
    # ---------------- draw-call exits: scan in game time only. The game also draws from its vblank handler
    # (interrupt level 6); those calls skip (the flush scans what they added). Interrupts are masked during the
    # scan so the vblank flush never runs in the middle of one. The first game-time call of each list also runs
    # HOOK (stains: kicked bones in flight), so that work is out of vblank as well.
    a.label('scan_m')
    a.raw(bytes.fromhex('40E7'))                 # move.w sr,-(a7)
    a.move('w', 'd0', '-(a7)')
    a.move('w', '2(a7)', 'd0'); a.andi('w', 0x0700, 'd0')
    if QA_TAIL:   # QA only: $FF09FA += calls, $FF09FC += calls skipped (level >= 4), $FF09FE = last skipped SR level
        a.addq('w', 1, 0xFF09FA); a.cmpi('w', 0x0600, 'd0'); a.br('bcs', 'm_qa'); a.addq('w', 1, 0xFF09FC); a.move('w', 'd0', 0xFF09FE); a.label('m_qa')
    a.cmpi('w', 0x0600, 'd0'); a.br('bcc', 'm_skip')
    a.raw(bytes.fromhex('007C0700'))             # ori #$0700,sr
    a.tst('b', KSF); a.br('bne', 'm_k'); a.move('b', '#1', KSF); a.br('bsr', 'hook'); a.label('m_k')
    a.br('bsr', 'scan')
    a.label('m_skip')
    a.move('w', '(a7)+', 'd0')
    a.raw(bytes.fromhex('46DF'))                 # move.w (a7)+,sr
    a.rts()
    a.label('draw_x'); a.br('bsr', 'scan_m'); a.raw(ORIG[H_DRAW])
    a.label('emit_x'); a.br('bsr', 'scan_m'); a.raw(ORIG[H_EMIT])
    # ---------------- flush (vblank): scan the few entries the vblank handler drew; no gore -> the game's own
    # flush, unchanged. With gore: same DMA budget test as the game, last body links to slot 79, gore tail link 0,
    # then two DMAs (bodies, gore block). Nothing is copied here.
    a.label('hook')                              # stains.py (kicked bones in flight) puts a jmp here; rts without it
    a.rts(); a.nop(); a.nop()
    a.label('flush')
    a.tst('b', CNT)                              # the game's list is empty (e.g. after its own reset at a screen set-up):
    a.br('bne', 'f_have')                        # forget the gore, add nothing, the game's flush returns 0 as before
    a.label('f_none')
    a.clr('b', SCANPOS); a.clr('b', DEFCNT); a.clr('b', GD); a.clr('b', KSF)
    a.jmp(FLUSH_EMPTY)
    a.label('f_have')
    if QA_TAIL:
        a.move('w', 'd0', '-(a7)'); a.moveq(0, 'd0'); a.move('b', CNT, 'd0'); a.raw(bytes.fromhex('903900FF0500'))   # sub.b SCANPOS,d0
        a.raw(bytes.fromhex('D17900FF09F4')); a.addq('w', 1, 0xFF09F6); a.moveq(0, 'd0'); a.move('b', GD, 'd0'); a.raw(bytes.fromhex('D17900FF09F8')); a.move('w', '(a7)+', 'd0')
    a.raw(bytes.fromhex('40E7'))                 # move.w sr,-(a7)   (also called in game time, from $D239E)
    a.raw(bytes.fromhex('007C0700'))             # ori #$0700,sr
    a.tst('b', KSF); a.br('bne', 'f_k'); a.br('bsr', 'hook'); a.label('f_k')   # a list with no game-time draw
    a.br('bsr', 'scan')
    a.raw(bytes.fromhex('46DF'))                 # move.w (a7)+,sr
    if QA_SNAP:
        snap(a)
    if QA_FULL:                                  # QA builds: clear the marks in both blocks now
        a.movem_push(0b00000011, 0b00000001)
        a.lea(SAT, 'a0'); a.moveq(0, 'd0'); a.move('b', CNT, 'd0')
        a.label('f_c1'); a.tst('w', 'd0'); a.br('beq', 'f_c2'); a.andi('b', 15, '2(a0)'); a.addq('l', 8, 'a0'); a.subq('w', 1, 'd0'); a.br('bra', 'f_c1')
        a.label('f_c2'); a.lea(SAT + 8 * 79, 'a0'); a.moveq(0, 'd0'); a.move('b', GD, 'd0')
        a.label('f_c3'); a.tst('w', 'd0'); a.br('beq', 'f_c4'); a.andi('b', 15, '2(a0)'); a.raw(bytes.fromhex('41E8FFF8')); a.subq('w', 1, 'd0'); a.br('bra', 'f_c3')
        a.label('f_c4')
        a.movem_pop(0b00000011, 0b00000001)
    a.tst('b', GD); a.br('bne', 'f_gore')
    a.tst('b', CNT); a.br('beq', 'f_none')       # every entry was gore and none had room
    a.clr('b', SCANPOS); a.clr('b', DEFCNT); a.clr('b', KSF)
    a.jmp(FLUSH_GO)                              # the game's flush: link 0 on the last entry, budget test, DMA, count 0
    a.label('f_gore')
    a.movem_push(0b00001111, 0b00000001)         # d0-d3 / a0
    a.moveq(0, 'd0'); a.move('b', CNT, 'd0')     # bodies (may be 0)
    a.moveq(0, 'd1'); a.move('b', GD, 'd1')
    a.move('w', 'd0', 'd2'); a.add('w', 'd1', 'd2'); a.shift('lsl', 'w', 2, 'd2')   # words for both DMAs
    a.move('w', BUDGET, 'd3'); a.cmp('w', 'd2', 'd3'); a.br('ble', 'f_skip')        # as the game: budget <= need -> not now
    a.sub('w', 'd2', 'd3'); a.move('w', 'd3', BUDGET)
    a.tst('w', 'd0'); a.br('beq', 'f_nob')
    a.lea(SAT, 'a0'); a.move('w', 'd0', 'd2'); a.shift('lsl', 'w', 3, 'd2'); a.adda('w', 'd2', 'a0')
    a.move('b', '#79', '-5(a0)')                 # last body -> head of the gore chain
    a.move('w', 'd0', 'd3'); a.shift('lsl', 'w', 2, 'd3')
    a.move('w', 'd3', '-(a7)'); a.move('l', '#%d' % SAT_LONG, '-(a7)'); a.move('w', VRAM_SAT, '-(a7)')
    a.jsr(DMA); a.addq('l', 8, 'a7')
    a.label('f_nob')
    a.moveq(80, 'd2'); a.sub('w', 'd1', 'd2'); a.shift('lsl', 'w', 3, 'd2')   # byte offset of the gore block
    a.lea(SAT, 'a0'); a.adda('w', 'd2', 'a0')
    a.clr('b', '3(a0)')                          # its tail (lowest slot) ends the chain
    a.move('w', 'd1', 'd3'); a.shift('lsl', 'w', 2, 'd3')
    a.move('w', 'd3', '-(a7)'); a.move('l', 'a0', '-(a7)'); a.move('w', VRAM_SAT, 'd3'); a.add('w', 'd2', 'd3'); a.move('w', 'd3', '-(a7)')
    a.jsr(DMA); a.addq('l', 8, 'a7')
    a.clr('b', CNT); a.clr('b', SCANPOS); a.clr('b', DEFCNT); a.clr('b', GD); a.clr('b', KSF)
    a.movem_pop(0b00001111, 0b00000001)
    a.jmp(FLUSH_EMPTY)                           # d0 = count = 0: done
    a.label('f_skip')                            # not enough DMA budget this vblank: keep everything, the game retries
    a.tst('w', 'd0'); a.br('bne', 'f_sk2'); a.clr('b', GD)   # (a gore-only list is dropped instead)
    a.label('f_sk2')
    a.movem_pop(0b00001111, 0b00000001)
    a.jmp(FLUSH_EMPTY)                           # d0 = count, as the game's own skip returns
    # ---------------- the game's list resets also empty the side buffer and the gore block
    a.label('rst1')
    a.moveq(0, 'd0'); a.move('b', 'd0', CNT); a.clr('b', SCANPOS); a.clr('b', DEFCNT); a.clr('b', GD); a.clr('b', KSF); a.rts()
    a.label('rst2')
    a.move('b', 'd0', CNT); a.move('w', 'd0', 0xFFFFFF74); a.clr('b', SCANPOS); a.clr('b', DEFCNT); a.clr('b', GD); a.clr('b', KSF); a.rts()
    return a


def mark_group(orig, b, ofr, nfr_tab, cur_pc, nfr):
    """Set GORE on every piece listed past the clean frame's count; returns (marked, conflicts)."""
    U16 = lambda x, o: struct.unpack_from('>H', x, o)[0]
    body, gore = set(), set()
    for fi in range(nfr):
        s, n = U16(b, nfr_tab + 4 * fi), U16(b, nfr_tab + 4 * fi + 2)
        on = U16(orig, ofr + 4 * fi + 2)
        for j in range(n):
            (body if j < on else gore).add(s + j)
    both = gore & body
    for i in sorted(gore - body):
        b[cur_pc + 6 * i] |= GORE
    return len(gore - body), len(both)


def apply(b, org):
    for h, o in ORIG.items():
        assert bytes(b[h:h + len(o)]) == o, ('sprord hook site changed', hex(h))
    for h, (o, n) in MASKS.items():
        assert bytes(b[h:h + 4]) == o, ('sprord mask site changed', hex(h))
        b[h:h + 4] = n
    a = code(org); blob = a.bytes()
    assert bytes(b[org:org + len(blob)]) == b'\xff' * len(blob), 'sprord area not free'
    b[org:org + len(blob)] = blob
    lst = listing(blob, org)
    J = lambda t: bytes.fromhex('4EF9') + struct.pack('>I', t)
    b[H_DRAW:H_DRAW + 6] = J(a.labels['draw_x'])
    b[H_EMIT:H_EMIT + 8] = J(a.labels['emit_x']) + bytes.fromhex('4E71')
    b[H_FLUSH:H_FLUSH + 6] = J(a.labels['flush'])
    JS = lambda t: bytes.fromhex('4EB9') + struct.pack('>I', t)
    b[H_RST1:H_RST1 + 6] = JS(a.labels['rst1'])
    b[H_RST2:H_RST2 + 10] = JS(a.labels['rst2']) + bytes.fromhex('4E714E71')
    return {'org': hex(org), 'end': hex(org + len(blob)), 'labels': {k: hex(v) for k, v in a.labels.items() if not k.startswith(('s_', 'f_', 'q_', 'm_'))},
            'hooks': {hex(H_DRAW): 'draw_x', hex(H_EMIT): 'emit_x', hex(H_FLUSH): 'flush', hex(H_RST1): 'rst1', hex(H_RST2): 'rst2'}, 'ram': [hex(SCANPOS), hex(DEF + 8 * MAXDEF - 1)], 'size_masks': [hex(h) for h in MASKS],
            'listing_lines': len(lst)}
