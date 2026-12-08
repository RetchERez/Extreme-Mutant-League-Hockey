#!/usr/bin/env python3
"""Tiny 68000 encoder for the few instructions the replay patches need.

No assembler is installed in this project, so code is built from these
helpers and then checked by disassembling the result with capstone
(`listing()`); builds assert that the listing matches the intended mnemonics.

Operands are strings:  d0-d7, a0-a7, (a0), (a0)+, -(a7), $10(a0), #imm,
abs addresses as ints (always absolute long).  Branch targets are label names.
"""
import struct, re

W = lambda v: struct.pack('>H', v & 0xFFFF)
L = lambda v: struct.pack('>I', v & 0xFFFFFFFF)
SIZE = {'b': 0, 'w': 1, 'l': 2}
MOVE_SIZE = {'b': 1, 'w': 3, 'l': 2}
CC = {'bra': 0, 'bsr': 1, 'bhi': 2, 'bls': 3, 'bcc': 4, 'bcs': 5, 'bne': 6, 'beq': 7,
      'bpl': 10, 'bmi': 11, 'bge': 12, 'blt': 13, 'bgt': 14, 'ble': 15}


def ea(op, size='w'):
    """-> (mode, reg, extension bytes)"""
    if isinstance(op, int):
        return 7, 1, L(op)
    op = op.strip()
    if re.fullmatch(r'd[0-7]', op): return 0, int(op[1]), b''
    if re.fullmatch(r'a[0-7]', op): return 1, int(op[1]), b''
    if re.fullmatch(r'\(a[0-7]\)', op): return 2, int(op[2]), b''
    if re.fullmatch(r'\(a[0-7]\)\+', op): return 3, int(op[2]), b''
    if re.fullmatch(r'-\(a[0-7]\)', op): return 4, int(op[3]), b''
    m = re.fullmatch(r'(-?\$?[0-9a-fA-F]*)\(a([0-7]),([da])([0-7])\.([wl])\)', op)
    if m:   # (d8,An,Xn.size) written as d8(aN,dM.w)
        d8 = num(m.group(1)) if m.group(1) else 0
        ext = ((m.group(3) == 'a') << 15) | (int(m.group(4)) << 12) | ((m.group(5) == 'l') << 11) | (d8 & 0xFF)
        return 6, int(m.group(2)), W(ext)
    m = re.fullmatch(r'(-?\$?[0-9a-fA-F]+)\(a([0-7])\)', op)
    if m:
        return 5, int(m.group(2)), W(num(m.group(1)))
    if op.startswith('#'):
        v = num(op[1:])
        return 7, 4, (L(v) if size == 'l' else W(v & (0xFF if size == 'b' else 0xFFFF)))
    raise ValueError(op)


def num(s):
    s = s.strip(); neg = s.startswith('-'); s = s.lstrip('-')
    v = int(s[1:], 16) if s.startswith('$') else int(s, 0)
    return -v if neg else v


class Asm:
    def __init__(self, org):
        self.org = org; self.items = []; self.labels = {}

    def here(self):
        return self.org + sum(len(i) if isinstance(i, bytes) else 4 for i in self.items)

    def label(self, name):
        self.labels[name] = self.here()

    def raw(self, b):
        self.items.append(bytes(b))

    # ---- instructions
    def move(self, sz, src, dst):
        sm, sr, sx = ea(src, sz); dm, dr, dx = ea(dst, sz)
        self.raw(W((MOVE_SIZE[sz] << 12) | (dr << 9) | (dm << 6) | (sm << 3) | sr) + sx + dx)

    def moveq(self, v, d):
        self.raw(W(0x7000 | (int(d[1]) << 9) | (v & 0xFF)))

    def clr(self, sz, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x4200 | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def tst(self, sz, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x4A00 | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def cmp(self, sz, src, d):
        m, r, x = ea(src, sz); self.raw(W(0xB000 | (int(d[1]) << 9) | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def cmpi(self, sz, v, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x0C00 | (SIZE[sz] << 6) | (m << 3) | r) + ea('#%d' % v, sz)[2] + x)

    def andi(self, sz, v, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x0200 | (SIZE[sz] << 6) | (m << 3) | r) + ea('#%d' % v, sz)[2] + x)

    def or_(self, sz, src, d):
        m, r, x = ea(src, sz); self.raw(W(0x8000 | (int(d[1]) << 9) | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def add(self, sz, src, d):
        m, r, x = ea(src, sz); self.raw(W(0xD000 | (int(d[1]) << 9) | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def sub(self, sz, src, d):
        m, r, x = ea(src, sz); self.raw(W(0x9000 | (int(d[1]) << 9) | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def addq(self, sz, q, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x5000 | ((q & 7) << 9) | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def subq(self, sz, q, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x5100 | ((q & 7) << 9) | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def lea(self, src, a):
        m, r, x = ea(src); self.raw(W(0x41C0 | (int(a[1]) << 9) | (m << 3) | r) + x)

    def jsr(self, addr):
        self.raw(W(0x4EB9) + L(addr))

    def jmp(self, addr):
        self.raw(W(0x4EF9) + L(addr))

    def rts(self):
        self.raw(W(0x4E75))

    def nop(self):
        self.raw(W(0x4E71))

    def movem_push(self, mask_d, mask_a):
        """movem.l regs,-(a7); masks are bit n = dn / an"""
        m = 0
        for i in range(8):
            if mask_d >> i & 1: m |= 1 << (15 - i)
            if mask_a >> i & 1: m |= 1 << (7 - i)
        self.raw(W(0x48E7) + W(m))

    def movem_pop(self, mask_d, mask_a):
        self.raw(W(0x4CDF) + W(mask_d | (mask_a << 8)))

    def br(self, cc, target):
        self.items.append(('b', CC[cc], target, self.here()))

    def dbra(self, d, target):
        self.items.append(('db', int(d[1]), target, self.here()))

    # ---- more instructions (fight gore)
    def adda(self, sz, src, a):
        m, r, x = ea(src, sz); self.raw(W((0xD0C0 if sz == 'w' else 0xD1C0) | (int(a[1]) << 9) | (m << 3) | r) + x)

    def suba(self, sz, src, a):
        m, r, x = ea(src, sz); self.raw(W((0x90C0 if sz == 'w' else 0x91C0) | (int(a[1]) << 9) | (m << 3) | r) + x)

    def cmpa(self, sz, src, a):
        m, r, x = ea(src, sz); self.raw(W((0xB0C0 if sz == 'w' else 0xB1C0) | (int(a[1]) << 9) | (m << 3) | r) + x)

    def shift(self, kind, sz, n, d):
        """kind: asl asr lsl lsr rol ror; immediate count 1-8 on a data register"""
        t = {'as': 0, 'ls': 1, 'ro': 3}[kind[:2]]; left = kind[-1] == 'l'
        self.raw(W(0xE000 | ((n & 7) << 9) | (left << 8) | (SIZE[sz] << 6) | (t << 3) | int(d[1])))

    def ext(self, sz, d):
        self.raw(W((0x4880 if sz == 'w' else 0x48C0) | int(d[1])))

    def swap(self, d):
        self.raw(W(0x4840 | int(d[1])))

    def neg(self, sz, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x4400 | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def mulu(self, src, d):
        m, r, x = ea(src, 'w'); self.raw(W(0xC0C0 | (int(d[1]) << 9) | (m << 3) | r) + x)

    def muls(self, src, d):
        m, r, x = ea(src, 'w'); self.raw(W(0xC1C0 | (int(d[1]) << 9) | (m << 3) | r) + x)

    def addi(self, sz, v, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x0600 | (SIZE[sz] << 6) | (m << 3) | r) + ea('#%d' % v, sz)[2] + x)

    def subi(self, sz, v, dst):
        m, r, x = ea(dst, sz); self.raw(W(0x0400 | (SIZE[sz] << 6) | (m << 3) | r) + ea('#%d' % v, sz)[2] + x)

    def and_(self, sz, src, d):
        m, r, x = ea(src, sz); self.raw(W(0xC000 | (int(d[1]) << 9) | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def eor(self, sz, d, dst):
        m, r, x = ea(dst, sz); self.raw(W(0xB100 | (int(d[1]) << 9) | (SIZE[sz] << 6) | (m << 3) | r) + x)

    def bset(self, bit, dst):
        m, r, x = ea(dst, 'b'); self.raw(W(0x08C0 | (m << 3) | r) + W(bit) + x)

    def bclr(self, bit, dst):
        m, r, x = ea(dst, 'b'); self.raw(W(0x0880 | (m << 3) | r) + W(bit) + x)

    def btst(self, bit, dst):
        m, r, x = ea(dst, 'b'); self.raw(W(0x0800 | (m << 3) | r) + W(bit) + x)

    def jsr_a(self, a):
        self.raw(W(0x4E90 | int(a[1])))

    # ---- output
    def bytes(self):
        out = b''
        for it in self.items:
            if isinstance(it, bytes):
                out += it; continue
            kind, v, tgt, at = it
            disp = self.labels[tgt] - (at + 2)
            assert -32768 <= disp < 32768
            out += W((0x6000 | (v << 8)) if kind == 'b' else (0x51C8 | v)) + W(disp)
        return out


def listing(code, org):
    import capstone
    md = capstone.Cs(capstone.CS_ARCH_M68K, capstone.CS_MODE_BIG_ENDIAN | capstone.CS_MODE_M68K_000)
    out = []; a = 0
    while a < len(code):
        ins = next(md.disasm(code[a:a + 12], org + a), None)
        assert ins is not None, hex(org + a)
        out.append(f'{org + a:06X}: {ins.mnemonic} {ins.op_str}'); a += ins.size
    return out
