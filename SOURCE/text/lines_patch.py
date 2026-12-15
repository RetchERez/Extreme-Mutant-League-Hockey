#!/usr/bin/env python3
"""More coach and ref lines (opt-in, build_v11.py --lines). Text in new_lines.py.

HOCKEY: message lists are (attr word, count word, count x string pointer); the
picker $F420 draws a random index below the count at run time. Each list that
gets new lines is rebuilt in free ROM (old pointers first, new after) and every
table word that pointed at the old list is repointed. Coach lists sit in the
situation tables at $1D4D0 (31 situations x 8 coach slots); the new-ref list
is $1EFDC (pointer at $1EFD4).

FOOTBALL: index $94568 (4-byte entries: situation, face<<4 | speaker, word =
byte offset into the decoded text; count word $94B24) and one LZSS stream at
$94B28 (decoder $DA524, which decodes from the start up to the wanted offset).
The picker $DAE90 takes the first run of consecutive entries with the same
situation and speaker, so new entries go right after their run. The text is
decoded, new strings are appended, the stream is re-encoded and the index,
count and stream are moved to free ROM; the code operands that named them are
repointed ($DAEA0 lea, $DAEA6 move.w, four pea $94B28).
"""
import struct
import fb_msgs
import new_lines as NL

U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]
U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
MAXLEN = 160          # longest originals: Hockey 191, Football ~200 characters
OK_CHARS = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789 .,!?'-:\"(){}~")


def check_text(s, codes):
    assert len(s) <= MAXLEN, (len(s), s)
    bad = set(s) - OK_CHARS
    assert not bad, (bad, s)
    for c in '{}~':
        if c in s:
            assert c in codes, (c, s)


# ---------------------------------------------------------------- hockey
HK_SIT = 0x1D4D0
HK_REF_PTR = 0x1EFD4
TAB_LO, TAB_HI = 0x1D400, 0x1F0AC


def hockey(b, base, limit):
    a = base
    strings = {}
    def put_str(s):
        nonlocal a
        check_text(s, '{}')
        enc = s.encode('ascii') + b'\x00'
        assert b[a:a + len(enc)] == b'\xff' * len(enc)
        b[a:a + len(enc)] = enc; p = a; a += len(enc)
        return p
    jobs = []                                              # (old list, new lines)
    for (sit, coach), lines in sorted(NL.HOCKEY.items()):
        assert 0 <= sit < 31 and 0 <= coach < 8
        jobs.append((U32(b, HK_SIT + 32 * sit + 4 * coach), lines, f'coach s{sit} c{coach}'))
    jobs.append((U32(b, HK_REF_PTR), NL.HOCKEY_REF, 'new ref'))
    assert len({j[0] for j in jobs}) == len(jobs), 'two keys share one list'
    report = []; ptrs = {}
    for old, lines, name in jobs:
        ptrs[old] = [put_str(s) for s in lines]
    if a & 1: a += 1
    for old, lines, name in jobs:
        attr, n = U16(b, old), U16(b, old + 2)
        oldp = [U32(b, old + 4 + 4 * k) for k in range(n)]
        allp = oldp + ptrs[old]
        blk = struct.pack('>HH', attr, len(allp)) + b''.join(struct.pack('>I', p) for p in allp)
        assert b[a:a + len(blk)] == b'\xff' * len(blk)
        b[a:a + len(blk)] = blk; new = a; a += len(blk)
        # repoint every table word naming the old list
        refs = []; i = TAB_LO; pat = struct.pack('>I', old)
        while True:
            i = bytes(b).find(pat, i, TAB_HI)
            if i < 0: break
            if i % 2 == 0: refs.append(i)
            i += 2
        assert refs, hex(old)
        for r in refs: struct.pack_into('>I', b, r, new)
        assert len(allp) >= 3 or name == 'new ref'
        report.append({'list': name, 'old': hex(old), 'new': hex(new), 'lines_before': n, 'lines_after': len(allp), 'refs': [hex(r) for r in refs]})
    assert a <= limit
    return a, {'lists': len(report), 'new_lines': sum(r['lines_after'] - r['lines_before'] for r in report), 'detail': report}


# ---------------------------------------------------------------- football
FB_OPERANDS = {0xDAEA0: fb_msgs.IDX, 0xDAEA6: fb_msgs.CNT,
               0xBB810: fb_msgs.TXT, 0xDC606: fb_msgs.TXT, 0xDC742: fb_msgs.TXT, 0xDC852: fb_msgs.TXT}


def football(b, base, limit):
    for at, v in FB_OPERANDS.items():
        assert U32(b, at) == v, hex(at)
    E = fb_msgs.entries(b)
    last = max(e[2] for e in E)
    text, _ = fb_msgs.lzss_dec(b, fb_msgs.TXT, last + 400)
    text = bytearray(text[:text.index(0, last) + 1])
    # 2026-12-14: defense Nasty Audible C is Apocalypse now (src/extreme/apocalypse.py); Kill Ref is offense C only.
    # The six original kill-the-ref lines (situation 17) say "Nasty Audible C": add " on offense". Later offsets shift.
    edited = 0
    for i in sorted(range(len(E)), key=lambda i: -E[i][2]):         # from the last string back: earlier offsets stay valid
        sit, fl, off = E[i]
        if sit != 17: continue
        end = text.index(0, off); j = bytes(text[off:end]).find(b'Nasty Audible C')
        assert j >= 0 and bytes(text[off:end]).count(b'Nasty Audible C') == 1, text[off:end]
        ins = b' on offense'; at = off + j + len(b'Nasty Audible C')
        text[at:at] = ins; edited += 1
        E = [(s2, f2, o2 + len(ins) if o2 > off else o2) for (s2, f2, o2) in E]
    assert edited == 6 and bytes(text).count(b'Nasty Audible C') == 6 == bytes(text).count(b'Nasty Audible C on offense')
    last = max(e[2] for e in E)
    # first run of each (situation, speaker) key
    runs = {}
    for i, (sit, fl, off) in enumerate(E):
        k = (sit, fl & 15)
        if k in runs and runs[k][1] == i - 1: runs[k][1] = i
        elif k not in runs: runs[k] = [i, i]
    new_after = {}
    report = []
    for (sit, sp), lines in sorted(NL.FOOTBALL.items()):
        assert (sit, sp) in runs, (sit, sp)
        s0, s1 = runs[(sit, sp)]
        face = E[s0][1] & 0xF0
        add = []
        for s in lines:
            check_text(s, '~')
            off = len(text); assert off < 0x10000
            text += s.encode('ascii') + b'\x00'
            add.append((sit, face | sp, off))
        new_after[s1] = add
        report.append({'situation': sit, 'speaker': sp, 'lines_before': s1 - s0 + 1, 'lines_after': s1 - s0 + 1 + len(add)})
    E2 = []
    for i, e in enumerate(E):
        E2.append(e); E2 += new_after.get(i, [])
    comp = fb_msgs.lzss_enc(bytes(text))
    # round trip
    chk, _ = fb_msgs.lzss_dec(comp, 0, len(text))
    assert chk == bytes(text)
    a = base
    idx = a; blob = b''.join(struct.pack('>BBH', *e) for e in E2); a += len(blob)
    cnt = a; blob += struct.pack('>H', len(E2)); a += 2
    if a & 1: a += 1; blob += b'\xff'
    txt = a; blob += comp; a += len(comp)
    assert a <= limit and b[base:a] == b'\xff' * (a - base)
    b[base:a] = blob
    for at, v in FB_OPERANDS.items():
        struct.pack_into('>I', b, at, {fb_msgs.IDX: idx, fb_msgs.CNT: cnt, fb_msgs.TXT: txt}[v])
    # Original bug in the halftime margin speech ($DC8DC): the "losing by more
    # than 10" test subtracts 10 from our score (always true when behind) and
    # both branches pass situation 7, so situation 8 (losing big) never shows.
    # Mirror the lead test: our score + 10 < theirs -> 8, otherwise 7.
    assert bytes(b[0xDC998:0xDC9B4]).hex() == '04840000000ab8856c0a70002e803f3c0007600870002e803f3c0007'
    b[0xDC998:0xDC99A] = b'\x06\x84'                     # subi.l #10,d4 -> addi.l #10,d4
    b[0xDC9A8:0xDC9AA] = b'\x00\x08'                     # fall-through branch: situation 8
    return a, {'halftime_far_behind_fix': '$DC998 addi, $DC9A8 = 8','index': hex(idx), 'count': hex(cnt), 'text': hex(txt), 'entries_before': len(E), 'entries_after': len(E2),
               'text_bytes_before': len(text) - sum(len(s) + 1 for v in NL.FOOTBALL.values() for s in v), 'text_bytes_after': len(text),
               'stream_bytes': len(comp), 'new_lines': len(E2) - len(E), 'groups': report}
