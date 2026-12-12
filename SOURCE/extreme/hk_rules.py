#!/usr/bin/env python3
"""Hockey EXTREME rules (opt-in, build_v11.py hockey --extreme). All addresses are in the clean ROM
and were read from the disassembly (re/hockey/rules_clean.dis, tools/cs_dis.py); see re/RULES_NOTES.md.

1. Damage by Death Index. Every injury and kill in the game goes through one routine, $BC8
   (d0.l = damage; scaled by the player's toughness from $1BA90, halved for goalies, subtracted
   from the roster health long at team+6+4*slot; health <= 0 -> state 18 = dead). Its callers:
   checks $6C00 (Death Index table $1C6C4), board/collision hits $7378 ((4+DI) x speed), puck hits
   $767C ($1C756), $8542 ($1C8CC), stick/slash $9A2E ($975C/$9766), the timeout BOMB $2038
   (half the victim's health). Hook H1 at $BC8 multiplies d0 by MULT[Death Index] (8.8 fixed
   point) before the game's own scaling, clamped to $FFFFFF (the game keeps only d0>>8 as a word).
2. Fight chance. Table $1C6CE (random 0-$FFFF below it starts a fight on player contact, $6F3A).
3. Reserves. When a player leaves the ice (death $C1A, line change $F58A, ...) $F6A8 asks $F72C
   for the best healthy bench player of the 24 roster slots (slot % 6 == 5 are goalies). When
   none is left the team plays short, and with fewer than 2 skaters ($F7C8) the game ends.
   Hook H2 at $F72C: if the search finds nobody, a dead (health 0) slot of the right kind that
   is not on the ice and not in the penalty box is called up again with full health ($800000,
   as at game start, $37B0) and the search is repeated. So a team never runs out of players.
"""
import struct, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'replay'))
from asm68k import Asm, listing

ORG, END = 0x300000, 0x310000          # rules agent area (qa/EXTREME_BRIEF.md)
DI = 0xFFFFB0E7
HOOKS = {0xBC8: '206d00324241',        # movea.l $32(a5),a0 / clr.w d1      (damage routine entry)
         0xF72C: '70ff307c0000',       # moveq #-1,d0 / movea.w #0,a0       (bench search entry)
         0x1C6CE: None}                # fight chance table (5 words), original or fight_patch values
CHANCE_ORIG = (0x80, 0xC0, 0x120, 0x1B0, 0x288)
CHANCE_FIGHT = (0x100, 0x160, 0x200, 0x280, 0x340)   # src/fight/fight_patch.py CHANCE_NEW
# Death Index (1) ROUGH .. (5) ANNIHILATION
MULT = (0x100, 0x100, 0x120, 0x140, 0x300)            # damage x1, x1, x1.125, x1.25, x3
CHANCE = (0x100, 0x160, 0x200, 0x280, 0x500)          # fight chance per contact check ($700 put ~40% of play time on the fight screen)


def code(org, mult):
    a = Asm(org); ent = {}
    # ---- H1: damage multiplier. In d0.l damage, a5 player. Free: d1, a0 (both set right after).
    ent['dmg'] = a.here()
    a.moveq(0, 'd1'); a.move('b', DI, 'd1')
    a.cmp('b', '#4', 'd1'); a.br('bls', 'd_ok'); a.moveq(4, 'd1')
    a.label('d_ok')
    a.add('w', 'd1', 'd1'); a.lea(0, 'a0'); fix = len(a.items) - 1
    a.move('w', '(a0,d1.w)', 'd1')
    a.cmp('w', '#$100', 'd1'); a.br('beq', 'd_out')
    a.move('l', 'd2', '-(a7)')
    a.move('l', 'd0', 'd2'); a.swap('d2'); a.mulu('d1', 'd2')          # hi word x m
    a.cmp('l', '#$FFFF', 'd2'); a.br('bhi', 'd_clamp')
    a.shift('lsl', 'l', 8, 'd2')
    a.mulu('d1', 'd0'); a.shift('lsr', 'l', 8, 'd0'); a.add('l', 'd2', 'd0')   # lo word x m >> 8
    a.cmp('l', '#$FFFFFF', 'd0'); a.br('bls', 'd_pop')
    a.label('d_clamp')
    a.move('l', '#$FFFFFF', 'd0')
    a.label('d_pop')
    a.move('l', '(a7)+', 'd2')
    a.label('d_out')
    a.raw(bytes.fromhex(HOOKS[0xBC8]))                                   # replaced instructions
    a.rts()
    # ---- H2: bench search with call-ups. In d6.w position wanted (5 = goalie), a4 team record.
    # The search ($F732..$F7C6) already clobbers d0-d5/a0-a2/a5; its caller $F6A8 saves d4-d6/a3.
    ent['bench'] = a.here()
    a.raw(bytes.fromhex(HOOKS[0xF72C])); a.jsr(0xF732)
    a.raw(bytes.fromhex('b0fc0000')); a.br('bne', 'b_ret')              # cmpa.w #0,a0: somebody found
    a.moveq(1, 'd3')                                                     # pass 1: skip slots still named on an ice record
    a.label('b_pass')
    a.moveq(0, 'd4'); a.moveq(0, 'd5')
    a.raw(bytes.fromhex('2254')); a.lea('$18(a1)', 'a1')                 # movea.l (a4),a1 ; team ROM record +$18 = 24 player pointers
    a.label('b_slot')
    a.cmp('w', '#5', 'd6'); a.br('bne', 'b_sk')
    a.cmp('w', '#5', 'd5'); a.br('bne', 'b_next'); a.br('bra', 'b_kind')
    a.label('b_sk')
    a.cmp('w', '#5', 'd5'); a.br('beq', 'b_next')
    a.label('b_kind')
    a.move('w', 'd4', 'd1'); a.add('w', 'd1', 'd1'); a.add('w', 'd1', 'd1')
    a.tst('l', '6(a4,d1.w)'); a.br('bne', 'b_next')                    # alive: not a call-up
    a.move('w', 'd4', 'd0'); a.raw(bytes.fromhex('2a4c'))                # movea.l a4,a5
    a.jsr(0xA212); a.br('beq', 'b_next')                                 # in the penalty box
    a.tst('w', 'd3'); a.br('beq', 'b_take')
    a.raw(bytes.fromhex('2051'))                                         # movea.l (a1),a0
    a.lea('$6c(a4)', 'a5'); a.moveq(5, 'd0')
    a.label('b_ice')
    a.cmpa('l', '$36(a5)', 'a0'); a.br('beq', 'b_next')
    a.lea('$76(a5)', 'a5'); a.dbra('d0', 'b_ice')
    a.label('b_take')
    a.move('w', 'd4', 'd1'); a.add('w', 'd1', 'd1'); a.add('w', 'd1', 'd1')
    a.move('l', '#$800000', '6(a4,d1.w)')                               # full health, as at game start
    a.raw(bytes.fromhex(HOOKS[0xF72C])); a.jsr(0xF732)
    a.br('bra', 'b_ret')
    a.label('b_next')
    a.addq('w', 1, 'd5'); a.cmp('w', '#6', 'd5'); a.br('bcs', 'b_n2'); a.moveq(0, 'd5')
    a.label('b_n2')
    a.addq('l', 4, 'a1'); a.addq('w', 1, 'd4'); a.cmp('w', '#24', 'd4'); a.br('bcs', 'b_slot')
    a.subq('w', 1, 'd3'); a.br('bpl', 'b_pass')
    a.moveq(-1, 'd0'); a.raw(bytes.fromhex('307c0000'))                  # nobody at all: as the original
    a.label('b_ret')
    a.rts()
    ent['mult'] = a.here()
    for m in mult:
        a.raw(struct.pack('>H', m))
    # patch the table address into the lea
    it = a.items[fix]; a.items[fix] = it[:2] + struct.pack('>I', ent['mult'])
    return a.bytes(), ent


def apply(orig, b, mult=MULT, chance=CHANCE):
    assert len(b) == 0x400000 and b[ORG:END] == b'\xff' * (END - ORG), 'rules area not free'
    for at, hx in HOOKS.items():
        if hx:
            assert orig[at:at + len(hx) // 2].hex() == hx and b[at:at + len(hx) // 2].hex() == hx, hex(at)
    cur = struct.unpack_from('>5H', b, 0x1C6CE)
    assert cur in (CHANCE_ORIG, CHANCE_FIGHT), cur
    blob, ent = code(ORG, mult)
    b[ORG:ORG + len(blob)] = blob
    J = lambda t: b'\x4e\xb9' + struct.pack('>I', t)
    b[0xBC8:0xBCE] = J(ent['dmg'])
    b[0xF72C:0xF732] = J(ent['bench'])
    struct.pack_into('>5H', b, 0x1C6CE, *chance)
    return ORG + len(blob), {'code': [hex(ORG), hex(ORG + len(blob))], 'entries': {k: hex(v) for k, v in ent.items()},
                             'hooks': ['$BC8 damage x MULT[DI]', '$F72C bench search + call-ups', '$1C6CE fight chance'],
                             'damage_mult_8.8': [hex(m) for m in mult], 'fight_chance': [hex(c) for c in chance],
                             'fight_chance_before': [hex(c) for c in cur]}


if __name__ == '__main__':
    blob, ent = code(ORG, MULT)
    print(ent); print('\n'.join(listing(blob, ORG)))
