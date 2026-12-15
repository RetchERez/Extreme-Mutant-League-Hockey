#!/usr/bin/env python3
"""XMLF/XMLH builder: the core gore base with a per-frame cap on ADDED pieces.

Runs the unchanged core gore builders (src/v1_0) from the clean ROM, then for every
modified death frame sets the piece count to original_count + min(added, cap).
Core gore builders always append added pieces after the original pieces, so a cap
only removes the LAST-listed debris; original body pieces are never touched.
Caps exist because QA (the project QA notes, section 5) showed added
pieces can push a busy frame past its budget and shift game timing.

usage:
  python SOURCE/build.py football CLEAN_MLF OUT.md MANIFEST.json --cap N
  python SOURCE/build.py hockey   CLEAN_MLH OUT.md MANIFEST.json --cap-skeleton N --cap-robot N --cap-troll N --cap-goalie N
Caps may be 'all' (= core gore behaviour). Output is deterministic.
"""
import argparse, hashlib, json, struct, sys, tempfile, zlib, importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
HITBLOOD = {'on': False}   # set by --hitblood
STAINS = {'on': False}                                         # --stains (src/extreme/stains.py)
MENULOGO = {'on': False}   # set by --menulogo (Hockey)
V10 = HERE / 'v1_0'
sys.path.insert(0, str(V10))
U16 = lambda b, a: struct.unpack_from('>H', b, a)[0]
U32 = lambda b, a: struct.unpack_from('>I', b, a)[0]


def cap_val(s):
    return None if s == 'all' else int(s)


def load(name):
    spec = importlib.util.spec_from_file_location(name, V10 / f'{name}.py')
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


# ---------------------------------------------------------------- football
def football(src, out, manifest, cap, blood=False, blood_cap=None, title=False, replay=False, lines=False):
    orig = Path(src).read_bytes(); assert zlib.crc32(orig) == 0xDCE29C9D
    with tempfile.TemporaryDirectory() as d:
        v94 = load('build_xmlf_v094')
        v94.build(src, f'{d}/v10.md', f'{d}/v10.json')
        b = bytearray(Path(f'{d}/v10.md').read_bytes())
    assert zlib.crc32(b) == 0xAAB8EF13, 'core gore base reproduction failed'
    frames = []
    for g in range(4):
        rec = U32(orig, 0x509f8 + 4 * g)
        fo, po = U32(orig, rec + 14), U32(orig, rec + 18)
        fn, pn = U32(b, rec + 14), U32(b, rec + 18)
        for i in range((po - fo) // 4):
            so, co = U16(orig, fo + 4 * i), U16(orig, fo + 4 * i + 2)
            sn, cn = U16(b, fn + 4 * i), U16(b, fn + 4 * i + 2)
            if cn == co:
                continue
            assert b[pn + 6 * sn:pn + 6 * (sn + co)] == orig[po + 6 * so:po + 6 * (so + co)]
            added = cn - co
            keep = added if cap is None else min(added, cap)
            struct.pack_into('>H', b, fn + 4 * i + 2, co + keep)
            frames.append({'group': g, 'frame_index': i, 'original': co, 'added_v10': added, 'added_kept': keep})
    sys.path.insert(0, str(HERE / 'fixes')); import fb_parts     # body-part count fixes 
    parts_report = fb_parts.apply(orig, b)
    blood_report = None
    if blood:
        import blood_football
        od = json.loads((HERE / 'data' / 'mlf_state_offsets.json').read_text())['offsets']
        offs = {int(g): {int(s): v for s, v in d.items()} for g, d in od.items()}
        end, blood_report = blood_football.apply(orig, b, 0x340000, offs, blood_cap)
        assert end < 0x3C0000
    title_report = None
    if title:
        sys.path.insert(0, str(HERE / 'title')); import title_patch
        assert len(b) == 0x400000 and b[0x3C0000:0x3D0000] == b'\xff' * 0x10000
        end, title_report = title_patch.football(b, 0x3C0000)
        assert end < 0x3D0000
    replay_report = None
    if replay:
        sys.path.insert(0, str(HERE / 'replay')); import fb_autoreplay
        assert len(b) == 0x400000
        end, replay_report = fb_autoreplay.apply(b, 0x3D0000, slow=6, before=28, after=34)   # ~5-6 s of 1/6-speed replay (user: 5-8 s)
        assert end < 0x3E0000
    lines_report = None
    if lines:
        sys.path.insert(0, str(HERE / 'text')); import lines_patch
        assert len(b) == 0x400000 and b[0x3E0000:0x3F0000] == b'\xff' * 0x10000
        end, lines_report = lines_patch.football(b, 0x3E0000, 0x3F0000)
        import fb_menu_words                                    # setup menu: PLAYOFFS -> BLOODBOWL (src/text/fb_menu_words.py)
        parts_report['menu_words'] = fb_menu_words.apply(orig, b)
    if HITBLOOD['on']:                                           # spray on every big hit (src/extreme/hitblood.py)
        assert blood, '--hitblood needs --blood'
        sys.path.insert(0, str(HERE / 'extreme')); import hitblood
        _, parts_report['hitblood'] = hitblood.apply_football(orig, b, offs, blood_cap)
    if STAINS['on']:                                             # lasting stains on the field (src/extreme/stains.py)
        assert blood, '--stains needs --blood'
        sys.path.insert(0, str(HERE / 'extreme')); import stains
        _, parts_report['stains'] = stains.apply_football(orig, b)
    if '--extreme' in sys.argv:                                  # EXTREME Death Index + more reserves (src/extreme/fb_rules.py)
        assert blood, '--extreme needs --blood (4 MiB ROM; boot sum recomputed below)'
        sys.path.insert(0, str(HERE / 'extreme')); import fb_rules
        parts_report['extreme_rules'] = fb_rules.apply(orig, b)
        import apocalypse                                        # APOCALYPSE trick play (src/extreme/apocalypse.py)
        parts_report['apocalypse'] = apocalypse.apply(orig, b)
    import fb_speed                                             # bit-exact faster routines (src/fixes/fb_speed.py)
    parts_report['speed'] = fb_speed.apply(orig, b)
    if blood or title or replay or lines:
        # group record pointers and title hooks live in the checksummed first MiB:
        # recompute the game's own boot sum exactly as the core gore base does (build_xmlf_v093.checksum)
        struct.pack_into('>I', b, 0xfff38, sum(U32(b, a) for a in range(0, 0xfff1c, 4) if a != 0x18c) & 0xffffffff)
    struct.pack_into('>H', b, 0x18E, sum(U16(b, a) for a in range(0x200, len(b), 2)) & 0xffff)
    Path(out).write_bytes(b)
    m = {'game': 'XMLF', 'version': 'v1.0', 'base': 'core gore base (AAB8EF13)', 'cap_added_pieces_per_frame': cap,
         'source_crc32': f'{zlib.crc32(orig):08X}', 'target_crc32': f'{zlib.crc32(b):08X}',
         'target_sha256': hashlib.sha256(b).hexdigest(), 'size': len(b),
         'added_pieces_total_v10': sum(f['added_v10'] for f in frames), 'added_pieces_total': sum(f['added_kept'] for f in frames),
         'blood': blood_report, 'blood_cap_per_frame': blood_cap, 'title': title_report, 'replay': replay_report, 'lines': lines_report, 'parts': parts_report, 'frames': frames}
    Path(manifest).write_text(json.dumps(m, indent=1) + '\n')
    print(json.dumps({k: v for k, v in m.items() if k != 'frames'}, indent=1))


# ---------------------------------------------------------------- hockey
DEATH_ID = {1: 33, 2: 33, 3: 33, 4: 3}
NAMES = {1: 'skeleton', 2: 'robot', 3: 'troll', 4: 'goalie'}


def anim_frames(buf, anim):
    n = buf[anim + 3]; v = U16(buf, anim + 8); at = anim + (v >> 2); base = U32(buf, anim + 4)
    return [base + struct.unpack_from('>h', buf, at + 2 * i)[0] for i in range(n)]


def hockey(src, out, manifest, caps, blood=False, blood_cap=None, title=False, replay=False, lines=False, fight=False):
    orig = Path(src).read_bytes(); assert zlib.crc32(orig) == 0x3529180F
    with tempfile.TemporaryDirectory() as d:
        sp = load('build_hockey_species'); gl = load('build_xmlh_goalie_effect')
        sp.create(Path(src), Path(f'{d}/stage.md'), Path(f'{d}/stage.json'), Path(f'{d}/stage.png'))
        gl.build(Path(src), Path(f'{d}/stage.md'), Path(f'{d}/v10.md'), Path(f'{d}/v10.json'))
        b = bytearray(Path(f'{d}/v10.md').read_bytes())
    assert zlib.crc32(b) == 0x89535EE9, 'core gore base reproduction failed'
    rows = []
    for s, cap in caps.items():
        na = U32(b, U32(b, 0x1C48C + 4 * s) + 4 * DEATH_ID[s]); oa = U32(orig, U32(orig, 0x1C48C + 4 * s) + 4 * DEATH_ID[s])
        for fi, (po, pn) in enumerate(zip(anim_frames(orig, oa), anim_frames(b, na))):
            co, cn = U16(orig, po), U16(b, pn)
            assert b[pn + 2:pn + 2 + 6 * co] == orig[po + 2:po + 2 + 6 * co]
            added = cn - co; keep = added if cap is None else min(added, cap)
            struct.pack_into('>H', b, pn, co + keep)
            rows.append({'species': NAMES[s], 'frame': fi, 'original': co, 'added_v10': added, 'added_kept': keep})
    sys.path.insert(0, str(HERE / 'fixes')); import hk_parts     # body-part count fixes 
    parts_report = hk_parts.apply(orig, b)
    import art_v10                                               # art pass on the core Hockey body-part tiles
    parts_report['art_v10'] = art_v10.apply(orig, b)
    blood_report = None
    if blood:
        import blood_hockey
        # 4 MiB expansion: original 2 MiB untouched in place; header ROM end set;
        # new frame records live from 0x200000. The game's own checksum only
        # covers 0..0x1FFD60, so it is recomputed over that range as before.
        assert len(b) == 0x200000 and U32(b, 0x1A4) == 0x1FFFFF, hex(U32(b, 0x1A4))
        b += b'\xff' * 0x200000
        struct.pack_into('>I', b, 0x1A4, 0x3FFFFF)
        end, blood_report = blood_hockey.apply(orig, b, 0x200000, blood_cap)
        assert end < 0x210000
    title_report = None
    if title:
        assert len(b) == 0x400000 and b[0x380000:0x390000] == b'\xff' * 0x10000
        sys.path.insert(0, str(HERE / 'title')); import title_patch
        end, title_report = title_patch.hockey(b, 0x380000)
        assert end < 0x390000
    replay_report = None
    if replay:
        assert len(b) == 0x400000
        sys.path.insert(0, str(HERE / 'replay')); import hk_autoreplay
        end, replay_report = hk_autoreplay.apply(b, 0x390000, 0xFFF800)   # RAM unused in four 25k-frame soaks (qa/autoreplay/hk_ramor)
        assert end < 0x3A0000
    lines_report = None
    if lines:
        sys.path.insert(0, str(HERE / 'text')); import lines_patch
        assert len(b) == 0x400000 and b[0x3A0000:0x3B0000] == b'\xff' * 0x10000
        end, lines_report = lines_patch.hockey(b, 0x3A0000, 0x3B0000)
    fight_report = None
    if fight:
        sys.path.insert(0, str(HERE / 'fight')); import fight_patch
        end, fight_report, _ = fight_patch.apply(b, 0x3B0000, 0xFFF900)   # RAM $FFF900+ unused in clean soaks and fights
    if HITBLOOD['on']:                                           # spray on every big hit (src/extreme/hitblood.py)
        assert blood, '--hitblood needs --blood'
        sys.path.insert(0, str(HERE / 'extreme')); import hitblood
        _, parts_report['hitblood'] = hitblood.apply_hockey(orig, b, blood_cap)
    if MENULOGO['on']:                                           # EXTREME setup-menu logo (src/extreme/hk_menulogo.py)
        assert blood, '--menulogo needs --blood (4 MiB ROM)'
        sys.path.insert(0, str(HERE / 'extreme')); import hk_menulogo
        _, parts_report['menulogo'] = hk_menulogo.apply(orig, b, 0x340000, 0x360000)
    if STAINS['on']:                                             # lasting stains on the ice (src/extreme/stains.py)
        assert blood, '--stains needs --blood (4 MiB ROM)'
        sys.path.insert(0, str(HERE / 'extreme')); import stains
        _, parts_report['stains'] = stains.apply_hockey(orig, b)
    if '--extreme' in sys.argv:                                  # EXTREME Death Index, fights, reserve call-ups (src/extreme/hk_rules.py)
        assert blood, '--extreme needs --blood (4 MiB ROM)'
        sys.path.insert(0, str(HERE / 'extreme')); import hk_rules
        _, parts_report['extreme_rules'] = hk_rules.apply(orig, b)
        import hk_apocalypse                                     # APOCALYPSE, a 4th Special Play (src/extreme/hk_apocalypse.py)
        _, parts_report['apocalypse'] = hk_apocalypse.apply(orig, b)
    import hk_speed                                             # bit-exact faster routines (src/fixes/hk_speed.py)
    parts_report['speed'] = hk_speed.apply(orig, b)
    struct.pack_into('>I', b, 0x1FFD7C, sum(U32(b, i) for i in range(0, 0x1FFD60, 4) if i != 0x18C) & 0xffffffff)
    struct.pack_into('>H', b, 0x18E, 0)
    struct.pack_into('>H', b, 0x18E, sum(U16(b, i) for i in range(0x200, len(b), 2)) & 0xffff)
    Path(out).write_bytes(b)
    m = {'game': 'XMLH', 'version': 'v1.0', 'base': 'core species death effects (89535EE9)',
         'caps_added_pieces_per_frame': {NAMES[s]: c for s, c in caps.items()},
         'source_crc32': f'{zlib.crc32(orig):08X}', 'target_crc32': f'{zlib.crc32(b):08X}',
         'target_sha256': hashlib.sha256(b).hexdigest(), 'size': len(b),
         'arena_records_unchanged': b[0x18D8A:0x18D8A + 23 * 0x9E] == orig[0x18D8A:0x18D8A + 23 * 0x9E],
         'blood': blood_report, 'blood_cap_per_frame': blood_cap, 'title': title_report, 'replay': replay_report, 'lines': lines_report, 'fight': fight_report, 'parts': parts_report, 'frames': rows}
    Path(manifest).write_text(json.dumps(m, indent=1) + '\n')
    print(json.dumps({k: v for k, v in m.items() if k != 'frames'}, indent=1))


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('game', choices=['football', 'hockey']); ap.add_argument('src'); ap.add_argument('out'); ap.add_argument('manifest')
    ap.add_argument('--cap', default='all')
    for n in ('skeleton', 'robot', 'troll', 'goalie'):
        ap.add_argument(f'--cap-{n}', default='all')
    ap.add_argument('--blood', action='store_true'); ap.add_argument('--blood-cap', default='all')
    ap.add_argument('--title', action='store_true', help='EXTREME title screens (src/title)')
    ap.add_argument('--replay', action='store_true', help='automatic slow-motion death replay (src/replay)')
    ap.add_argument('--lines', action='store_true', help='more coach and ref lines (src/text)')
    ap.add_argument('--fight', action='store_true', help='Hockey fight gore: damaged faces, flying chunks, more fights (src/fight)')
    ap.add_argument('--hitblood', action='store_true', help='spray on every big hit: blood, oil, bone chips (src/extreme/hitblood.py)')
    ap.add_argument('--menulogo', action='store_true', help='Hockey: EXTREME setup-menu logo (src/extreme/hk_menulogo.py)')
    ap.add_argument('--extreme', action='store_true', help='EXTREME top Death Index and reserve call-ups; Hockey also more fights (src/extreme/hk_rules.py, fb_rules.py)')
    ap.add_argument('--stains', action='store_true', help='lasting blood/oil stains on the field and ice (src/extreme/stains.py)')
    a = ap.parse_args(); HITBLOOD['on'] = a.hitblood; MENULOGO['on'] = a.menulogo; STAINS['on'] = a.stains
    if a.game == 'football':
        football(a.src, a.out, a.manifest, cap_val(a.cap), a.blood, cap_val(a.blood_cap), a.title, a.replay, a.lines)
    else:
        hockey(a.src, a.out, a.manifest, {1: cap_val(a.cap_skeleton), 2: cap_val(a.cap_robot), 3: cap_val(a.cap_troll), 4: cap_val(a.cap_goalie)},
               a.blood, cap_val(a.blood_cap), a.title, a.replay, a.lines, a.fight)
