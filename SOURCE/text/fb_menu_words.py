#!/usr/bin/env python3
"""Football setup menu: PLAYOFFS -> BLOODBOWL, CONTINUE PLAYOFFS -> RESUME BLOODBOWL (user 2026-12-13;
CONTINUE BLOODBOWL would push the cursor's right skull off screen).
The two strings ($A7A00, $A7A09) are read only through the pointers at $A79E8 / $A79EC; the first new one is one letter
longer, so both live in their own ROM area and only the pointers change. The round names (Divisional Playoffs, League
Playoffs, The Mutant Bowl) and the score screen title are other strings and stay."""
import struct

AT = 0x242000
WORDS = ((0xA79E8, 0xA7A00, b'PLAYOFFS', b'BLOODBOWL'),
         (0xA79EC, 0xA7A09, b'CONTINUE PLAYOFFS', b'RESUME BLOODBOWL'))


def apply(orig, b):
    blob = b''.join(w[3] + b'\0' for w in WORDS)
    assert b[AT:AT + len(blob)] == b'\xff' * len(blob), 'menu word area not free'
    at = AT
    for ptr, old_at, old, new in WORDS:
        assert orig[ptr:ptr + 4] == b[ptr:ptr + 4] == struct.pack('>I', old_at)
        assert orig[old_at:old_at + len(old) + 1] == old + b'\0'
        b[at:at + len(new) + 1] = new + b'\0'
        struct.pack_into('>I', b, ptr, at); at += len(new) + 1
    return {'area': f'${AT:06X}-${at - 1:06X}', 'words': [w[3].decode() for w in WORDS]}
