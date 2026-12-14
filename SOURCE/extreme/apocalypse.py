#!/usr/bin/env python3
"""Football: APOCALYPSE trick play (user 2026-12-13: a new trick like the ref one, "all players attack all opposite
players ... all tackle fest"; after a death the play goes on as the game does, then the game carries on as normal).

Research (clean ROM, qa/apoc):
- Play records: 24 bytes each at $B96B2 + 24 * play (name ptr, flags, formation ptr, assignment ptr, ptr, position in the
  category, category, mirror). Offense plays 4-42, defense 43-68. The defense category "Special" starts at 63 (start table
  $B96A0 + 4) with 6 plays (count table $B96AB + 4 = $B96AF): Punt Ret, Punt Block, FG Block, DpPrevent, Prevent, Bribe Ref.
  The game's trick play is Bribe Ref (offense 35, defense 68 = $44, once a game: $B5BE8 / $D7A12).
  Play 69 is therefore the next Special play: the menu reads start + scroll + window, wrapped by the count.
- The records are read with short PC-relative addresses by the play set-up code right after the table ($B9FA4-$BA4BC,
  e.g. lea $B96B6(pc)) and with absolute addresses by the menus ($B2EBE, $B48D0) and $D3104, so the table cannot move.
  The play-name strings sit right after record 68 ($B9D2A-$B9F8B) and only the records point at them, so the names move
  to this module's area and record 69 takes their first 24 bytes.
- Current play word $FFE336: low byte = offense play, high byte = defense play (bit 7 of each = mirrored).
- Actors: $FFF504 + 128 * slot (0-6 / 7-13 teams, 14 ref); +0 state, +$1E team, +$1F AI behaviour (0-78, jump table at
  $D4868 dispatched at $D4848), +$20 slot, +$2E target actor. Behaviour 15 = chase the ball carrier (sets +$2E = carrier,
  then falls into 61); behaviour 61 ($D5472) = chase actor +$2E and dive at it ($D355C reach test, $CDACA dive), which the
  collision code ($C27CE, state 13) turns into a hit on whoever is in the way (damage $C2B3C), carrier or not.
  $FFFD24 / $FFFD25 = actor slot each pad controls; $FFE6B2 = ball carrier; $FFFD3D = game mode.

Apocalypse = record 69 "Apocalypse", Blitzkrieg's formation and assignments (everyone rushes at the snap), and one hook:
$D4848 (moveq #0,d0; move.b $1F(a2),d0 = the behaviour dispatch of every actor, every update) -> jsr APOC, which, while
the defense play is 69 and the ball is live (modes 6, 8-13), shows APOCALYPSE once at the snap with the game's own
timed top-line message ($FFFD3B countdown, $FFFD4A text; the field draw prints it in the big letters of FUMBLE /
RECOVERS; FLAG $FFF3C3 stops repeats and is cleared on
every other play), points every computer-run player of both teams except the
ball carrier at the nearest standing opponent (+$2E) with behaviour 61, then does the two original instructions.
The brawl lasts BRAWL updates from the snap ($FFE666 = 0 at the snap, one per update); then, for 4 updates, every
player still on behaviour 61 is put on the game's own behaviour 15 (chase the ball carrier; the carrier's own team
turns that into 9), so the down always ends: without it a carrier standing far from everyone was never chased and the
play never ended (qa/apoc/stress s3: 43000 frames in mode 6). Nothing else changes: deaths, whistles, scoring and the next play are the game's own. The CPU's own defense calls do
not read the category tables, so only a player picks Apocalypse (any number of times a game).
"""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'replay'))
from asm68k import Asm, listing

ORG, END = 0x240000, 0x242000          # free ($FF) in every Football build
REC, NREC, RSZ = 0xB96B2, 69, 24
NAMES0, NAMES1 = 0xB9D2A, 0xB9F8C       # name strings (only the records point here)
COUNT_SPECIAL = 0xB96AF                 # defense category 4 (Special) play count
HOOK = 0xD4848
HOOK_ORIG = '7000102a001f'              # moveq #0,d0 ; move.b $1f(a2),d0
PLAY = 69
TEMPLATE = 58                           # Blitzkrieg
NAME = b'Apocalypse'
LIVE = (6, 8, 9, 10, 11, 12, 13)        # ball-live modes of a scrimmage play
CHASE = 61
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
    a.move('w', 0xFFE336, 'd0'); a.shift('lsr', 'w', 8, 'd0'); a.andi('b', 0x7F, 'd0')
    a.cmpi('b', PLAY, 'd0'); a.br('bne', 'clrout')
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
    a.cmpi('w', BRAWL + 3, 'd0'); a.br('bhi', 'out')                         # brawl over: hand the brawlers back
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
    assert orig[REC:NAMES1] == b[REC:NAMES1] and orig[COUNT_SPECIAL] == 6 == b[COUNT_SPECIAL]
    assert orig[NAMES0:NAMES0 + 4] == b'\0\0\0\0' and orig[NAMES1 - 10:NAMES1] == b'Bribe Ref\0'
    a, ent = build(ORG)
    blob = a.bytes()
    names = ORG + ((len(blob) + 15) & ~15)
    # move the names: same strings, same order, plus the new one
    nb = bytearray(b'\0'); empty = names
    newptr = {}
    for i in range(NREC):
        p = struct.unpack_from('>I', orig, REC + RSZ * i)[0]
        if p == NAMES0 or p == 0:
            newptr[i] = empty; continue
        assert NAMES0 < p < NAMES1, (i, hex(p))
        s = orig[p:orig.index(b'\0', p)]
        newptr[i] = names + len(nb); nb += s + b'\0'
    apoc_name = names + len(nb); nb += NAME + b'\0'
    assert names + len(nb) <= BANSTR
    b[BANSTR:BANSTR + 11] = b'apocalypse\0'
    b[ORG:ORG + len(blob)] = blob
    b[names:names + len(nb)] = nb
    for i, p in newptr.items():
        struct.pack_into('>I', b, REC + RSZ * i, p)
    b[NAMES0:NAMES1] = b'\0' * (NAMES1 - NAMES0)
    t = REC + RSZ * TEMPLATE
    rec = bytearray(orig[t:t + RSZ])
    struct.pack_into('>I', rec, 0, apoc_name)
    # bytes 20/21 (position, category) are read only by the menu ($B48FC) to pick the diagram frame ($B435A -> $C2D8C);
    # there is no frame for Special #7 (blank box, qa/apoc/special.png), so keep Blitzkrieg's (1, 0): its formation
    # is the one used. The menu order comes from the start/count tables, not from these bytes.
    b[REC + RSZ * PLAY:REC + RSZ * PLAY + RSZ] = rec
    b[COUNT_SPECIAL] = 7
    b[HOOK:HOOK + 6] = b'\x4e\xb9' + struct.pack('>I', ent['apoc'])
    return {'area': f'${ORG:06X}-${names + len(nb) - 1:06X}', 'hook': f'${HOOK:06X}', 'play': PLAY,
            'record': rec.hex(), 'names_moved_to': f'${names:06X}', 'listing': listing(bytes(blob), ORG)}


if __name__ == '__main__':
    a, ent = build(ORG)
    print('\n'.join(listing(a.bytes(), ORG)))
