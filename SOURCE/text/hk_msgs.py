#!/usr/bin/env python3
"""Hockey message lists: root $1D404[group] -> table -> table -> list.
A list is: word attr, word count, count x long pointer to a 0-terminated
string. $F420 picks a random entry using the count, so a list can grow
by rebuilding it elsewhere and repointing every reference to it.
Text codes: } = opponent team name, { = own team name, [ / @ = other
names (see $F478: '@' (a5) name, '[' team name via a3, '{', '}')."""
import struct
U = lambda b, a: struct.unpack_from('>I', b, a)[0]
H = lambda b, a: struct.unpack_from('>H', b, a)[0]
TAB_LO, TAB_HI = 0x1D400, 0x1F0AC


def txt(b, v):
    e = b.index(b'\x00', v); return b[v:e].decode('latin1')


def is_list(b, a):
    if not (TAB_LO <= a < TAB_HI) or a & 1: return False
    n = H(b, a + 2)
    if not (1 <= n <= 12) or H(b, a) > 16: return False
    for k in range(n):
        p = U(b, a + 4 + 4 * k)
        if not (0x4D000 <= p < 0x70000): return False
    return True


def walk(b):
    """{list_addr: {'groups': set, 'attr', 'lines', 'refs': [table addrs pointing at it]}}"""
    lists = {}; seen = set()
    def visit(t, g, depth):
        if depth > 3 or (t, depth) in seen: return
        seen.add((t, depth))
        a = t
        for _ in range(64):
            v = U(b, a)
            if is_list(b, v):
                L = lists.setdefault(v, {'groups': set(), 'attr': H(b, v), 'lines': [txt(b, U(b, v + 4 + 4 * k)) for k in range(H(b, v + 2))]})
                L['groups'].add(g)
            elif TAB_LO <= v < TAB_HI and not v & 1 and depth < 3:
                visit(v, g, depth + 1)
            else:
                break
            a += 4
    for g in range(14):
        visit(U(b, 0x1D404 + 4 * g), g, 1)
    # every 4-aligned-or-even table word pointing to each list
    for v, L in lists.items():
        pat = struct.pack('>I', v); L['refs'] = []
        i = TAB_LO
        while True:
            i = b.find(pat, i, TAB_HI)
            if i < 0: break
            if i % 2 == 0: L['refs'].append(i)
            i += 2
    return lists


if __name__ == '__main__':
    import sys, collections
    b = open(sys.argv[1], 'rb').read(); lists = walk(b)
    by = collections.Counter(); lines = collections.Counter()
    for v, L in lists.items():
        k = tuple(sorted(L['groups'])); by[k] += 1; lines[k] += len(L['lines'])
    for k in sorted(by): print('groups', k, 'lists', by[k], 'lines', lines[k])
    print('total lists', len(lists), 'lines', sum(len(L['lines']) for L in lists.values()))
