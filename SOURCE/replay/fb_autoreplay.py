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
      (pending death, recording stopped, not paused, not demo: run replay; after it returns,
       still blank, wait until the exit's palette fade-in is done: $E962-$E965 all 0)
  * $182E   pad read inside the replay loop (14 bytes)  -> jsr PAD_HOOK; 4x nop
      (auto mode: B step every SLOW frames, START at the end or on a press of A/B/C/START on
       either pad (the replay's own $F4F7 | $F4F8 plus the per-port bytes $F4E8 / $F4E9);
       on leaving, the display is switched off first: wait for $E6B6 = 0, $FDA2 = 0, then wait until
       the vblank handler $C6468 has written VDP reg 1 = $34 ($FDA3 = 0) at the start of a vblank,
       so the switch is never mid-frame)
  * $19C4   jsr $D8462 (one main frame) in the START exit -> jsr EXIT_FRAME
      (auto mode: the same call with HOLD set, so the frame's display-on at $D911C is left out;
       then the switch-off as above)
  * $1A22   jsr $C6D58 (display on) in the START exit    -> jsr DISPON_HOOK
      (auto mode: skipped, so the screen stays blank; manual replay: unchanged)
  * $D911C  jsr $C6D58 (display on at the end of the main frame $D8462) -> jsr DISPON_MAIN
      (skipped while HOLD is set: in the auto exit's own main frame and on the first live frame
       after an auto replay; otherwise unchanged)
  * $D7F46  jsr $C6D58 (in-play loop display on)         -> jsr DISPON_LOOP
      (that first live frame only: display on after its sprite DMA, applied at the start of the
       next vblank; otherwise unchanged)
Leaving the auto replay (2026-12-12): the exit $199A restores the camera and the field
but not the sprite list, so with the display on the last replay sprites (bodies, pools,
gibs) showed over the restored field until the live game rebuilt its sprites, 2 frames
after the return at full brightness plus the frames of the exit's own fade (clean game:
the same happens when leaving the manual replay with START).  Now the display is off
from the moment the auto replay decides to leave (switched at a vblank by the game's own handler,
so no torn frame) until the return and the end of the palette fade-in (2026-12-12 b: the first
live frames were grey/tinted while the fade still ran); the in-play loop that
called it turns it back on through its own main frame ($D8462 ends with jsr $C6D58 at
$D911C; the loop repeats it at $D7F46) once the first live frame has built the live
sprites, so the next picture is live play.
RAM (unused in four full soaks, qa/autoreplay/ramor): $FFF3A0..$FFF3B6; $FFF3B7 HOLD
(2026-12-12 b; inside the free run $FFF348-$FFF46B of qa/rules/ramfree_clean.npy).
"""
import struct
from asm68k import Asm, listing

V = 0xFFF3A0
AUTO, PEND, DIDX, ENDX, ARM, OLDC3 = (V + i for i in range(6))
PREV = V + 6                      # 17 bytes: last seen state per actor
HOLD = V + 23                     # $FFF3B7: set on leaving an auto replay until the first live display-on
NACT = 17                         # actor slots $F504 + $80*i scanned by the game's own loops ($CD3C2)
ACT = 0xFFFFF504
E6C2, E6C3, E6C4 = 0xFFFFE6C2, 0xFFFFE6C3, 0xFFFFE6C4
F4F7, F4F8, F4E4, F4F3, DEMO = 0xFFFFF4F7, 0xFFFFF4F8, 0xFFFFF4E4, 0xFFFFF4F3, 0xFFFF6E26
PAD1, PAD2 = 0xFFFFF4E8, 0xFFFFF4E9   # held buttons per port (vblank pad read $D9DFE / $D9E0C; 80 = START, 20 = C)
E6B6, FDA2, FDA3 = 0xFFFFE6B6, 0xFFFFFDA2, 0xFFFFFDA3   # vblank-pending flag, display flag wanted / applied (vblank $C6468)
FADING = 0xFFFFE962               # 4 bytes: palette line still fading (stepped by the vblank handler, $C633E -> $C61DC)
DISPON = 0xC6D58                  # game's display-on: wait $E6B6 = 0, $FDA2 = 1 (vblank writes $8174)
MAINFRAME = 0xD8462               # game's main frame (takes one long argument; ends with jsr $C6D58)
DEATH_STATE = 17
REC_START_SITES = (0xBAA32, 0xD0AC8, 0xD324A)
HOOKS = {0xD8FA4: '4eb900001302', 0xD7F02: '4eb9000dd17c', 0x182E: '42431638f4f742401038f4f88640', 0x1A22: '4eb9000c6d58', 0x19C4: '4eb9000d8462',
         0xD911C: '4eb9000c6d58', 0xD7F46: '4eb9000c6d58',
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
    # still blank: let the exit's palette fade-in finish (vblank steps it and writes CRAM) so that the
    # first live picture has its full colours
    a.label('ac_fade')
    a.tst('l', FADING); a.br('bne', 'ac_fade')
    a.clr('b', AUTO); a.move('b', OLDC3, E6C3)
    a.move('b', '#1', HOLD)                            # first live display-on: see dispon_main / dispon_loop
    a.label('ac_out')
    a.jmp(0xDD17C)
    a.label('ac_drop')
    a.clr('b', PEND); a.jmp(0xDD17C)

    ent['pad_hook'] = a.here()
    a.clr('w', 'd3'); a.move('b', F4F7, 'd3'); a.clr('w', 'd0'); a.move('b', F4F8, 'd0'); a.or_('w', 'd0', 'd3')
    a.tst('b', AUTO); a.br('beq', 'ph_ret')
    # auto only: the replay's $F4F7 | $F4F8 holds only one human pad in 2P (routed by $F4F1/$F4F2 in $DA35C,
    # the other zeroed by $DCF2C depending on $FE61 bit 0), so also OR the per-port held bytes $F4E8 (pad 1)
    # and $F4E9 (pad 2), written every vblank by the pad read ($D9DFE/$D9E0C): either pad skips, and the
    # ARM rule (everything released first) applies to both (qa/pol_replay3/padtrace_*.txt)
    a.clr('w', 'd0'); a.move('b', PAD1, 'd0'); a.or_('w', 'd0', 'd3')
    a.move('b', PAD2, 'd0'); a.or_('w', 'd0', 'd3')
    a.tst('b', ARM); a.br('bne', 'ph_armed')
    a.tst('w', 'd3'); a.br('bne', 'ph_hold')
    a.move('b', '#1', ARM); a.br('bra', 'ph_hold')
    a.label('ph_armed')
    a.andi('w', 0xF0, 'd3'); a.br('bne', 'ph_skip')    # any of A/B/C/START pressed: skip
    a.label('ph_hold')
    a.cmp('b', ENDX, 'd7'); a.br('beq', 'ph_skip')     # last step shown: leave
    # while waiting out the step, watch both ports every pass too: the replay reads the pad only once
    # per step and a step can take more than 6 frames, so a short press could fall between two reads
    a.label('ph_wait')
    a.clr('w', 'd0'); a.move('b', PAD1, 'd0'); a.or_('b', PAD2, 'd0')      # d0/d3 only, as the original code
    a.tst('b', ARM); a.br('bne', 'pw_armed')
    a.tst('w', 'd0'); a.br('bne', 'pw_next')
    a.move('b', '#1', ARM); a.br('bra', 'pw_next')
    a.label('pw_armed')
    a.andi('w', 0xF0, 'd0'); a.br('bne', 'ph_skip')
    a.label('pw_next')
    a.cmpi('l', slow, F4E4); a.br('blt', 'ph_wait')
    a.move('w', '#$10', 'd3'); a.rts()                 # the replay's own B = one step forward
    a.label('ph_skip')
    a.br('bsr', 'blank')                               # screen off before the exit runs
    a.move('w', '#$80', 'd3')                          # the replay's own START = exit and restore
    a.label('ph_ret')
    a.rts()

    # display off at a vblank, never mid-frame: $FDA2 = 0 and wait until the vblank handler has applied it
    # ($C6468: when $E6B6 = 0 and $FDA2 != $FDA3 it writes VDP reg 1 = $34 and copies $FDA2 to $FDA3)
    # The handler writes reg 1 only after its DMA work when $E6B6 = 1, which can run past the top of the
    # picture (GPGX: busy frames), so first wait until that work is done: we hold the CPU here, so the
    # next vblank takes the short path and switches at its start.
    a.label('blank')
    a.label('bl_dma')
    a.tst('b', E6B6); a.br('bne', 'bl_dma')
    a.clr('b', FDA2)
    a.label('bl_vb')
    a.tst('b', FDA3); a.br('bne', 'bl_vb')
    a.rts()

    ent['exit_frame'] = a.here()                       # replaces jsr $D8462 at $19C4 (exit path only)
    a.tst('b', AUTO); a.br('bne', 'ef_auto')
    a.jmp(MAINFRAME)
    a.label('ef_auto')
    # HOLD during this frame: its display-on at $D911C is left out (before, a vblank that fell between
    # that display-on and the switch-off below showed one frame of the fading replay picture, GPGX)
    a.move('b', '#1', HOLD)
    a.move('l', '4(a7)', '-(a7)'); a.jsr(MAINFRAME); a.addq('l', 4, 'a7')   # same argument
    a.clr('b', HOLD)
    a.br('bra', 'blank')                               # display stays off (already off: no wait)

    # First live frame after an auto replay: the main frame's own display-on ($D911C) would be applied
    # by the vblank that also sends that frame's sprites (the in-play loop sets $E6B6 = 1 at $D7F40
    # right after), after its DMA work, so on busy frames the top lines stayed black (GPGX).  So it
    # is left out once, and the in-play loop's display-on at $D7F46 waits for that DMA vblank (the
    # live sprites are now in VRAM), asks for display on and holds until the next, short vblank has
    # applied it at its start.
    ent['dispon_main'] = a.here()                      # replaces jsr $C6D58 at $D911C (in $D8462)
    a.tst('b', HOLD); a.br('bne', 'dm_skip')
    a.jmp(DISPON)
    a.label('dm_skip')
    a.rts()
    ent['dispon_loop'] = a.here()                      # replaces jsr $C6D58 at $D7F46 (in-play loop)
    a.tst('b', HOLD); a.br('bne', 'dl_hold')
    a.jmp(DISPON)
    a.label('dl_hold')
    a.clr('b', HOLD)
    a.jsr(DISPON)                                      # waits $E6B6 = 0, then $FDA2 = 1
    a.label('dl_vb')
    a.tst('b', FDA3); a.br('beq', 'dl_vb')
    a.rts()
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
    b[0xD911C:0xD9122] = J(ent['dispon_main'])
    b[0xD7F46:0xD7F4C] = J(ent['dispon_loop'])
    return base + len(blob), {k: hex(v) for k, v in ent.items()} | {'slow_frames_per_step': slow, 'steps_before': before,
                                                                   'steps_after': after, 'ram': hex(V)}


if __name__ == '__main__':
    blob, ent = code(0x3D0000, 12, 10, 20)
    print(ent); print('\n'.join(listing(blob, 0x3D0000)))
