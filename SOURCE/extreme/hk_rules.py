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
   Call-ups only happen with the setup option RESERVES ENABLED ($FFB0E6 = 1; menu item 8 of the
   setup list $1F4FA, written only by the menu at $139DA, the boot default copy $458E from ROM
   $1C190 and the attract-mode save/restore $459C/$45E4). With --extreme the boot default ($1C198)
   becomes ENABLED. The original option (readers $6172/$62E4 health bars on the player tags, $8FF0
   "B: Reserves and Plays" instead of "B: Special Plays" on the stoppage menu, $F4EE line changes
   at face-offs) is unchanged; with DISABLED a team can run out exactly as in the original game.
   Not in the playoff password (encoder $12580 packs the 18 dead-slot bits per team and its own
   struct, never $B0E6); the cartridge has no SRAM.
4. New faces for call-ups. Every in-game screen reaches a player through the RAM team record:
   +0 = ROM team record ($18D8A + $9E*team, stored at $36A0 by $3698), +$18 = 24 player record
   pointers; on-ice records copy the pointer (+$32/$36). Hook H3 at $36A0 points +0 at a RAM copy
   of the ROM team record (one per side, $FFFA80 / $FFFB40), so the 24 pointers can change. At a
   call-up the slot's pointer is set to a reserve record built here in ROM: the dead player's
   record (ratings, species byte 7, position) with a new name (src/extreme/reserve_names.py, not an
   original name; home and away use different names) and a number the team does not use, distinct
   for every (slot, reserve); each slot has GENS reserves in turn (the 4th call-up of one slot
   brings back the 1st reserve's name and number). The
   slot's game stats (team +$3A2 + 8*slot: 4 words, cleared at game start by $CB16) start at 0.
   A star's reserve is not in the portrait table $1CC2C, so it gets the species portrait ($B690).
   Menu screens ($C226 team description) read $18D8A directly and still show the original roster.
"""
import struct, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'replay'))
from asm68k import Asm, listing

ORG, END = 0x300000, 0x310000          # rules agent area (qa/EXTREME_BRIEF.md)
DI = 0xFFFFB0E7
RES_OPT = 0xFFFFB0E6                   # setup option RESERVES (0 DISABLED, 1 ENABLED)
RES_DEFAULT = 0x1C198                  # boot default of $B0E6 (ROM $1C190 + 8, copied by $458E)
TEAM0, TEAM1 = 0xFFFFB402, 0xFFFFB8AC  # RAM team records (home, away)
TROM, TSZ, NTEAMS = 0x18D8A, 0x9E, 23  # ROM team records
RAM = 0xFFFFFA80                       # 2 x $C0: team record copy ($9E), +$9E side*23 + team index, +$A0 24 gen bytes (qa/RAM_CLAIMS.md)
SIDE, GEN_OFF = 0xC0, 0xA0
GENS = 3                               # reserves per slot (names repeat after GENS call-ups of one slot)
POOL = 24 * GENS                       # names per side; home and away use different names
RECSZ = 16                             # player records are 14 or 16 bytes; 16 are copied
HOOKS = {0xBC8: '206d00324241',        # movea.l $32(a5),a0 / clr.w d1      (damage routine entry)
         0xF72C: '70ff307c0000',       # moveq #-1,d0 / movea.w #0,a0       (bench search entry)
         0x36A0: '2a88426d04a2',       # move.l a0,(a5) / clr.w $4a2(a5)    (team record init $3698)
         0x1C6CE: None}                # fight chance table (5 words), original or fight_patch values
CHANCE_ORIG = (0x80, 0xC0, 0x120, 0x1B0, 0x288)
CHANCE_FIGHT = (0x100, 0x160, 0x200, 0x280, 0x340)   # src/fight/fight_patch.py CHANCE_NEW
# Death Index (1) ROUGH .. (5) ANNIHILATION
MULT = (0x100, 0x100, 0x120, 0x140, 0x168)            # damage x1, x1, x1.125, x1.25, x1.41 (about +30% deaths, user 2026-12-13; x3 was 2.4x)
CHANCE = (0x100, 0x160, 0x200, 0x280, 0x500)          # fight chance per contact check ($700 put ~40% of play time on the fight screen)


def code(org, mult, res=0):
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
    a.tst('b', RES_OPT); a.br('beq', 'b_ret')                            # RESERVES DISABLED: original result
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
    a.br('bsr', 'newid')                                                 # new name/number, stats 0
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
    # ---- NEWID: d4 = slot, a4 = RAM team record. Free: d0-d3, a0-a2, a5 (a3 belongs to $F6A8).
    ent['newid'] = a.here()
    a.label('newid')
    a.lea(RAM, 'a5')
    a.cmpa('l', '#$%X' % TEAM0, 'a4'); a.br('beq', 'n_s')
    a.cmpa('l', '#$%X' % TEAM1, 'a4'); a.br('bne', 'n_out')
    a.lea('$%X(a5)' % SIDE, 'a5')
    a.label('n_s')
    a.cmpa('l', '(a4)', 'a5'); a.br('bne', 'n_out')                    # copy not in use: keep the record
    a.lea('$%X(a5)' % GEN_OFF, 'a1')
    a.moveq(0, 'd0'); a.move('b', '(a1,d4.w)', 'd0')                    # this call-up's reserve
    a.move('b', 'd0', 'd1'); a.addq('b', 1, 'd1')
    a.cmp('b', '#%d' % GENS, 'd1'); a.br('bcs', 'n_g'); a.moveq(0, 'd1')
    a.label('n_g')
    a.move('b', 'd1', '(a1,d4.w)')
    a.moveq(0, 'd2'); a.move('b', '$%X(a5)' % TSZ, 'd2')               # side*23 + team index
    a.mulu('#24', 'd2'); a.add('w', 'd4', 'd2'); a.mulu('#%d' % GENS, 'd2'); a.add('l', 'd0', 'd2')
    a.shift('lsl', 'l', 4, 'd2')                                         # x RECSZ
    a.lea(0, 'a0'); fix_res = len(a.items) - 1
    a.adda('l', 'd2', 'a0')
    a.move('w', 'd4', 'd1'); a.add('w', 'd1', 'd1'); a.add('w', 'd1', 'd1')
    a.move('l', 'a0', '$18(a5,d1.w)')                                   # the copy's pointer for this slot
    a.lea('$3a2(a4)', 'a0'); a.move('w', 'd4', 'd1'); a.shift('lsl', 'w', 3, 'd1')
    a.clr('l', '0(a0,d1.w)'); a.clr('l', '4(a0,d1.w)')                  # game stats of the slot
    a.label('n_out')
    a.rts()
    # ---- H3: team record init. a0 = ROM team record, a5 = RAM team record. d0/d1 are reloaded
    # right after ($36A6, $36B6); a0 must come back unchanged.
    ent['init'] = a.here()
    a.movem_push(0b00000011, 0b00000110)                                 # d0-d1/a1-a2
    a.lea(RAM, 'a1')
    a.cmpa('l', '#$%X' % TEAM0, 'a5'); a.br('beq', 'i_s')
    a.cmpa('l', '#$%X' % TEAM1, 'a5'); a.br('bne', 'i_plain')
    a.lea('$%X(a1)' % SIDE, 'a1')
    a.label('i_s')
    a.move('l', 'a0', 'd1'); a.subi('l', TROM, 'd1'); a.br('bcs', 'i_plain')
    a.raw(bytes.fromhex('82fc%04x' % TSZ))                               # divu.w #$9E,d1
    a.cmp('w', '#%d' % NTEAMS, 'd1'); a.br('bcc', 'i_plain')
    a.swap('d1'); a.tst('w', 'd1'); a.br('bne', 'i_plain'); a.swap('d1')
    a.cmpa('l', '#$%X' % TEAM0, 'a5'); a.br('beq', 'i_h'); a.addi('b', NTEAMS, 'd1')   # away: second record set
    a.label('i_h')
    a.move('b', 'd1', '$%X(a1)' % TSZ)
    a.raw(bytes.fromhex('2449'))                                         # movea.l a1,a2
    a.moveq(TSZ // 2 - 1, 'd0')
    a.label('i_cp')
    a.move('w', '(a0)+', '(a2)+'); a.dbra('d0', 'i_cp')
    a.suba('l', '#$%X' % TSZ, 'a0')
    a.lea('$%X(a1)' % GEN_OFF, 'a2'); a.moveq(24 // 4 - 1, 'd0')
    a.label('i_gz')
    a.clr('l', '(a2)+'); a.dbra('d0', 'i_gz')
    a.move('l', 'a1', '(a5)')
    a.br('bra', 'i_done')
    a.label('i_plain')
    a.move('l', 'a0', '(a5)')
    a.label('i_done')
    a.clr('w', '$4a2(a5)')
    a.movem_pop(0b00000011, 0b00000110)
    a.rts()
    ent['mult'] = a.here()
    for m in mult:
        a.raw(struct.pack('>H', m))
    # patch the table address into the lea
    it = a.items[fix]; a.items[fix] = it[:2] + struct.pack('>I', ent['mult'])
    ent['res'] = res
    it = a.items[fix_res]; a.items[fix_res] = it[:2] + struct.pack('>I', res)
    return a.bytes(), ent


def roster(orig):
    """[(team, slot, record address)] for the 23 ROM team records."""
    return [(t, i, struct.unpack_from('>I', orig, TROM + TSZ * t + 0x18 + 4 * i)[0])
            for t in range(NTEAMS) for i in range(24)]


def reserve_data(orig, base):
    """Name strings + GENS reserve records per (side, team, slot); home and away draw on different names.
    -> (names blob at base, records base, records blob, names, info)"""
    import reserve_names
    cstr = lambda a: orig[a:orig.index(b'\0', a)].decode('latin1')
    ros = roster(orig)
    orig_names = {cstr(struct.unpack_from('>I', orig, rec)[0]) for _, _, rec in ros}
    names = reserve_names.pick(orig_names, n=2 * POOL, maxlen=9)
    blob = bytearray(); nptr = []
    for nm in names:
        nptr.append(base + len(blob)); blob += nm.encode('latin1') + b'\0'
    if len(blob) & 1: blob += b'\0'
    rec_base = base + len(blob)
    recs = bytearray(); info = {}
    for side in range(2):
        for t in range(NTEAMS):
            used = {orig[rec + 4] for tt, _, rec in ros if tt == t}
            free = [n for n in range(1, 100) if n not in used]
            assert len(free) >= POOL, (t, len(free))
            for i in range(24):
                rec = ros[t * 24 + i][2]
                for g in range(GENS):
                    k = i + 24 * g                               # distinct for every (slot, gen) of a team side
                    ni = side * POOL + (k + 7 * t) % POOL
                    r = bytearray(orig[rec:rec + RECSZ])
                    struct.pack_into('>I', r, 0, nptr[ni])
                    r[4] = free[k]                               # a number the team does not use, distinct per (slot, gen)
                    recs += r
                    if t in (5, 22) and i < 2:
                        info[f'side{side}_team{t}_slot{i}_gen{g}'] = [names[ni], r[4]]
    return bytes(blob), rec_base, bytes(recs), names, info


def apply(orig, b, mult=MULT, chance=CHANCE):
    assert len(b) == 0x400000 and b[ORG:END] == b'\xff' * (END - ORG), 'rules area not free'
    for at, hx in HOOKS.items():
        if hx:
            assert orig[at:at + len(hx) // 2].hex() == hx and b[at:at + len(hx) // 2].hex() == hx, hex(at)
    assert orig[RES_DEFAULT] == 0 and b[RES_DEFAULT] == 0 and orig[0x1C190:0x1C19A].hex() == '16050000010516000000'
    cur = struct.unpack_from('>5H', b, 0x1C6CE)
    assert cur in (CHANCE_ORIG, CHANCE_FIGHT), cur
    blob0, ent0 = code(ORG, mult, 0)                    # size pass
    nb, rec_base, recs, names, info = reserve_data(orig, ORG + len(blob0))
    blob, ent = code(ORG, mult, rec_base)
    assert len(blob) == len(blob0)
    full = blob + nb + recs
    assert ORG + len(full) <= END, hex(ORG + len(full))
    b[ORG:ORG + len(full)] = full
    J = lambda t: b'\x4e\xb9' + struct.pack('>I', t)
    b[0xBC8:0xBCE] = J(ent['dmg'])
    b[0xF72C:0xF732] = J(ent['bench'])
    b[0x36A0:0x36A6] = J(ent['init'])
    b[RES_DEFAULT] = 1                                  # RESERVES ENABLED by default
    struct.pack_into('>5H', b, 0x1C6CE, *chance)
    return ORG + len(full), {'code': [hex(ORG), hex(ORG + len(blob))], 'names': [hex(ORG + len(blob)), len(names)],
                             'reserve_records': [hex(rec_base), hex(rec_base + len(recs)), f'2 sides x {NTEAMS} teams x 24 slots x {GENS}'],
                             'entries': {k: hex(v) for k, v in ent.items()},
                             'hooks': ['$BC8 damage x MULT[DI]', '$F72C bench search + call-ups (RESERVES ENABLED only)',
                                       '$36A0 team record -> RAM copy', '$1C6CE fight chance', '$1C198 RESERVES default ENABLED'],
                             'damage_mult_8.8': [hex(m) for m in mult], 'fight_chance': [hex(c) for c in chance],
                             'fight_chance_before': [hex(c) for c in cur], 'reserve_examples': info}


if __name__ == '__main__':
    blob, ent = code(ORG, MULT, 0x301000)
    print(ent); print('\n'.join(listing(blob, ORG)))
