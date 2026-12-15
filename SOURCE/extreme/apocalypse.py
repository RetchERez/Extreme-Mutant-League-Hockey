#!/usr/bin/env python3
"""Football: APOCALYPSE, a defense Nasty Audible (user 2026-12-13: "all players attack all opposite players ... all
tackle fest"; 2026-12-14: "Apocalypse should be a nasty audible, not a play"). Until 58E2BCED it was defense Special
play 69; that version is kept in qa/fa/apocalypse_play_backup.py. The play tables are the game's own again.

Research (clean ROM, qa/apoc, qa/aud):
- Actors: $FFF504 + 128 * slot (0-6 / 7-13 teams, 14 ref); +0 state, +$1E team, +$1F AI behaviour (0-78, jump table at
  $D4868 dispatched at $D4848), +$20 slot, +$2E target actor. Behaviour 15 = chase the ball carrier (sets +$2E = carrier,
  then falls into 61); behaviour 61 ($D5472) = chase actor +$2E and dive at it ($D355C reach test, $CDACA dive), which the
  collision code ($C27CE, state 13) turns into a hit on whoever is in the way (damage $C2B3C), carrier or not.
  $FFFD24 / $FFFD25 = actor slot each pad controls; $FFE6B2 = ball carrier (long); $FFFD3D = game mode.
- Nasty audibles: see the comment at AFLAG below. Only the pad input code calls the dispatchers ($CED58 -> $BAD04
  defense, $CF1FC -> $BAE82 offense), so the CPU never calls one.

One hook: $D4848 (moveq #0,d0; move.b $1F(a2),d0 = the behaviour dispatch of every actor, every update) -> jsr APOC,
which, while AFLAG is set and the ball is live (modes 6, 8-13), shows APOCALYPSE once at the snap with the game's own
timed top-line message ($FFFD3B countdown, $FFFD4A text; FLAG $FFF3C3 stops repeats and is cleared on every other
play), points every computer-run player of both teams except the ball carrier at the nearest standing opponent (+$2E)
with behaviour 61, then does the two original instructions. The brawl lasts BRAWL updates from the snap ($FFE666 = 0
at the snap, one per update); after that, every player still on behaviour 61 (whenever his dispatch next runs) is put
on the game's own behaviour 15 (chase the ball carrier; the carrier's own team turns that into 9), so the down always
ends. Deaths, whistles, scoring and the next play are the game's own. Like every audible it can be called once until
the game rebuilds the audible list ($BABC8: game start, halftime $DC90A / $DC9FC, $D30A2).
"""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'replay'))
from asm68k import Asm, listing

ORG, END = 0x240000, 0x242000          # free ($FF) in every Football build
HOOK = 0xD4848
HOOK_ORIG = '7000102a001f'              # moveq #0,d0 ; move.b $1f(a2),d0
NAME = b'Apocalypse'
LIVE = (6, 8, 9, 10, 11, 12, 13)        # ball-live modes of a scrimmage play
CHASE = 61
# Nasty audible (2026-12-14, user: "Apocalypse should be a nasty audible, not a play"). Defense audibles: at the line
# A opens the box ($FFE329 = 1), a second button picks the set (A, B = two sets of ordinary audibles, C = nasty), a
# third picks the slot ($CEBA8 state machine; nasty -> $BAD04(team, slot)). Each team has 6 audible ids at $FF6EDC +
# 6 * team (3 offense, 3 defense; built by $BABC8 from the team record long +$E; $FF = used up): slots A and B come
# from the team, slot C is always Kill Ref (offense id 8, $BAC40; defense id 3, $BAC74). $BAD04 dispatches the
# defense id through the word table $BAD96 (id + 1), names from the pointer table $A7BE6 (also read by the team
# screen $BB930). Defense id 3 (case $BAE12, "Kill the ref!") becomes Apocalypse: new name, and the case only sets
# AFLAG and joins the common exit $BAE5E (name message; the slot pointer left in $FF6EEC is marked used by the game
# at the end of the play, $BAA8C, like every other audible). Kill Ref stays as offense audible C.
# AFLAG $FFFD6A: a byte no code in the ROM names, inside both blocks the game clears itself: $FFFD5C x 16 at every
# play reset ($BAAB4) and $FFFD64 x 8 when a defense nasty audible is called ($BAD18, before the case runs).
AFLAG = 0xFFFD6A
AUD_CASE, AUD_EXIT, AUD_NAME, AUD_SLOT_C = 0xBAE12, 0xBAE5E, 0xA7BE6 + 4 * 3, 0xBAC74
AUD_CASE_ORIG = '2ebc000bac904eb9000d94e4'      # move.l #$BAC90,(a7) ; jsr $D94E4  ("Kill the ref!" message)
CARRIER = 15                            # the game's own: target = ball carrier; own team -> 9
FLAG = 0xFFF3C3                         # banner shown this snap (spare byte of the rules tokens $FFF3C0-$FFF3C3)
# the game's timed top-line message (player names at the line-up): the field draw at $D8776 prints the text at
# $FFFD4A with the big-letter routine $D9634 at height $28 every frame while the countdown $FFFD3B is not 0
MSGT, MSGPTR = 0xFFFD3B, 0xFFFD4A
BANT = 60                               # updates shown (the countdown drops one per field draw, like $FFE666): the length of the brawl
BANSTR = END - 16                       # "apocalypse" (the game's own banner strings are lower case)
BRAWL = 60                              # updates after the snap ($FFE666 counts them from 0 at the snap, ~12 a second)
# not a target / not overridden: on the ground, falling, dead, gone (FB_DOWN of stains.py + 21, 22, 27)
DOWN = (2, 3, 4, 5, 15, 17, 18, 21, 22, 24, 27)
DOWNMASK = sum(1 << s for s in DOWN)


def build(org):
    a = Asm(org); ent = {'apoc': a.here()}
    a.movem_push(0b11110, 0b0011)
    a.tst('b', AFLAG); a.br('beq', 'clrout')              # set by the defense nasty audible C, cleared by the game per play
    a.move('b', 0xFFFD3D, 'd0')
    a.cmpi('b', 6, 'd0'); a.br('beq', 'live')
    a.cmpi('b', 8, 'd0'); a.br('bcs', 'out')
    a.cmpi('b', 13, 'd0'); a.br('bhi', 'out')
    a.label('live')
    # banner: once per snap, on the first update(s) of the play ($FFE666 0-1); FLAG stops repeats
    a.move('w', 0xFFE666, 'd0'); a.cmpi('w', 2, 'd0'); a.br('bcs', 'bn_try')
    a.clr('b', FLAG); a.br('bra', 'bn_done')
    a.label('bn_try')
    a.tst('b', FLAG); a.br('bne', 'bn_done')
    a.move('b', '#1', FLAG)
    a.move('l', '#$%X' % BANSTR, MSGPTR); a.move('b', '#%d' % BANT, MSGT)
    a.label('bn_done')
    a.move('b', '$20(a2)', 'd1'); a.cmpi('b', 14, 'd1'); a.br('bcc', 'out')
    a.cmp('b', 0xFFFD24, 'd1'); a.br('beq', 'out')
    a.cmp('b', 0xFFFD25, 'd1'); a.br('beq', 'out')
    a.move('w', 0xFFE666, 'd0'); a.cmpi('w', BRAWL, 'd0'); a.br('bcs', 'brawl')
    # brawl over: hand the brawlers back, whenever their dispatch next runs (2026-12-14: a 4-update window missed
    # players lying on the ground then; they stayed on 61 and fought on, so the carrier was never reached:
    # qa/final_e/apoc seed 3, 6013 frames in one down)
    a.cmpi('b', CHASE, '$1F(a2)'); a.br('bne', 'out')
    a.move('b', '#%d' % CARRIER, '$1F(a2)'); a.br('bra', 'out')               # 15: chase the carrier (own team: 9)
    a.label('brawl')
    a.cmpa('l', 0xFFE6B2, 'a2'); a.br('beq', 'out')
    a.move('l', '#$%X' % DOWNMASK, 'd4')
    a.moveq(0, 'd0'); a.move('b', '(a2)', 'd0'); a.cmpi('b', 31, 'd0'); a.br('bhi', 'out')
    a.raw(bytes.fromhex('0900'))                         # btst d4,d0  (0000 100 1 00 000 000)
    a.br('bne', 'out')                                   # this player is down: leave him
    a.lea(0xFFF504, 'a0'); a.moveq(13, 'd2'); a.move('w', '#$7FFF', 'd3'); a.raw(bytes.fromhex('93c9'))  # sub.l a1,a1
    a.label('loop')
    a.move('b', '$1E(a0)', 'd0'); a.cmp('b', '$1E(a2)', 'd0'); a.br('beq', 'next')
    a.moveq(0, 'd0'); a.move('b', '(a0)', 'd0'); a.cmpi('b', 31, 'd0'); a.br('bhi', 'next')
    a.raw(bytes.fromhex('0900')); a.br('bne', 'next')    # target down / gone
    a.move('w', '$2(a0)', 'd0'); a.sub('w', '$2(a2)', 'd0'); a.br('bpl', 'p1'); a.neg('w', 'd0')
    a.label('p1')
    a.move('w', '$6(a0)', 'd1'); a.sub('w', '$6(a2)', 'd1'); a.br('bpl', 'p2'); a.neg('w', 'd1')
    a.label('p2')
    a.add('w', 'd1', 'd0'); a.cmp('w', 'd3', 'd0'); a.br('bcc', 'next')
    a.move('w', 'd0', 'd3'); a.raw(bytes.fromhex('2248'))  # movea.l a0,a1
    a.label('next')
    a.lea('$80(a0)', 'a0'); a.dbra('d2', 'loop')
    a.raw(bytes.fromhex('2009'))                         # move.l a1,d0
    a.br('beq', 'out')
    a.move('l', 'd0', '$2E(a2)'); a.move('b', '#%d' % CHASE, '$1F(a2)')
    a.br('bra', 'out')
    a.label('clrout')
    a.clr('b', FLAG)                                     # not an Apocalypse play: banner armed for the next one
    a.label('out')
    a.movem_pop(0b11110, 0b0011)
    a.moveq(0, 'd0'); a.move('b', '$1F(a2)', 'd0')
    a.rts()
    return a, ent


def apply(orig, b):
    assert len(b) == 0x400000 and b[ORG:END] == b'\xff' * (END - ORG), 'apocalypse area not free'
    assert orig[HOOK:HOOK + 6].hex() == HOOK_ORIG and b[HOOK:HOOK + 6].hex() == HOOK_ORIG
    assert orig[AUD_CASE:AUD_CASE + 12].hex() == AUD_CASE_ORIG == b[AUD_CASE:AUD_CASE + 12].hex()
    assert struct.unpack_from('>I', orig, AUD_NAME)[0] == 0xA7B69 and orig[0xA7B69:0xA7B72] == b'Kill Ref\0'
    assert struct.unpack_from('>h', orig, 0xBAD96 + 2 * 4)[0] == AUD_CASE - 0xBAD96      # defense audible id 3 -> this case
    assert orig[AUD_SLOT_C:AUD_SLOT_C + 4].hex() == '16fc0003'                           # move.b #3,(a3)+ : defense slot C = id 3
    a, ent = build(ORG)
    blob = a.bytes()
    name = ORG + ((len(blob) + 15) & ~15)
    assert name + len(NAME) + 1 <= BANSTR
    b[BANSTR:BANSTR + 11] = b'apocalypse\0'
    b[ORG:ORG + len(blob)] = blob
    b[name:name + len(NAME) + 1] = NAME + b'\0'
    struct.pack_into('>I', b, AUD_NAME, name)                                 # defense audible id 3 is now called Apocalypse
    # its case: set the flag and join the common exit (the audible name message, as every other audible)
    b[AUD_CASE:AUD_CASE + 12] = bytes.fromhex('13FC0001') + struct.pack('>I', AFLAG | 0xFF000000) + bytes.fromhex('6000') + struct.pack('>h', AUD_EXIT - (AUD_CASE + 10))
    b[HOOK:HOOK + 6] = b'\x4e\xb9' + struct.pack('>I', ent['apoc'])
    return {'area': f'${ORG:06X}-${name + len(NAME):06X}', 'hook': f'${HOOK:06X}', 'audible': 'defense C (id 3)',
            'audible_case': f'${AUD_CASE:06X}', 'audible_name_ptr': f'${AUD_NAME:06X}', 'flag': f'${AFLAG:06X}',
            'listing': listing(bytes(blob), ORG)}


if __name__ == '__main__':
    a, ent = build(ORG)
    print('\n'.join(listing(a.bytes(), ORG)))
