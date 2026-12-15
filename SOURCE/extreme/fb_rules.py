#!/usr/bin/env python3
"""Football EXTREME rules (opt-in, build_v11.py football --extreme). Rules agent, 2026-12-11.

1. EXTREME Death Index.  The setup option DEATH INDEX is $FFFDAB (menu row 7, measured by
   pressing RIGHT on each row: tools/rules_make_states.py).  Its only use is the lookup
   $FFFDAE = table[$FFFDAB] at $BE17A / $BE748 / $BF358 (table $BB1EA, ROM bytes
   08 0A 0D 1E 01 = 2-Bloody, 3-Bone Breaking, 4-Slaughter, 5-Annihilation, 1-Rough; menu text
   pointers at $A7A92).  $FFFDAE is the damage multiplier in the game's hit routine $C2B3C:
   damage = dmg * mult * (impact speed + 4) / 16 + 1 (impact speed = actor+$73, set from the
   collision at $C2646/$C266E), killed (routine $C958C, state 17 at $C95D4) when damage >= the
   player's health (roster record +1); a player stops taking damage in a play once his
   damage this play (actor+$36) exceeds mult + 22 ($C2BBC).  Mines/explosions call it with
   dmg 16 ($CA028, $CF430), tackles with the tackler's +$6A + +$6D ($C2838), nasty audibles
   (mode $FD3D 25/26) with 1, with *2 at mult 8 and *16 at mult 1 ($C2B6C/$C2B78, so the
   Bloody and Rough values must stay 8 and 1).  Fire pits / chasms kill outright ($C3808).
   We raise the table values (Annihilation most).
2. More reserves.  RESERVES ($FFFDAA, menu row 6) OFF: every player is healed to full after
   every death and every play ($B1E7A, called from $BA444 and from $B1A70 at each kill), so the
   dead come back next play.  ON: dead stay dead, the bench heals +16 a play; the lineup
   builder $B1B74 fills each slot with $B1D38(team, position), which returns 0 when no living
   player of that position is free; empty slots leave the team short, and the game forfeits
   it ($D1EC2 -> $DBCBA -> 'Forfeit / Not enough Players Alive' $DCAA2) when slot 0 is empty
   or 6+ of slots 7-14 are.  Rosters are fixed in RAM (36 records of 20 bytes + ref per team at
   $FFE966 / $FFEC4A), so instead each team gets RESERVE_TOKENS fresh reserves: when $B1D38
   finds nobody, a dead record of that position is filled with a new full-health reserve
   (health from the ROM roster data the way $B1E7A computes it) and one token is used.
   The roster build also runs at halftime, so the tokens refill each half (dead stay dead).
   Measured (tools/rules_fullgame.py, qa/rules/fb_fullgame): at most 41 tokens used in a half;
   the clean ROM forfeits ('Not enough Players Alive') in every RESERVES-ON Annihilation game.
3. New names for reserves.  A roster record keeps its ROM entry (+$10: word name offset, long
   species/ratings) and depth +3 (0 = own entry, 1-3 = the game's own reserves sharing an entry,
   shown as name + suffix "us"/"it"/"er" from $B26B8 in blue labels).  A player's name is only ever
   made from the entry at two places, both with the record at hand: $BA166 (actor name +56 for the
   in-play messages, record a4) and $D810E (the "%s%s" name + suffix builder $D80B6, record a2,
   used by the substitution page and the coach screens).  Each refill by PICK gives the record a
   new name (src/extreme/reserve_names.py, never an original name): NAMEIDX (1 byte per record,
   74 bytes) holds 1-based name numbers from a per-team counter (home 1-60, away 61-120, so the
   two teams never share a name; after 60 refills a team starts its list again); the two hooks return that name
   (and an empty suffix) when it is set.  Cleared at the start of a game (roster build with
   quarter $FFE30C = 0, the same test the build uses to clear the stats), kept over halftime.
   Ratings, species (the pictures in the A/B/C boxes are the species' in-play sprites) and depth
   stay the dead player's.
Hooks (original bytes asserted):
  $B1CFC  jsr $B1D38  -> jsr PICK   (only caller of $B1D38)
  $B1A4E  jsr $B1AD0  -> jsr INIT   (end of the roster build $B16CA: tokens = RESERVE_TOKENS)
  $BA166  lea $D523,a1 / add.w (a3),a1 -> jsr NAME_PLAY + nop
  $D810E  lea $D523,a1 / add.w (a0),a1 -> jsr NAME_FMT + nop
  $BB1EA..$BB1EE  Death Index table (data)
"""
import struct, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'replay'))
from asm68k import Asm, listing

ORG, END = 0x200000, 0x210000            # Football ROM area owned by the rules agent
TOK = 0xFFF3C0                           # 2 bytes, reserve tokens per team (qa/RAM_CLAIMS.md)
NAMEIDX = 0xFFF3C4                       # 74 bytes: name number per roster record (2 teams x 37 records)
CNT = 0xFFF40E                           # 2 bytes: refills named per team, 0-60 (wraps)
ROST, RSZ, TEAMSZ = 0xFFE966, 20, 740    # roster records (team 1 at +740)
NAMEBASE = 0xD523
NNAMES = 120
TABLE = 0xBB1EA
TABLE_ORIG = bytes([0x08, 0x0A, 0x0D, 0x1E, 0x01])
TABLE_NEW = bytes([0x08, 0x0C, 0x10, 0x2A, 0x01])   # Bloody/Rough unchanged (nasty-audible checks); Annihilation 42 = about +30% deaths (user, 2026-12-13; 60 was too much)
RESERVE_TOKENS = 250                     # per team; 30 ran out in one high-DI half (qa/rules/fullgame)
HOOKS = {0xB1CFC: '4eb9000b1d38', 0xB1A4E: '4eb9000b1ad0'}
NAME_HOOKS = {0xBA166: '43f90000d523d2d3', 0xD810E: '43f90000d523d2d0'}


def code(org, tokens, ntab=0, empty=0):
    a = Asm(org); ent = {}
    ent['init'] = a.here()
    a.move('b', '#%d' % tokens, TOK); a.move('b', '#%d' % tokens, TOK + 1)
    a.tst('b', 0xFFE30C); a.br('bne', 'i_keep')          # quarter 0 = new game ($B16CA clears the stats then too)
    a.lea(NAMEIDX, 'a0'); a.moveq(2 * 37 - 1, 'd0')
    a.label('i_clr')
    a.clr('b', '(a0)+'); a.dbra('d0', 'i_clr')
    a.move('b', '#0', CNT); a.move('b', '#0', CNT + 1)
    a.label('i_keep')
    a.jmp(0xB1AD0)

    ent['pick'] = a.here()                # stack: ret, team.w, pos.w (as the caller pushed them)
    a.move('w', '$6(a7)', '-(a7)'); a.move('w', '$6(a7)', '-(a7)')
    a.jsr(0xB1D38)
    a.addq('l', 4, 'a7')
    a.move('l', 'a0', 'd0'); a.br('bne', 'out')
    a.moveq(0, 'd0'); a.move('w', '$4(a7)', 'd0')            # team 0/1
    a.lea(TOK, 'a1'); a.tst('b', '0(a1,d0.w)'); a.br('beq', 'none')
    a.move('l', 'd0', 'd1'); a.mulu('#740', 'd1')
    a.lea(0xFFE966, 'a0'); a.adda('l', 'd1', 'a0')
    a.lea(0xFFE8AD, 'a1'); a.moveq(0, 'd2'); a.move('b', '0(a1,d0.w)', 'd2')   # records in the team
    a.subq('w', 1, 'd2'); a.br('bmi', 'none')
    a.move('b', '$7(a7)', 'd1')                               # position
    a.label('loop')
    a.cmp('b', '(a0)', 'd1'); a.br('bne', 'next')
    a.tst('b', '$1(a0)'); a.br('bne', 'next')                # dead (health 0)
    a.tst('b', '$2(a0)'); a.br('bne', 'next')                # not already in the lineup
    a.move('l', '$10(a0)', 'a1'); a.move('l', '$2(a1)', 'd1')   # full health as $B1EB2: bits 20-23 << 4
    a.swap('d1'); a.shift('lsr', 'w', 4, 'd1'); a.andi('w', 15, 'd1'); a.shift('lsl', 'w', 4, 'd1')
    a.move('b', 'd1', '$1(a0)'); a.br('beq', 'none')
    a.move('b', '#1', '$2(a0)')                              # in the lineup, as $B1D78
    a.lea(TOK, 'a1'); a.subq('b', 1, '0(a1,d0.w)')
    a.move('l', 'a0', 'd1'); a.subi('l', ROST, 'd1')          # record number 0..73 (37 per team)
    a.raw(bytes.fromhex('82fc%04x' % RSZ))                    # divu.w #20,d1
    a.lea(CNT, 'a1'); a.move('b', '0(a1,d0.w)', 'd2'); a.addq('b', 1, 'd2')   # 1..60 per team, then again
    a.cmp('b', '#%d' % (NNAMES // 2), 'd2'); a.br('bls', 'p_n'); a.moveq(1, 'd2')
    a.label('p_n')
    a.move('b', 'd2', '0(a1,d0.w)')
    a.tst('w', 'd0'); a.br('beq', 'p_h'); a.addi('b', NNAMES // 2, 'd2')    # away team: names 61..120
    a.label('p_h')
    a.lea(NAMEIDX, 'a1'); a.move('b', 'd2', '0(a1,d1.w)')    # new name for this record
    a.rts()
    a.label('next')
    a.lea('$14(a0)', 'a0'); a.dbra('d2', 'loop')
    a.label('none')
    a.lea(0, 'a0')                       # placeholder replaced below by sub.l a0,a0
    a.label('out')
    a.rts()
    # ---- LOOK: d0 = record address -> Z clear and a1 = reserve name, or Z set. Uses d0, a1.
    a.label('look')
    a.andi('l', 0xFFFFFF, 'd0'); a.subi('l', ROST, 'd0'); a.br('bcs', 'l_no')
    a.cmpi('l', 2 * TEAMSZ, 'd0'); a.br('bcc', 'l_no')
    a.raw(bytes.fromhex('80fc%04x' % RSZ))                    # divu.w #20,d0
    a.swap('d0'); a.tst('w', 'd0'); a.br('bne', 'l_no'); a.swap('d0')
    a.lea(NAMEIDX, 'a1'); a.move('b', '0(a1,d0.w)', 'd0'); a.andi('w', 0xFF, 'd0'); a.br('beq', 'l_no')
    a.subq('w', 1, 'd0'); a.add('w', 'd0', 'd0'); a.add('w', 'd0', 'd0')
    a.lea(ntab, 'a1'); a.move('l', '0(a1,d0.w)', 'a1')
    a.moveq(1, 'd0'); a.rts()
    a.label('l_no')
    a.moveq(0, 'd0'); a.rts()
    # ---- NAME_PLAY ($BA166): a4 = record, a3 = entry; out a1 = name. d0 is reloaded at $BA172.
    ent['name_play'] = a.here()
    a.move('l', 'a4', 'd0'); a.br('bsr', 'look'); a.br('bne', 'np_r')
    a.lea(NAMEBASE, 'a1'); a.raw(bytes.fromhex('d2d3'))       # add.w (a3),a1
    a.label('np_r')
    a.rts()
    # ---- NAME_FMT ($D810E): a2 = record, a0 = entry, 4(a7) = suffix pushed at $D8106. d0/a0 free.
    ent['name_fmt'] = a.here()
    a.move('l', 'a2', 'd0'); a.br('bsr', 'look'); a.br('beq', 'nf_o')
    a.move('l', '#$%X' % empty, '$4(a7)')                   # no suffix on a reserve's own name
    a.rts()
    a.label('nf_o')
    a.lea(NAMEBASE, 'a1'); a.raw(bytes.fromhex('d2d0'))       # add.w (a0),a1
    a.rts()
    return a, ent


def orig_names(orig):
    """Every player name of the 19 ROM teams ($C560 + $AE*team, entries from +18, names at $D523 + offset)."""
    out = set()
    for t in range(19):
        for i in range(26):
            o = struct.unpack_from('>h', orig, 0xC560 + 0xAE * t + 18 + 6 * i)[0]
            out.add(orig[NAMEBASE + o:orig.index(b'\0', NAMEBASE + o)].decode('latin1'))
    return out


def apply(orig, b, tokens=RESERVE_TOKENS, table=TABLE_NEW):
    import reserve_names
    assert len(b) == 0x400000 and b[ORG:END] == b'\xff' * (END - ORG), 'rules area $200000-$20FFFF not free'
    assert orig[TABLE:TABLE + 5] == TABLE_ORIG and b[TABLE:TABLE + 5] == TABLE_ORIG
    for site, hx in HOOKS.items():
        assert orig[site:site + 6].hex() == hx and b[site:site + 6].hex() == hx, hex(site)
    for site, hx in NAME_HOOKS.items():
        assert orig[site:site + 8].hex() == hx and b[site:site + 8].hex() == hx, hex(site)
    names = reserve_names.pick(orig_names(orig), n=NNAMES, maxlen=8)
    a0, _ = code(ORG, tokens, 0, 0)
    n0 = len(a0.bytes())
    ntab = ORG + n0; strs = ntab + 4 * NNAMES
    sblob = bytearray(); ptrs = []
    for nm in names:
        ptrs.append(strs + len(sblob)); sblob += nm.encode('latin1') + b'\0'
    empty = strs + len(sblob); sblob += b'\0'
    a, ent = code(ORG, tokens, ntab, empty)
    blob = bytearray(a.bytes()); assert len(blob) == n0
    i = blob.find(bytes.fromhex('41f900000000'))        # lea 0,a0 -> sub.l a0,a0 ; nop ; nop
    assert i > 0 and blob.count(bytes.fromhex('41f900000000')) == 1
    blob[i:i + 6] = bytes.fromhex('91c84e714e71')
    data = b''.join(struct.pack('>I', p) for p in ptrs) + bytes(sblob)
    assert ORG + len(blob) + len(data) <= END
    b[ORG:ORG + len(blob)] = blob
    b[ORG + len(blob):ORG + len(blob) + len(data)] = data
    b[0xBA166:0xBA16E] = b'\x4e\xb9' + struct.pack('>I', ent['name_play']) + b'\x4e\x71'
    b[0xD810E:0xD8116] = b'\x4e\xb9' + struct.pack('>I', ent['name_fmt']) + b'\x4e\x71'
    b[TABLE:TABLE + 5] = table
    struct.pack_into('>I', b, 0xB1CFE, ent['pick']); struct.pack_into('>I', b, 0xB1A50, ent['init'])
    lst = listing(bytes(blob), ORG)
    return {'area': f'${ORG:06X}-${ORG + len(blob) + len(data) - 1:06X}', 'ram_tokens': f'${TOK:06X}-${TOK + 1:06X}',
            'ram_names': f'${NAMEIDX:06X}-${CNT + 1:06X}', 'names': names[:8] + ['...'], 'name_hooks': list(map(hex, NAME_HOOKS)),
            'death_index_table': {'addr': f'${TABLE:06X}', 'orig': TABLE_ORIG.hex(' '), 'new': bytes(table).hex(' ')},
            'reserve_tokens_per_team': tokens, 'hooks': {f'${k:06X}': v for k, v in HOOKS.items()},
            'entries': {k: f'${v:06X}' for k, v in ent.items()}, 'listing': lst}


if __name__ == '__main__':
    o = bytearray(0x400000); o[:] = b'\xff' * 0x400000
    a, ent = code(ORG, RESERVE_TOKENS, 0x201000, 0x201400)
    print(ent); print('\n'.join(listing(a.bytes(), ORG)))
