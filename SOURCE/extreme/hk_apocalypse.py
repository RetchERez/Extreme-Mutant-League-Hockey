#!/usr/bin/env python3
"""Hockey: APOCALYPSE, a 4th Special Play (opt-in, build_v11.py hockey --extreme). Football has the same idea in
src/extreme/apocalypse.py. All addresses are in the clean ROM, read from re/hockey/rules_clean.dis (tools/cs_dis.py)
and checked in the emulator (tools/hk_apoc_test.py); the full write-up is re/HK_APOCALYPSE_NOTES.md.

What the game has (clean ROM):
- Play ids: 0 none, 1-8 the nasty plays, 9 BRIBE REFEREE, 10 WASTE THE REF, 11 JAIL BREAK. Name pointers: long table
  $1F07C[id] (12 entries, other data follows at $1F0AC). RAM team record ($FFB402 home, $FFB8AC away): +$330..+$332 the
  team's three nasty plays, +$333..+$335 = 9, 10, 11 (set at $36BC), +$4A5 = the armed play.
- Special Plays menu: builder $117B4 puts the three names in rows 1, 3, 5 of an 8-row list (longs at $34(a6); empty
  rows are skipped by the cursor code $112BA and the draw loop $10B36, the box is cleared for 8 rows by $10B0E), so
  rows 6 and 7 are free and already inside the box. Handler $1180C: B (bit 4 of $5C(a6)) arms +$333[row >> 1].
- Use: $1D78 (pad action $1B74, CPU $8806) jumps through 12 longs at $1D90 by the armed id; the common finish $1F9E
  clears the id's byte in +$330..+$337, clears +$4A5 and plays sound 2. An id of 12 would run off both tables.
- CPU teams arm a play at each face-off: $3A28 -> $F59E (random & 3: 0 = the period's nasty play, 1-3 = special 9-11).
- AI: every CPU skater update ($86A) calls the think routine $3BFE while his state +$70 is 0 (non-carriers every 12
  ticks); in live play ($C60A = 0) that is $3C38: goalies -> $3FCA, skaters -> $3C46 (role routine sets the skate
  target x/y at +$24/+$26, then the game's own check attempt $42E0: nearest opponent in reach and in front, CPU
  players pass a Death Index roll, state 8 = body check with target +$3A). The fight lead-in ($C60A = 4, $3D3C) is the
  game's own "skate at an opponent and check him": target position into +$24, then $42E0.

What this adds:
- A per-team byte (12 = APOCALYPSE available, 0 = used) in RAM, set at team set-up ($36D4, once per game, as +$333).
- Menu: the B-button icon sprite ($10F6C, text line 12) sits on list row 7, so the three names move up one row to
  rows 0, 2, 4 (the handler's row >> 1 stays 0, 1, 2; the first cursor row at $11806 becomes 0) and row 6 = APOCALYPSE
  while available (the id-0 name FAKE OUT once used, exactly like the other three); B arms id 12.
- Use hook at $1D7E: id 12 -> the team's byte is cleared, a brawl window of WINDOW frames of the game's frame counter
  $CA56 starts, then the game's own finish tail $1FB2 (clear +$4A5, sound 2). Other ids: unchanged path.
- Think hook at $3C38: while the window runs, every CPU skater (not goalies, not the puck carrier; pad players never
  reach the think routine) skates at the nearest standing opposing skater (state below 15, not a goalie; distance
  table +$4E as $430E uses it) and tries the game's own check $42E0. Nothing sticky is written: the skate target is
  rewritten by every think and the check state ends by itself, so when the window is over the next think is the normal
  one. The steering only runs in live play ($C60A = 0); the window keeps counting through a whistle, so a brawl cut
  short by a stoppage is normally over before the next face-off. A second call inside the window restarts the 5 s.
- The human trigger is the game's own for every armed play ($1B74): the pad player carries the puck and holds A about
  15 game ticks (measured 19-21 frames). Nothing is drawn on use: the game's plays only play sound 2, and so does this.
- CPU teams: at a face-off, with chance CPU_CHANCE/65536, a CPU team that still has it arms id 12 ($F608).
"""
import struct, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'replay'))
from asm68k import Asm, listing

ORG, END = 0x360000, 0x361000          # free in the full build (asserted $FF); $340000-$35FFFF is menulogo, $380000 title
RAM = 0xFFFFFC00                       # +0 home byte, +1 away byte (12 = available), +2 brawl flag, +4 long start frame (qa/RAM_CLAIMS.md)
AV, ACTIVE, START = RAM, RAM + 2, RAM + 4
TEAM1 = 0xFFFFB8AC                     # away RAM team record (home $FFFFB402)
FRAMES = 0xFFFFCA56                    # the game's frame counter (long)
PLAY = 12                              # new play id
WINDOW = 300                           # brawl length in frames of $CA56 (5 s)
CPU_CHANCE = 0x1000                    # per CPU face-off set-up while the team still has the play
NAME = b'APOCALYPSE\0'
HOOKS = {0x117D4: '45ee003841f90001f07c',   # lea $38(a6),a2 / lea $1f07c.l,a0          (menu builder)
         0x11842: '41ec033310301000',       # lea $333(a4),a0 / move.b (a0,d1.w),d0      (menu handler, B = arm)
         0x1D7E: '4240102c04a5',            # clr.w d0 / move.b $4a5(a4),d0              (use dispatch)
         0x36D4: '422d04a542ad0336',        # clr.b $4a5(a5) / clr.l $336(a5)            (team set-up)
         0x3C38: '0c2d00050069',            # cmpi.b #5,$69(a5)                          (live-play think)
         0xF608: '4eb900004bc6'}            # jsr $4bc6.l                                (CPU play choice, random)
# bytes the hooks rely on around the sites (clean ROM): the 12-entry tables and the routines jumped into
CONTEXT = {0x1D90: '00001dc000001e9c00001eaa00001dec', 0x1FB2: '422c04a570024eb900013cee023c00044e75',
           0xF6A0: '1b4404a5281f4e75', 0x11806: '3e3c00014e75', 0x42E0: '363c00280c2d00050069', 0x3C3E: '66064ef900003fca',
           0x1F0A8: '00066c40f4000a00'}


def code(org, window=WINDOW, cpu_chance=CPU_CHANCE):
    a = Asm(org); ent = {}
    # ---- MENU_BUILD ($117D4): a6 menu object, a4 team. d0/d1/a1 are loaded right after the site.
    ent['menu_build'] = a.here()
    a.lea('$34(a6)', 'a2'); a.lea(0x1F07C, 'a0')               # the site's two leas, the list one row higher (rows 0, 2, 4)
    a.lea(AV, 'a1')
    a.cmpa('l', '#$%X' % TEAM1, 'a4'); a.br('bne', 'mb_h'); a.addq('l', 1, 'a1')
    a.label('mb_h')
    a.move('l', '(a0)', '$4c(a6)')                             # used up: the id-0 name, as the game shows a used play
    a.cmpi('b', PLAY, '(a1)'); a.br('bne', 'mb_out')
    a.lea(0, 'a1'); fix_name = len(a.items) - 1
    a.move('l', 'a1', '$4c(a6)')                               # row 6 = APOCALYPSE
    a.label('mb_out')
    a.rts()
    # ---- MENU_PICK ($11842): d1 = row >> 1 (0-3), a4 team -> d0.b = play id of that row.
    ent['menu_pick'] = a.here()
    a.cmp('w', '#3', 'd1'); a.br('beq', 'mp_new')
    a.raw(bytes.fromhex(HOOKS[0x11842])); a.rts()              # lea $333(a4),a0 ; move.b (a0,d1.w),d0
    a.label('mp_new')
    a.lea(AV, 'a0')
    a.cmpa('l', '#$%X' % TEAM1, 'a4'); a.br('bne', 'mp_h'); a.addq('l', 1, 'a0')
    a.label('mp_h')
    a.move('b', '(a0)', 'd0')
    a.rts()
    # ---- USE ($1D7E): a4 = team using its armed play. Returns into the table jump for ids 0-11.
    ent['use'] = a.here()
    a.raw(bytes.fromhex(HOOKS[0x1D7E]))                        # clr.w d0 ; move.b $4a5(a4),d0
    a.cmp('b', '#%d' % PLAY, 'd0'); a.br('beq', 'u_new')
    a.rts()
    a.label('u_new')
    a.addq('l', 4, 'a7')                                       # not back into the 12-entry table
    a.lea(AV, 'a0')
    a.cmpa('l', '#$%X' % TEAM1, 'a4'); a.br('bne', 'u_h'); a.addq('l', 1, 'a0')
    a.label('u_h')
    a.clr('b', '(a0)')                                         # used up for this game
    a.move('l', FRAMES, START)
    a.move('b', '#1', ACTIVE)
    a.jmp(0x1FB2)                                              # the game's finish tail: clr.b $4a5(a4), sound 2, rts
    # ---- INIT ($36D4): a5 = RAM team record being set up. Nothing else may change.
    ent['init'] = a.here()
    a.raw(bytes.fromhex(HOOKS[0x36D4]))                        # clr.b $4a5(a5) ; clr.l $336(a5)
    a.clr('b', ACTIVE)
    a.cmpa('l', '#$%X' % TEAM1, 'a5'); a.br('beq', 'i_a')
    a.move('b', '#%d' % PLAY, AV); a.rts()
    a.label('i_a')
    a.move('b', '#%d' % PLAY, AV + 1); a.rts()
    # ---- THINK ($3C38): a5 skater, a4 own team, a3 other team, a6 puck. Free: d0-d3, a0, a1 (the role routines and
    # $42E0 use them the same way; d4 is the caller's). Must return the flags of cmpi.b #5,$69(a5) on the normal path.
    ent['think'] = a.here()
    a.tst('b', ACTIVE); a.br('beq', 't_norm')
    a.move('l', FRAMES, 'd0'); a.sub('l', START, 'd0')
    a.cmp('l', '#%d' % window, 'd0'); a.br('bcs', 't_live')
    a.clr('b', ACTIVE); a.br('bra', 't_norm')                  # window over: flag off, normal think from now on
    a.label('t_live')
    a.cmpi('b', 5, '$69(a5)'); a.br('beq', 't_norm')           # goalies keep their job
    a.btst(0, '$3d(a6)'); a.br('beq', 't_free')                # puck not held
    a.cmpa('w', '$24(a6)', 'a5'); a.br('beq', 't_norm')        # the carrier keeps playing
    a.label('t_free')
    a.moveq(5, 'd2'); a.move('w', '#$7fff', 'd0'); a.raw(bytes.fromhex('93c9'))      # suba.l a1,a1: best = none
    a.lea('$%X(a3)' % (0x6C + 5 * 0x76), 'a0')                 # other team's record 5 .. 0
    a.label('t_loop')
    a.tst('l', '$32(a0)'); a.br('beq', 't_next')               # empty record
    a.cmpi('b', 5, '$69(a0)'); a.br('beq', 't_next')           # a goalie
    a.cmpi('b', 15, '$70(a0)'); a.br('bcc', 't_next')          # down / dead / leaving (the check code $6B66 uses the same test)
    a.move('w', 'd2', 'd1'); a.add('w', 'd1', 'd1')
    a.cmp('w', '$4e(a5,d1.w)', 'd0'); a.br('bls', 't_next')
    a.move('w', '$4e(a5,d1.w)', 'd0'); a.raw(bytes.fromhex('2248'))                  # movea.l a0,a1
    a.label('t_next')
    a.lea('-$76(a0)', 'a0'); a.dbra('d2', 't_loop')
    a.raw(bytes.fromhex('b2fc0000')); a.br('beq', 't_norm')    # cmpa.w #0,a1: nobody standing
    a.move('l', '(a1)', 'd0'); a.shift('asr', 'l', 8, 'd0')
    a.move('l', '8(a1)', 'd1'); a.shift('asr', 'l', 8, 'd1')
    a.raw(bytes.fromhex('48ad00030024'))                       # movem.w d0-d1,$24(a5): skate at him (as $3D72)
    a.addq('l', 4, 'a7')                                       # skip the role routine; $42E0 returns to $3C34
    a.jmp(0x42E0)                                              # the game's own check attempt
    a.label('t_norm')
    a.raw(bytes.fromhex(HOOKS[0x3C38])); a.rts()               # cmpi.b #5,$69(a5)
    # ---- CPUARM ($F608): a5 = CPU team at a face-off set-up, d4 saved by the routine. d0 = random on return.
    ent['cpuarm'] = a.here()
    a.jsr(0x4BC6)
    a.cmp('w', '#$%X' % cpu_chance, 'd0'); a.br('bcc', 'c_out')
    a.lea(AV, 'a0')
    a.cmpa('l', '#$%X' % TEAM1, 'a5'); a.br('bne', 'c_h'); a.addq('l', 1, 'a0')
    a.label('c_h')
    a.cmpi('b', PLAY, '(a0)'); a.br('bne', 'c_out')
    a.moveq(PLAY, 'd4'); a.addq('l', 4, 'a7')
    a.jmp(0xF6A0)                                              # move.b d4,$4a5(a5) ; move.l (a7)+,d4 ; rts
    a.label('c_out')
    a.rts()
    ent['name'] = a.here()
    a.raw(NAME + b'\0' * (len(NAME) & 1))
    it = a.items[fix_name]; a.items[fix_name] = it[:2] + struct.pack('>I', ent['name'])
    return a.bytes(), ent


def apply(orig, b, window=WINDOW, cpu_chance=CPU_CHANCE):
    assert len(b) == 0x400000 and b[ORG:END] == b'\xff' * (END - ORG), 'APOCALYPSE area not free'
    for at, hx in list(HOOKS.items()) + list(CONTEXT.items()):
        n = len(hx) // 2
        assert orig[at:at + n].hex() == hx, ('clean ROM differs', hex(at), orig[at:at + n].hex())
        assert b[at:at + n].hex() == hx, ('site already patched', hex(at), b[at:at + n].hex())
    assert [struct.unpack_from('>I', orig, 0x1F07C + 4 * i)[0] for i in (9, 10, 11)] == [0x66C24, 0x66C32, 0x66C40]
    blob, ent = code(ORG, window, cpu_chance)
    assert ORG + len(blob) <= END
    b[ORG:ORG + len(blob)] = blob
    J = lambda t: b'\x4e\xb9' + struct.pack('>I', t)
    NOP = b'\x4e\x71'
    b[0x117D4:0x117DE] = J(ent['menu_build']) + NOP + NOP
    b[0x11842:0x1184A] = J(ent['menu_pick']) + NOP
    b[0x11808:0x1180A] = b'\x00\x00'                          # cursor starts on row 0 (was 1)
    b[0x1D7E:0x1D84] = J(ent['use'])
    b[0x36D4:0x36DC] = J(ent['init']) + NOP
    b[0x3C38:0x3C3E] = J(ent['think'])
    b[0xF608:0xF60E] = J(ent['cpuarm'])
    return ORG + len(blob), {'code': [hex(ORG), hex(ORG + len(blob))], 'entries': {k: hex(v) for k, v in ent.items()},
                             'play_id': PLAY, 'window_frames': window, 'cpu_chance': hex(cpu_chance),
                             'ram': [hex(RAM & 0xFFFFFF), hex((RAM & 0xFFFFFF) + 7)],
                             'hooks': ['$117D4 menu builder: names on rows 0/2/4, row 6 = APOCALYPSE', '$11808 first cursor row 1 -> 0', '$11842 menu handler: row 6 -> id 12',
                                       '$1D7E use: id 12 starts the brawl window', '$36D4 team set-up: play available',
                                       '$3C38 live-play think: brawl steering', '$F608 CPU play choice']}


if __name__ == '__main__':
    blob, ent = code(ORG)
    print(ent); print('\n'.join(listing(blob[:ent['name'] - ORG], ORG)))
