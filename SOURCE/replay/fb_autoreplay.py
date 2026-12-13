#!/usr/bin/env python3
"""Football automatic death replay (opt-in, build_v11.py --replay).

When a player or the ref dies during a recorded play, the game's own instant
replay ($16D8) runs by itself once recording stops after the whistle:
slowed down, starting a little before the death and ending a little after.
The pad cannot move the camera or step the replay; pressing a button (after
releasing everything held when the replay started) skips it.  Afterwards
the game continues exactly as after a manual pause-menu replay.

Hooks (all checked byte-for-byte against the clean ROM):
  * $BAA32, $D0AC8, $D324A  jsr $1248 (recording start) -> jsr REC_START
      (clear pending death, snapshot the actor states)
  * $D8FA4  jsr $1302 (record one replay step)          -> jsr REC_HOOK
      (after the step: first actor newly in death state 17 -> pending, index)
  * $D7F02  jsr $DD17C (in-play pause check)            -> jsr AUTO_CHECK
      (pending death, recording stopped, not paused, not demo: run replay)
  * $182E   pad read inside the replay loop (14 bytes)  -> jsr PAD_HOOK; 4x nop
      (auto mode: B step every SLOW frames, START at the end or on a press;
       on leaving, the display is switched off first, the game's own way as in $C6D6E)
  * $19C4   jsr $D8462 (one main frame) in the START exit -> jsr EXIT_FRAME
      (auto mode: the frame ends with the game's display-on at $D911C; switched off again)
  * $1A22   jsr $C6D58 (display on) in the START exit    -> jsr DISPON_HOOK
      (auto mode: skipped, so the screen stays blank; manual replay: unchanged)
Leaving the auto replay (2026-12-12): the exit $199A restores the camera and the field
but not the sprite list, so with the display on the last replay sprites (bodies, pools,
gibs) showed over the restored field until the live game rebuilt its sprites, 2 frames
after the return at full brightness plus the frames of the exit's own fade (clean game:
the same happens when leaving the manual replay with START).  Now the display is off
from the moment the auto replay decides to leave until the return; the in-play loop that
called it turns it back on through its own main frame ($D8462 ends with jsr $C6D58 at
$D911C; the loop repeats it at $D7F46) once the first live frame has built the live
sprites, so the next picture is live play.
RAM (unused in four full soaks, qa/autoreplay/ramor): $FFF3A0..$FFF3B6.
"""
import struct
from asm68k import Asm, listing

V = 0xFFF3A0
AUTO, PEND, DIDX, ENDX, ARM, OLDC3 = (V + i for i in range(6))
PREV = V + 6                      # 17 bytes: last seen state per actor
NACT = 17                         # actor slots $F504 + $80*i scanned by the game's own loops ($CD3C2)
ACT = 0xFFFFF504
E6C2, E6C3, E6C4 = 0xFFFFE6C2, 0xFFFFE6C3, 0xFFFFE6C4
F4F7, F4F8, F4E4, F4F3, DEMO = 0xFFFFF4F7, 0xFFFFF4F8, 0xFFFFF4E4, 0xFFFFF4F3, 0xFFFF6E26
E6B6, FDA2, VDP_CTRL = 0xFFFFE6B6, 0xFFFFFDA2, 0xC00004   # vblank-pending flag, display flag (vblank $C6468), VDP control
DISPON = 0xC6D58                  # game's display-on: wait $E6B6 = 0, $FDA2 = 1 (vblank writes $8174)
MAINFRAME = 0xD8462               # game's main frame (takes one long argument; ends with jsr $C6D58)
DEATH_STATE = 17
REC_START_SITES = (0xBAA32, 0xD0AC8, 0xD324A)
HOOKS = {0xD8FA4: '4eb900001302', 0xD7F02: '4eb9000dd17c', 0x182E: '42431638f4f742401038f4f88640', 0x1A22: '4eb9000c6d58', 0x19C4: '4eb9000d8462',
         **{a: '4eb900001248' for a in REC_START_SITES}}


def code(org, slow, before, after):
    a = Asm(org); ent = {}

    ent['rec_start'] = a.here()
    a.jsr(0x1248)
    a.clr('b', PEND); a.clr('b', AUTO)
    a.lea(ACT, 'a0'); a.lea(PREV, 'a1'); a.moveq(NACT - 1, 'd0')
    a.label('rs_loop')
    a.move('b', '(a0)', '(a1)+'); a.lea('$80(a0)', 'a0'); a.dbra('d0', 'rs_loop')
    a.rts()

    ent['rec_hook'] = a.here()
    a.jsr(0x1302)
    a.cmpi('b', 1, E6C4); a.br('bne', 'rh_done')
    a.lea(ACT, 'a0'); a.lea(PREV, 'a1'); a.moveq(NACT - 1, 'd0')
    a.label('rh_loop')
    a.move('b', '(a0)', 'd1'); a.cmp('b', '(a1)', 'd1'); a.br('beq', 'rh_next')
    a.move('b', 'd1', '(a1)')
    a.cmpi('b', DEATH_STATE, 'd1'); a.br('bne', 'rh_next')
    a.tst('b', PEND); a.br('bne', 'rh_next')
    a.move('b', '#1', PEND)
    a.move('b', E6C2, 'd1'); a.subq('b', 1, 'd1'); a.move('b', 'd1', DIDX)
    a.label('rh_next')
    a.addq('l', 1, 'a1'); a.lea('$80(a0)', 'a0'); a.dbra('d0', 'rh_loop')
    a.label('rh_done')
    a.rts()

    ent['auto_check'] = a.here()
    a.tst('b', PEND); a.br('beq', 'ac_out')
    a.tst('b', E6C4); a.br('bne', 'ac_out')            # still recording: wait
    a.tst('b', F4F3); a.br('bne', 'ac_out')            # paused: wait
    a.tst('b', DEMO); a.br('bne', 'ac_drop')           # attract demo: no auto replay
    # offsets from the oldest step: len = w - old, dd = death - old (mod 256)
    a.moveq(0, 'd0'); a.move('b', E6C2, 'd0')
    a.moveq(0, 'd1'); a.move('b', E6C3, 'd1')
    a.moveq(0, 'd2'); a.move('b', DIDX, 'd2')
    a.sub('b', 'd1', 'd0'); a.sub('b', 'd1', 'd2')
    a.andi('w', 0xFF, 'd0'); a.andi('w', 0xFF, 'd2')
    a.cmp('w', 'd0', 'd2'); a.br('bcc', 'ac_drop')     # death step no longer in the buffer
    a.move('b', E6C3, OLDC3)
    # end = old + min(dd + after, len - 1)
    a.move('w', 'd2', 'd1'); a.add('w', '#%d' % after, 'd1')
    a.subq('w', 1, 'd0'); a.cmp('w', 'd0', 'd1'); a.br('bls', 'ac_end_ok'); a.move('w', 'd0', 'd1')
    a.label('ac_end_ok')
    a.add('b', OLDC3, 'd1'); a.move('b', 'd1', ENDX)
    # start = old + max(dd - before, 0)
    a.cmp('w', '#%d' % before, 'd2'); a.br('bcs', 'ac_start_old')
    a.sub('b', '#%d' % before, 'd2'); a.add('b', OLDC3, 'd2'); a.move('b', 'd2', E6C3)
    a.label('ac_start_old')
    a.clr('b', ARM); a.clr('b', PEND); a.move('b', '#1', AUTO)
    a.move('w', '#0', '-(a7)'); a.jsr(0x16D8); a.addq('l', 2, 'a7')
    a.clr('b', AUTO); a.move('b', OLDC3, E6C3)
    a.label('ac_out')
    a.jmp(0xDD17C)
    a.label('ac_drop')
    a.clr('b', PEND); a.jmp(0xDD17C)

    ent['pad_hook'] = a.here()
    a.clr('w', 'd3'); a.move('b', F4F7, 'd3'); a.clr('w', 'd0'); a.move('b', F4F8, 'd0'); a.or_('w', 'd0', 'd3')
    a.tst('b', AUTO); a.br('beq', 'ph_ret')
    a.tst('b', ARM); a.br('bne', 'ph_armed')
    a.tst('w', 'd3'); a.br('bne', 'ph_hold')
    a.move('b', '#1', ARM); a.br('bra', 'ph_hold')
    a.label('ph_armed')
    a.andi('w', 0xF0, 'd3'); a.br('bne', 'ph_skip')    # any of A/B/C/START pressed: skip
    a.label('ph_hold')
    a.cmp('b', ENDX, 'd7'); a.br('beq', 'ph_skip')     # last step shown: leave
    a.label('ph_wait')
    a.cmpi('l', slow, F4E4); a.br('blt', 'ph_wait')
    a.move('w', '#$10', 'd3'); a.rts()                 # the replay's own B = one step forward
    a.label('ph_skip')
    a.br('bsr', 'blank')                               # screen off before the exit runs
    a.move('w', '#$80', 'd3')                          # the replay's own START = exit and restore
    a.label('ph_ret')
    a.rts()

    # display off (as $C6D6E does, without its palette clear): $FDA2 = 0, wait until the vblank has
    # done its pending work, VDP reg 1 = $34 (the vblank's $C6468 then keeps $FDA3 in step)
    a.label('blank')
    a.clr('b', FDA2)
    a.label('bl_vb')
    a.tst('b', E6B6); a.br('bne', 'bl_vb')
    a.move('w', '#$8134', VDP_CTRL)
    a.rts()

    ent['exit_frame'] = a.here()                       # replaces jsr $D8462 at $19C4 (exit path only)
    a.tst('b', AUTO); a.br('bne', 'ef_auto')
    a.jmp(MAINFRAME)
    a.label('ef_auto')
    a.move('l', '4(a7)', '-(a7)'); a.jsr(MAINFRAME); a.addq('l', 4, 'a7')   # same argument
    a.br('bra', 'blank')                               # its display-on at $D911C undone at once

    ent['dispon_hook'] = a.here()                      # replaces jsr $C6D58 at $1A22 (exit path only)
    a.tst('b', AUTO); a.br('bne', 'dh_auto')
    a.jmp(DISPON)
    a.label('dh_auto')
    a.rts()                                            # auto: stay blank; the in-play loop turns it on
    return a.bytes(), ent


def apply(b, base, slow=6, before=20, after=30):
    for at, hx in HOOKS.items():
        assert bytes(b[at:at + len(hx) // 2]).hex() == hx, hex(at)
    blob, ent = code(base, slow, before, after)
    assert b[base:base + len(blob)] == b'\xff' * len(blob)
    b[base:base + len(blob)] = blob
    J = lambda t: b'\x4e\xb9' + struct.pack('>I', t)
    for at in REC_START_SITES:
        b[at:at + 6] = J(ent['rec_start'])
    b[0xD8FA4:0xD8FAA] = J(ent['rec_hook'])
    b[0xD7F02:0xD7F08] = J(ent['auto_check'])
    b[0x182E:0x183C] = J(ent['pad_hook']) + b'\x4e\x71' * 4
    b[0x1A22:0x1A28] = J(ent['dispon_hook'])
    b[0x19C4:0x19CA] = J(ent['exit_frame'])
    return base + len(blob), {k: hex(v) for k, v in ent.items()} | {'slow_frames_per_step': slow, 'steps_before': before,
                                                                   'steps_after': after, 'ram': hex(V)}


if __name__ == '__main__':
    blob, ent = code(0x3D0000, 12, 10, 20)
    print(ent); print('\n'.join(listing(blob, 0x3D0000)))
