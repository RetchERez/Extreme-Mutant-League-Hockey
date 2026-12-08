#!/usr/bin/env python3
"""XMLF/XMLH title screens: "EXTREME" above "MUTANT LEAGUE".

Hockey's title window plane covers the whole screen (regs 17/18), so the new
lettering goes in the window nametable; Football's plane A is the text layer,
re-sent each frame from its RAM copy $FF7EF8, so both copies are written.
Both are restored to their blank cells when the title ends.

Hockey (title picture at $30148, plane B):
  * the old MUTANT LEAGUE and TM tiles in the picture map are blanked;
  * $13BE  jsr $1407e      -> jsr HK_IN  (upload tiles to VRAM $7800 and window
                               rows 0-7 at $F000, then jmp $1407e)
  * $140A  lea $30148,a5   -> jsr HK_OUT (window rows 0-7 back to $8000, then lea, rts)
Football (credits routine $BDBD6, title page = its first loop):
  * $BDCAA move.w #4,6(a7) -> jsr FB_IN  (CRAM line 3 colours 1-5 = logo reds via
                               the game's own $C60FE, tiles to VRAM $A000, plane A
                               rows 0-5 at $E000 and its RAM copy, then the replaced move, rts)
  * $BDDA2 lea $10(a2),a2 / moveq #0,d4 -> jsr FB_OUT (clear rows, replaced code)
  * $BDECC addq.l #8,a7 / movem.l (a7)+,d3-d4/a2-a5 -> jmp FB_EXIT (clear rows,
                               replaced code, rts)  [button skips land here]
All VDP writes run with interrupts masked. Hooks were checked byte-for-byte
against the clean ROMs before patching.

68000 code is hand-encoded below (no assembler in this project); every opcode
is listed next to its mnemonic.
"""
import struct
import numpy as np
import hk_pic as hp, hk_compose as hc, logo_art as la

W = lambda v: struct.pack('>H', v & 0xFFFF)
L = lambda v: struct.pack('>I', v & 0xFFFFFFFF)


def vdp_write_cmd(addr):
    return 0x40000000 | ((addr & 0x3FFF) << 16) | (addr >> 14)


# ---- code fragments -------------------------------------------------------
SAVE = W(0x40E7) + W(0x007C) + W(0x0700) + W(0x48E7) + W(0xC0C0)    # move.w sr,-(a7); ori #$700,sr; movem.l d0-d1/a0-a1,-(a7)
REST = W(0x4CDF) + W(0x0303) + W(0x46DF)                            # movem.l (a7)+,d0-d1/a0-a1; move.w (a7)+,sr
LEA_VDP = W(0x41F9) + L(0xC00000)                                   # lea $C00000,a0


def copy_block(src, vram, longs):
    """lea src,a1; move.l #cmd,4(a0); move.w #n-1,d0; 1: move.l (a1)+,(a0); dbra d0,1b"""
    return (W(0x43F9) + L(src) + W(0x217C) + L(vdp_write_cmd(vram)) + W(0x0004)
            + W(0x303C) + W(longs - 1) + W(0x2099) + W(0x51C8) + W(0xFFFC))


def clear_block(vram, longs, fill):
    """move.l #fill,d1; move.l #cmd,4(a0); move.w #n-1,d0; 1: move.l d1,(a0); dbra d0,1b"""
    return (W(0x223C) + L(fill) + W(0x217C) + L(vdp_write_cmd(vram)) + W(0x0004) + W(0x303C) + W(longs - 1)
            + W(0x2081) + W(0x51C8) + W(0xFFFC))


def ram_copy(src, dst, longs):
    """lea src,a1; lea dst,a0; move.w #n-1,d0; 1: move.l (a1)+,(a0)+; dbra d0,1b  (clobbers a0: reload VDP after)"""
    return W(0x43F9) + L(src) + W(0x41F9) + L(dst) + W(0x303C) + W(longs - 1) + W(0x20D9) + W(0x51C8) + W(0xFFFC)


def ram_fill(dst, longs, fill):
    """lea dst,a0; move.l #fill,d1; move.w #n-1,d0; 1: move.l d1,(a0)+; dbra d0,1b"""
    return W(0x41F9) + L(dst) + W(0x223C) + L(fill) + W(0x303C) + W(longs - 1) + W(0x20C1) + W(0x51C8) + W(0xFFFC)


def set_cram(idx, color):
    """move.w #color,-(a7); move.w #idx,-(a7); jsr $C60FE; addq.l #4,a7 (Football palette setter)"""
    return W(0x3F3C) + W(color) + W(0x3F3C) + W(idx) + W(0x4EB9) + L(0xC60FE) + W(0x588F)


def put(b, at, data):
    b[at:at + len(data)] = data
    return at + len(data)


def check(b, at, hexbytes):
    assert bytes(b[at:at + len(hexbytes) // 2]).hex() == hexbytes, (hex(at), bytes(b[at:at + 8]).hex())


# ---- hockey ---------------------------------------------------------------
HK_TILE_VRAM, HK_WINDOW, HK_BLANK = 0x7800, 0xF000, 0x8000   # the title's window covers the whole screen (regs 17/18), so it hides plane A


def hockey(b, base):
    """Patch a Hockey build in place; new data and code go at `base`."""
    check(b, 0x13BE, '4eb90001407e'); check(b, 0x140A, '4bf900030148')
    p, A, m = hc.layers(bytes(b))
    assert HK_TILE_VRAM // 32 + 200 < 0x500
    amap, tiles = hp.encode(A, HK_TILE_VRAM // 32)                  # 8 x 40 cells, line 1, high priority
    assert len(tiles) // 32 <= (0xA000 - HK_TILE_VRAM) // 32
    full = np.full((8, 64), HK_BLANK, np.int64); full[:, :40] = amap   # window rows are 64 cells wide in H40
    mapbytes = b''.join(W(int(v)) for v in full.flatten())
    # picture map edit (old lettering and TM tiles blanked), in place
    for cy in range(8):
        for cx in range(40):
            struct.pack_into('>H', b, 0x30154 + (cy * 40 + cx) * 2, int(m[cy, cx]))
    at = base
    t_at = at; at = put(b, at, tiles)
    m_at = at; at = put(b, at, mapbytes)
    at = (at + 1) & ~1
    hk_in = at
    at = put(b, at, SAVE + LEA_VDP + copy_block(t_at, HK_TILE_VRAM, len(tiles) // 4)
             + copy_block(m_at, HK_WINDOW, len(mapbytes) // 4) + REST + W(0x4EF9) + L(0x1407E))
    hk_out = at
    at = put(b, at, SAVE + LEA_VDP + clear_block(HK_WINDOW, len(mapbytes) // 4, HK_BLANK * 0x10001) + REST
             + W(0x4BF9) + L(0x30148) + W(0x4E75))
    put(b, 0x13BE, W(0x4EB9) + L(hk_in))
    put(b, 0x140A, W(0x4EB9) + L(hk_out))
    return at, {'tiles': len(tiles) // 32, 'code_in': hex(hk_in), 'code_out': hex(hk_out), 'data': hex(base)}


# ---- football -------------------------------------------------------------
FB_TILE_VRAM, FB_PLANE_A, FB_ROWS, FB_Y = 0xA000, 0xE000, 6, 9
FB_SHADOW, FB_BLANK = 0xFF7EF8, 0x0780   # plane A is the text layer: RAM copy re-sent by the game; blank = font space
FB_LINE3 = [(0x31, 0x00E), (0x32, 0x00A), (0x33, 0x006), (0x34, 0x002), (0x35, 0xEEE)]   # = Hockey logo reds + white


def football_layer(hockey_rom):
    """EXTREME (same lettering as Hockey) on a 40x6-cell layer, palette line 3 colours 1-5."""
    p = hp.read(hockey_rom); idx = hp.render(p)
    Lg = np.where((idx[:64] >= 16) & (idx[:64] < 32), idx[:64], 0)
    ex, _ = la.build(Lg)
    ys = np.where(ex.any(1))[0]; ex = ex[ys.min():ys.max() + 1]
    F = np.zeros((FB_ROWS * 8, 320), np.int16); x0 = (320 - ex.shape[1]) // 2
    F[FB_Y:FB_Y + ex.shape[0], x0:x0 + ex.shape[1]] = ex
    return np.where(F > 0, F - 16 + 48, 0)


LAYER_FILE = __import__('pathlib').Path(__file__).resolve().parent / 'football_extreme_layer.npy'


def football(b, base):
    """Uses the stored EXTREME layer (made once from the Hockey logo by
    `python title_patch.py make-layer CLEAN_MLH`), so Football builds alone."""
    check(b, 0xBDCAA, '3f7c00040006'); check(b, 0xBDDA2, '45ea00107800'); check(b, 0xBDECC, '508f4cdf3c184e75')
    F = np.load(LAYER_FILE)
    amap, tiles = hp.encode(F, FB_TILE_VRAM // 32)
    full = np.full((FB_ROWS, 64), FB_BLANK, np.int64)
    for cy in range(FB_ROWS):
        for cx in range(40):
            if F[cy * 8:cy * 8 + 8, cx * 8:cx * 8 + 8].any(): full[cy, cx] = amap[cy, cx]
    mapbytes = b''.join(W(int(v)) for v in full.flatten())
    at = base
    t_at = at; at = put(b, at, tiles)
    m_at = at; at = put(b, at, mapbytes)
    at = (at + 1) & ~1
    fb_in = at
    code = W(0x48E7) + W(0xC0C0)                                     # movem.l d0-d1/a0-a1,-(a7)
    for i, c in FB_LINE3:
        code += set_cram(i, c)
    code += W(0x4CDF) + W(0x0303)                                    # movem.l (a7)+,d0-d1/a0-a1
    code += SAVE + ram_copy(m_at, FB_SHADOW, len(mapbytes) // 4)
    code += LEA_VDP + copy_block(t_at, FB_TILE_VRAM, len(tiles) // 4) + copy_block(m_at, FB_PLANE_A, len(mapbytes) // 4) + REST
    code += W(0x3F7C) + W(0x0004) + W(0x000A) + W(0x4E75)            # move.w #4,$a(a7) (= caller's 6(a7)); rts
    at = put(b, at, code)
    clear = (SAVE + ram_fill(FB_SHADOW, len(mapbytes) // 4, FB_BLANK * 0x10001)
             + LEA_VDP + clear_block(FB_PLANE_A, len(mapbytes) // 4, FB_BLANK * 0x10001) + REST)
    fb_out = at
    at = put(b, at, clear + W(0x45EA) + W(0x0010) + W(0x7800) + W(0x4E75))      # lea $10(a2),a2; moveq #0,d4; rts
    fb_exit = at
    at = put(b, at, clear + W(0x508F) + W(0x4CDF) + W(0x3C18) + W(0x4E75))      # addq.l #8,a7; movem.l (a7)+,d3-d4/a2-a5; rts
    put(b, 0xBDCAA, W(0x4EB9) + L(fb_in))
    put(b, 0xBDDA2, W(0x4EB9) + L(fb_out))
    put(b, 0xBDECC, W(0x4EF9) + L(fb_exit) + W(0x4E71))             # jmp FB_EXIT; nop (old rts, unreachable)
    return at, {'tiles': len(tiles) // 32, 'code_in': hex(fb_in), 'code_out': hex(fb_out), 'code_exit': hex(fb_exit), 'data': hex(base)}


if __name__ == '__main__':
    import sys
    if sys.argv[1] == 'make-layer':
        np.save(LAYER_FILE, football_layer(open(sys.argv[2], 'rb').read()).astype(np.int16)); print('wrote', LAYER_FILE)
