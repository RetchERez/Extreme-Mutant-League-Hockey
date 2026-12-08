#!/usr/bin/env python3
"""Football speech text: index $94568 (count word at $94B24), 4-byte entries
(speaker, flags: low nibble = situation, high nibble = portrait/face, word =
byte offset into the decompressed text). Text = one LZSS stream at $94B28
(word = decompressed length, then Okumura LZSS: 4 KiB window filled with
spaces, start $FEE, flag bit 1 = literal, match = 12-bit pos + 4-bit len+3).
Decoder at $DA524; picker at $DAE90 (consecutive entries with the same
speaker+situation form a group; $FE5E counter mod group size picks one)."""
import struct
IDX, CNT, TXT = 0x94568, 0x94B24, 0x94B28


def lzss_dec(b, a, n=None):
    """The game ignores the leading word (it decodes up to the wanted offset);
    pass n to decode further than it says."""
    n = n or struct.unpack_from('>H', b, a)[0]; a += 2
    win = bytearray(b' ' * 4096); r = 0xFEE; out = bytearray(); flags = 0; bits = 0
    while len(out) < n:
        if bits == 0:
            flags = b[a]; a += 1; bits = 8
        bit = flags & 1; flags >>= 1; bits -= 1
        if bit:
            c = b[a]; a += 1; out.append(c); win[r] = c; r = (r + 1) & 0xFFF
        else:
            lo, hi = b[a], b[a + 1]; a += 2
            p = lo | ((hi & 0xF0) << 4); ln = (hi & 0xF) + 3
            for k in range(ln):
                c = win[(p + k) & 0xFFF]; out.append(c); win[r] = c; r = (r + 1) & 0xFFF
    return bytes(out[:n]), a


def lzss_enc(data):
    """Okumura-compatible encoder: 4 KiB window started at $FEE, lengths 3..18,
    greedy matches found with a hash chain over the text already emitted
    (sources never overlap the bytes being written)."""
    out = bytearray(struct.pack('>H', len(data) & 0xFFFF))
    heads = {}; n = len(data); i = 0
    def add(k):
        if k + 3 <= n: heads.setdefault(data[k:k + 3], []).append(k)
    while i < n:
        flagpos = len(out); out.append(0); flags = 0
        for bit in range(8):
            if i >= n: break
            best_len, best_j = 0, 0
            maxl = min(18, n - i)
            if maxl >= 3:
                for j in reversed(heads.get(data[i:i + 3], ())):
                    if i - j > 4096 - 19: break
                    l = 0; lim = min(maxl, i - j)
                    while l < lim and data[j + l] == data[i + l]: l += 1
                    if l > best_len:
                        best_len, best_j = l, j
                        if l == maxl: break
            if best_len >= 3:
                p = (0xFEE + best_j) & 0xFFF
                out += bytes([p & 0xFF, ((p >> 4) & 0xF0) | (best_len - 3)])
                for k in range(best_len): add(i + k)
                i += best_len
            else:
                flags |= 1 << bit; out.append(data[i]); add(i); i += 1
        out[flagpos] = flags
    return bytes(out)


def entries(b):
    n = struct.unpack_from('>H', b, CNT)[0]
    return [tuple(b[IDX + 4 * i:IDX + 4 * i + 2]) + (struct.unpack_from('>H', b, IDX + 4 * i + 2)[0],) for i in range(n)]


def text_at(t, off):
    return t[off:t.index(0, off)].decode('latin1')


if __name__ == '__main__':
    import sys
    b = open(sys.argv[1], 'rb').read()
    E = entries(b); need = max(e[2] for e in E) + 400
    t, end = lzss_dec(b, TXT, need)
    t = t[:t.index(0, max(e[2] for e in E)) + 1]
    print('header word', hex(struct.unpack_from('>H', b, TXT)[0]), 'real text bytes', len(t))
    print('decoded', len(t), 'compressed end', hex(end))
    for sp, fl, off in entries(b):
        print('%2d %2d f%d %5d |' % (sp, fl & 15, fl >> 4, off), text_at(t, off).replace('\r', '/'))
