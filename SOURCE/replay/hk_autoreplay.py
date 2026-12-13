#!/usr/bin/env python3
"""Hockey automatic death replay (opt-in, build_v11.py --replay).

Hockey records live play continuously into a 32 KiB stream at $FF0000
(struct $C2BE; $C2CE = frames held; each frame header carries its own
duration). When a player dies, a short while later the live-play pause
check is answered as if A - REPLAY had been chosen, so the game's own
replay ($9DD0, via top-level state 7 at $FBFA) runs and then returns to
live play exactly as after a manual replay. In auto mode the replay skips
(invisibly, before its fade-in) to a little before the death, plays at half
speed, holds briefly on the last frame and exits by itself. The pad cannot
step, rewind or play it; a button press (after releasing everything held
when it began) skips it. To keep matches moving, a death within COOL recorded
frames (630, about 45 s of live play) of the last auto replay is not replayed.

Hooks (all checked byte-for-byte against the clean ROM):
  * $9D92  jsr $1450c; addq.w #1,$c2ce (record one frame)  -> jsr HK_REC; nop; nop
      (+ running frame total; first player newly in death state 18 -> pending)
  * $FCC0  jsr $48FC (live-play pause check)               -> jsr HK_CHK
      (pending death old enough, not demo: return 2 = "A - REPLAY")
  * $9E2E  bsr $9FEA; bsr $9F82 (first replay frame)        -> jsr HK_OPEN; nop
      (auto: backdrop colour black before that first, slow frame is built)
  * $9E36  display on (14 bytes)                           -> jsr HK_PRE; 4x nop
      (auto: skip to a little before the death while the screen is still off)
  * $9E44  move.w #1,-$a(a6) (replay frame index)          -> jsr HK_FF (= frames skipped)
  * $9E7E  pad read in the replay loop (12 bytes)          -> jsr HK_PAD; 3x nop

Lead-in (2026-12-12; was ~1-3.5 s of plain ice colour): while the display is off the screen shows the
backdrop, CRAM colour 0 (VDP reg 7 = $00), which the replay's palette fade-in turns from black to the ice
colour.  In auto mode HK_OPEN now makes colour 0 black before the replay builds its first frame (start,
target and current word of fade entry 0 = 0, upload flag $DB24 set) and HK_PRE puts it back before the
display goes on: if the replay's fade-in is still running, only the target goes back (entry 0 keeps its own
step and progress, so it fades in with the other colours as before); if it is done, start/target/colour go
back and HK_PRE waits for the vblank upload.  The skip itself is also faster: a skipped
frame draws nothing, so the piece list is marked full ($E524 = $50, the limit checked at $1572E) right after
its reset ($1568E) and every piece add returns at once; that halves the lead-in (k00: 208 -> ~96 frames)
and the replay that follows is the same picture for picture (qa/pol_replay).
Leaving the replay: unchanged.  The replay's own START exit ($9F5E) and state 7 ($FC2C: fade all colours
to black, wait, display off) already end on a black screen, and live play fades in from black.
"""
import struct
from asm68k import Asm, listing

TEAMS = (0xFFFFB46E, 0xFFFFB918)      # 6 player records each, stride $76, state +$70
DEATH_STATE = 18
COUNT, PADS, DEMO = 0xFFFFC2CE, 0xFFFFCA5A, 0xFFFFCA1C
FADE0, PAL0, PALUP = 0xFFFFD924, 0xFFFFD8A4, 0xFFFFDB24   # fade entry 0 (+0 start, +2 target, +4 progress, +6 step; 0 = idle,
                                                           # vblank task $149F6), colour 0, CRAM upload flag (vblank task $14AD4)
PIECES, PIECE_MAX = 0xFFFFE524, 0x50                       # piece count ($1568E sets 1; $1572E: add skipped at $50)
SR_PUSH, MASK_INT, SR_POP = bytes.fromhex('40e7'), bytes.fromhex('007c0700'), bytes.fromhex('46df')  # move sr,-(a7); ori #$700,sr; move (a7)+,sr
ST_PALUP = bytes.fromhex('50f8db24')                       # st.b $db24.w
HOOKS = {0x9D92: '4eb90001450c5278c2ce', 0xFCC0: '4eb9000048fc', 0x9E44: '3d7c0001fff6', 0x9E36: '08f80006ca6733f8ca6600c00004',
         0x9E7E: '41f8ca5a302effec30300000', 0x9E2E: '610001ba6100014e'}


def ram(v):
    return dict(AUTO=v, PEND=v + 1, ARM=v + 2, TOTAL=v + 4, DEATHT=v + 6, START=v + 8, ACC=v + 10, HOLD=v + 12,
                PREV=v + 14, FFI=v + 26, LASTT=v + 28, LASTV=v + 30, BACK=v + 32, SKIP=v + 34)   # PREV: 12 bytes; BACK: saved colour 0;
    # SKIP: byte, set while the auto replay skips ahead with the display off (read by src/extreme/stains.py HK_SKIPF)


def code(org, v, before, after, maxage, hold, cool):
    R = ram(v); a = Asm(org); ent = {}

    ent['rec'] = a.here()
    a.jsr(0x1450C); a.addq('w', 1, COUNT)
    a.movem_push(0b0111, 0b0011)
    a.addq('w', 1, R['TOTAL'])
    a.lea(TEAMS[0], 'a0'); a.lea(R['PREV'], 'a1'); a.moveq(1, 'd2')
    a.label('team')
    a.moveq(5, 'd0')
    a.label('pl')
    a.move('b', '$70(a0)', 'd1'); a.cmp('b', '(a1)', 'd1'); a.br('beq', 'next')
    a.move('b', 'd1', '(a1)')
    a.cmpi('b', DEATH_STATE, 'd1'); a.br('bne', 'next')
    a.tst('b', R['PEND']); a.br('bne', 'next')
    a.tst('b', R['LASTV']); a.br('beq', 'take')              # no auto replay yet this power-on
    a.move('w', R['TOTAL'], 'd1'); a.sub('w', R['LASTT'], 'd1')
    a.cmp('w', '#%d' % cool, 'd1'); a.br('bcs', 'next')      # cooldown: too soon after the last one
    a.label('take')
    a.move('b', '#1', R['PEND']); a.move('w', R['TOTAL'], R['DEATHT'])
    a.label('next')
    a.addq('l', 1, 'a1'); a.lea('$76(a0)', 'a0'); a.dbra('d0', 'pl')
    a.lea(TEAMS[1], 'a0'); a.dbra('d2', 'team')
    a.movem_pop(0b0111, 0b0011)
    a.rts()

    ent['chk'] = a.here()
    a.clr('b', R['AUTO'])
    a.tst('b', R['PEND']); a.br('beq', 'go')
    a.tst('w', DEMO); a.br('bne', 'drop')                 # attract demo: never
    a.move('w', R['TOTAL'], 'd0'); a.sub('w', R['DEATHT'], 'd0')      # frames recorded since the death
    a.cmp('w', '#%d' % after, 'd0'); a.br('bcs', 'go')       # not yet: let the death play out live
    a.cmp('w', '#%d' % maxage, 'd0'); a.br('bhi', 'drop')    # too old (play stopped meanwhile)
    a.move('w', COUNT, 'd1'); a.sub('w', 'd0', 'd1'); a.br('ble', 'drop')   # death frame left the buffer
    a.sub('w', '#%d' % before, 'd1'); a.br('bgt', 'st_ok'); a.moveq(1, 'd1')
    a.label('st_ok')
    a.move('w', 'd1', R['START'])
    a.clr('b', R['PEND']); a.clr('b', R['ARM']); a.clr('w', R['ACC']); a.move('w', '#%d' % hold, R['HOLD'])
    a.move('b', '#1', R['AUTO'])
    a.move('w', R['TOTAL'], R['LASTT']); a.move('b', '#1', R['LASTV'])
    a.moveq(2, 'd0'); a.rts()                                # = pause menu answered "A - REPLAY"
    a.label('drop')
    a.clr('b', R['PEND'])
    a.label('go')
    a.jmp(0x48FC)

    # before the replay turns the display on ($9E36): skip ahead with the screen blank.
    # Skipped records still queue tile uploads that wait for vblank (~1 frame each).
    ent['open'] = a.here()                                   # replaces bsr $9FEA; bsr $9F82 at $9E2E
    a.tst('b', R['AUTO']); a.br('beq', 'op_draw')
    # backdrop (colour 0) black while the display is off: fade entry 0 from black to black
    # (interrupts masked like the game's own $1498C: the fade and upload run as vblank tasks)
    a.raw(SR_PUSH + MASK_INT)
    a.move('w', FADE0 + 2, R['BACK'])
    a.clr('w', FADE0); a.clr('w', FADE0 + 2); a.clr('w', PAL0); a.raw(ST_PALUP)
    a.raw(SR_POP)
    a.label('op_draw')
    a.jsr(0x9FEA); a.jsr(0x9F82)
    a.rts()

    ent['pre'] = a.here()
    a.move('w', '#1', R['FFI'])
    a.tst('b', R['AUTO']); a.br('beq', 'pre_on')
    a.move('b', '#1', R['SKIP'])                                 # stains: no stain cells while skipping (src/extreme/stains.py)
    a.label('ff_loop')
    a.move('w', R['FFI'], 'd0'); a.addq('w', 1, 'd0'); a.cmp('w', R['START'], 'd0'); a.br('bcc', 'ff_last')
    a.jsr(0x9FEA); a.br('bsr', 'ff_frame'); a.addq('w', 1, R['FFI']); a.br('bra', 'ff_loop')
    a.label('ff_last')                                       # last skipped frame drawn in full: the replay opens on it
    a.clr('b', R['SKIP'])                                        # (stains draw every shown splat once in this frame)
    a.move('w', R['FFI'], 'd0'); a.cmp('w', R['START'], 'd0'); a.br('bcc', 'pre_back')
    a.jsr(0x9FEA); a.jsr(0x9F82); a.addq('w', 1, R['FFI'])
    a.label('pre_back')                                      # colour 0 back
    a.clr('b', R['SKIP'])
    a.raw(SR_PUSH + MASK_INT)
    a.tst('w', FADE0 + 6); a.br('beq', 'pb_still')
    a.move('w', R['BACK'], FADE0 + 2)                        # its fade-in still running: it goes on from black
    a.raw(SR_POP); a.br('bra', 'pre_on')                     # to the real colour in step with the others
    a.label('pb_still')
    a.move('w', R['BACK'], FADE0); a.move('w', R['BACK'], FADE0 + 2); a.move('w', R['BACK'], PAL0); a.raw(ST_PALUP)
    a.raw(SR_POP)
    a.label('pre_up')                                        # fade done: wait for the vblank upload
    a.tst('w', PALUP); a.br('bne', 'pre_up')
    a.label('pre_on')
    a.raw(bytes.fromhex('08f80006ca67'))                     # bset #6,$ca67.w   (replaced: display on)
    a.raw(bytes.fromhex('33f8ca6600c00004'))                 # move.w $ca66.w,$c00004.l
    a.rts()

    ent['ff'] = a.here()                                     # replay frame index = frames already skipped
    a.move('w', '#1', '-$a(a6)')
    a.tst('b', R['AUTO']); a.br('beq', 'ff_ret')
    a.move('w', R['FFI'], '-$a(a6)')
    a.label('ff_ret')
    a.rts()
    # one replay frame without drawing: $9F82 minus its sprite build / DMA wait / text
    # ($157B0, $14F6C, $14FAE, $148A8 = wait for the vblank DMA queue, $A04A)
    a.label('ff_frame')
    a.lea(0xFFFFC2BE, 'a5'); a.jsr(0x14548); a.jsr(0x1568E)
    a.move('w', '#%d' % PIECE_MAX, PIECES)                  # nothing is drawn here: piece list full, adds return
    a.lea(0xFFFFB0E8, 'a5'); a.jsr(0x5CE4)
    a.lea(0xFFFFB402, 'a5'); a.jsr(0x3B46)
    a.lea(0xFFFFB8AC, 'a5'); a.jsr(0x3B46)
    a.lea(0xFFFFC2BE, 'a5'); a.br('bra', 'ff_chk')
    a.label('ff_dec')
    a.jsr(0xA0FE)
    a.label('ff_chk')
    a.move('w', '-$e(a6)', 'd0'); a.cmp('w', '$c(a5)', 'd0'); a.br('bne', 'ff_dec')
    a.lea(0xFFFFC2BE, 'a5'); a.jsr(0x14548)
    a.rts()

    ent['pad'] = a.here()
    a.lea(PADS, 'a0'); a.move('w', '-$14(a6)', 'd0'); a.raw(bytes.fromhex('30300000'))   # move.w (a0,d0.w),d0
    a.tst('b', R['AUTO']); a.br('beq', 'pd_ret')
    a.move('w', PADS, 'd1'); a.or_('w', PADS + 2, 'd1')
    a.tst('b', R['ARM']); a.br('bne', 'pd_armed')
    a.tst('w', 'd1'); a.br('bne', 'pd_hold')
    a.move('b', '#1', R['ARM']); a.br('bra', 'pd_hold')
    a.label('pd_armed')
    a.andi('w', 0xF0, 'd1'); a.br('bne', 'pd_skip')          # A/B/C/START newly pressed: skip
    a.label('pd_hold')
    a.move('w', '-$a(a6)', 'd1'); a.cmp('w', COUNT, 'd1'); a.br('bcs', 'pd_play')
    a.subq('w', 1, R['HOLD']); a.br('ble', 'pd_skip')        # last frame shown: hold, then leave
    a.moveq(0, 'd0'); a.rts()
    a.label('pd_play')
    a.move('w', R['ACC'], 'd1'); a.add('w', '-$10(a6)', 'd1')   # half speed: pass on half the elapsed frames
    a.move('w', 'd1', 'd0'); a.raw(bytes.fromhex('E248'))     # lsr.w #1,d0
    a.move('w', 'd0', '-$10(a6)'); a.andi('w', 1, 'd1'); a.move('w', 'd1', R['ACC'])
    a.move('w', '#$20', 'd0'); a.rts()                       # the replay's own C = play
    a.label('pd_skip')
    a.move('w', '#$80', 'd0')                                # the replay's own START = exit
    a.label('pd_ret')
    a.rts()
    return a.bytes(), ent


def apply(b, base, v, before=15, after=25, maxage=240, hold=40, cool=630):
    assert (ram(v)['SKIP'] & 0xFFFFFF) == 0xFFF822, 'src/extreme/stains.py HK_SKIPF must match'
    for at, hx in HOOKS.items():
        assert bytes(b[at:at + len(hx) // 2]).hex() == hx, hex(at)
    blob, ent = code(base, v, before, after, maxage, hold, cool)
    assert b[base:base + len(blob)] == b'\xff' * len(blob)
    b[base:base + len(blob)] = blob
    J = lambda t: b'\x4e\xb9' + struct.pack('>I', t)
    b[0x9D92:0x9D9C] = J(ent['rec']) + b'\x4e\x71' * 2
    b[0xFCC0:0xFCC6] = J(ent['chk'])
    b[0x9E44:0x9E4A] = J(ent['ff'])
    b[0x9E36:0x9E44] = J(ent['pre']) + b'Nq' * 4
    b[0x9E2E:0x9E36] = J(ent['open']) + b'Nq'
    b[0x9E7E:0x9E8A] = J(ent['pad']) + b'\x4e\x71' * 3
    return base + len(blob), {k: hex(x) for k, x in ent.items()} | {'records_before': before, 'records_after': after,
                                                                    'max_age': maxage, 'hold_frames': hold, 'cooldown_records': cool, 'speed': 0.5, 'ram': hex(v)}


if __name__ == '__main__':
    import sys
    v = int(sys.argv[1], 16) if len(sys.argv) > 1 else 0xFFF000
    blob, ent = code(0x390000, v, 15, 25, 240, 40, 630)
    print(ent); print('\n'.join(listing(blob, 0x390000)))
