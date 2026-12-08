#!/usr/bin/env python3
"""Hockey fight gore art: damaged copies of the fighters' head blocks (3 stages)
and particle tiles. Uses only palette indices that are the same on every team's
fighter palette line: 1 dark red, 4 brown, 5 light grey, 10 red, 12 white,
13 grey, 14 dark grey, 15 black. Skin/bone/metal ramps are 7 (light), 8, 9 (dark).
Everything is deterministic (seeded per type, block and stage)."""
import random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import fanim

DKRED, BROWN, LGREY, RED, WHITE, GREY, DGREY, BLACK = 1, 4, 5, 10, 12, 13, 14, 15
RAMP = (7, 8, 9)
DARKER = {7: 8, 8: 9, 9: BLACK}

# head blocks per anim set (picked by eye from qa/fight/blocks_*.png)
HEAD = {
    'troll': [0x59fd, 0x5a6d, 0x5a7d, 0x5add, 0x5aed, 0x5b0d, 0x5b1d, 0x5b2d, 0x5b7d, 0x5b8d, 0x5b9d,
              0x5bfd, 0x5c6d, 0x5c7d, 0x5d71, 0x5d7d, 0x5dad],
    'skel': [0x562c, 0x563c, 0x566c, 0x56ac, 0x56ec, 0x571c, 0x575c, 0x579c, 0x57dc, 0x57ec, 0x5818, 0x5840],
    'robot': [0x51a1, 0x5431, 0x5528, 0x5221, 0x5231, 0x5281, 0x5301, 0x5351, 0x53c1, 0x53d1, 0x543d, 0x5471, 0x54e9, 0x54f5, 0x550a, 0x5530],
}
SET_OF = {'skel': 0, 'robot': 2, 'troll': 3}


def block_sizes(rom, t):
    out = {}
    for a in fanim.sets(rom)[SET_OF[t]]:
        for f in fanim.anim_frames(rom, a):
            for p in f['pieces']: out[p['tile']] = p['size']
    return out


def read_block(rom, base, size):
    w, h = fanim.wh(size)
    px = [[0] * (8 * w) for _ in range(8 * h)]
    for tx in range(w):
        for ty in range(h):
            t = fanim.tile_px(rom, base + tx * h + ty)
            for y in range(8):
                for x in range(8): px[8 * ty + y][8 * tx + x] = t[y][x]
    return px


def pack_block(px, size):
    w, h = fanim.wh(size); out = b''
    for tx in range(w):
        for ty in range(h):
            for y in range(8):
                row = px[8 * ty + y][8 * tx:8 * tx + 8]
                out += bytes((row[i] << 4) | row[i + 1] for i in range(0, 8, 2))
    return out


class Canvas:
    def __init__(self, px, rnd):
        self.p = px; self.H = len(px); self.W = len(px[0]); self.r = rnd
    def get(self, x, y):
        return self.p[y][x] if 0 <= x < self.W and 0 <= y < self.H else 0
    def put(self, x, y, c):
        if 0 <= x < self.W and 0 <= y < self.H: self.p[y][x] = c
    def ramp_pixels(self):
        return [(x, y) for y in range(self.H) for x in range(self.W) if self.p[y][x] in RAMP]
    def edge_ramp(self):
        return [(x, y) for (x, y) in self.ramp_pixels()
                if any(self.get(x + dx, y + dy) == 0 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))]

    # ---- brushes (all respect the original outline: only ramp pixels change unless stated)
    def bruise(self, cx, cy, r, core):
        """solid shading like the game's own: rim one ramp step darker, inside the darkest ramp,
        a small dark-red core (no dither noise)"""
        for y in range(cy - r, cy + r + 1):
            for x in range(cx - r, cx + r + 1):
                d2 = (x - cx) ** 2 + (y - cy) ** 2
                c = self.get(x, y)
                if c not in RAMP or d2 > r * r: continue
                if core and d2 <= max(1, (r - 2) ** 2): self.put(x, y, DKRED)
                elif d2 <= (r - 1) ** 2: self.put(x, y, 9)
                else: self.put(x, y, DARKER[c] if c != 9 else 9)
    def face_pixels(self, feat, rad):
        """ramp pixels within rad of a face feature (eye white / teeth / visor next to the black outline)"""
        fs = [(x, y) for y in range(self.H) for x in range(self.W) if self.p[y][x] in feat
              and any(self.get(x + dx, y + dy) == BLACK for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)))
              and not any(self.get(x + dx, y + dy) in (2, 3, 11) for dx in (-2, 0, 2) for dy in (-2, 0, 2))]
        if not fs: return []
        return [(x, y) for (x, y) in self.ramp_pixels() if any((x - fx) ** 2 + (y - fy) ** 2 <= rad * rad for fx, fy in fs)]
    def cut(self, x, y, n, drip):
        """gash of n px (red with dark-red lower edge), then a drip of `drip` px"""
        dx = self.r.choice((-1, 1)); pts = []
        for i in range(n):
            if self.get(x, y) in RAMP + (DKRED,): self.put(x, y, RED); pts.append((x, y))
            if self.get(x, y + 1) in RAMP: self.put(x, y + 1, DKRED)
            x += dx; y += self.r.choice((0, 0, 1, -1))
        for (px, py) in pts[:: max(1, len(pts) // 2)][:2]:
            self.drip(px, py + 1, drip)
    def drip(self, x, y, n):
        for i in range(n):
            c = self.get(x, y)
            if c == 0 or c in (GREY, LGREY, BLACK, 2, 3, 11): y -= 1; break
            self.put(x, y, RED if (i % 3) else DKRED if i else RED)
            y += 1
        if self.get(x, y) in (RED, DKRED):
            self.put(x, y, DKRED)
            if self.get(x + 1, y) in RAMP: self.put(x + 1, y, DKRED)
    def crack(self, x, y, n, col=BLACK):
        for i in range(n):
            if self.get(x, y) in RAMP:
                self.put(x, y, col)
                if self.get(x + 1, y) in RAMP and self.r.random() < .35: self.put(x + 1, y, 9)
            x += self.r.choice((-1, 0, 1)); y += self.r.choice((0, 1, 1))
    def chip(self, x, y, r):
        """knock a chunk out of an edge: pixels become transparent, new edge gets the black outline"""
        hole = [(xx, yy) for yy in range(y - r, y + r + 1) for xx in range(x - r, x + r + 1)
                if (xx - x) ** 2 + (yy - y) ** 2 <= r * r and self.get(xx, yy) in RAMP]
        for (xx, yy) in hole: self.put(xx, yy, 0)
        for (xx, yy) in hole:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if self.get(xx + dx, yy + dy) in RAMP: self.put(xx + dx, yy + dy, BLACK)
    def hole(self, x, y, r, rim=9, inner=BLACK):
        for yy in range(y - r, y + r + 1):
            for xx in range(x - r, x + r + 1):
                d2 = (xx - x) ** 2 + (yy - y) ** 2
                if self.get(xx, yy) not in RAMP: continue
                if d2 <= (r - 1) ** 2 + 1: self.put(xx, yy, inner)
                elif d2 <= r * r + 1: self.put(xx, yy, rim)
    def dent(self, x, y, r):
        for yy in range(y - r, y + r + 1):
            for xx in range(x - r, x + r + 1):
                c = self.get(xx, yy)
                if c in RAMP and (xx - x) ** 2 + (yy - y) ** 2 <= r * r:
                    self.put(xx, yy, DARKER[c] if c != 9 else DGREY)
        if self.get(x + r - 1, y - r + 1) in RAMP + (BLACK, DGREY): self.put(x + r - 1, y - r + 1, WHITE)   # glint on the dent rim
    def oil(self, x, y, n):
        for i in range(n):
            c = self.get(x, y)
            if c == 0 or c in (2, 3, 11): break
            self.put(x, y, BLACK)
            if i == 0 and self.get(x - 1, y) in RAMP: self.put(x - 1, y, DGREY)
            y += 1
        if self.get(x, y - 1) == BLACK and self.get(x + 1, y - 2) in RAMP: self.put(x + 1, y - 2, DGREY)
    def wires(self, x, y):
        for (dx, dy, c) in ((0, 0, RED), (1, 0, BROWN), (-1, 1, WHITE), (1, 1, RED), (0, 1, DGREY)):
            if self.get(x + dx, y + dy) in (BLACK,) + RAMP: self.put(x + dx, y + dy, c)


def pick(cv, pts, k):
    return [cv.r.choice(pts) for _ in range(k)] if pts else []


FEAT = {'troll': (WHITE, LGREY), 'skel': (WHITE, LGREY, RED), 'robot': (RED, DKRED, WHITE)}


def damage(kind, px, stage, seed):
    """cumulative: stage s contains every mark of stages < s. Marks are centred on the face
    (near eyes / teeth / visor) so bodies in the same block stay clean."""
    if kind != 'troll':
        return damage_hard(kind, px, stage, seed)
    out = [row[:] for row in px]
    for s in range(1, stage + 1):
        cv = Canvas(out, random.Random(seed * 7 + s))
        face = cv.face_pixels(FEAT[kind], 11)
        if not face: break
        edge = [p for p in cv.edge_ramp() if p in set(face)] or face
        n = 1 + len(face) // 260
        if kind == 'troll':
            # 1: swelling and a split brow; 2: black eye, gashes that bleed; 3: face pulped, blood running
            for (x, y) in pick(cv, face, n * s): cv.bruise(x, y, 2 + s, core=s >= 2)
            for (x, y) in pick(cv, face, n * s): cv.cut(x, y, 2 + s, 3 * s + (8 if s == 3 else 0))
            if s == 3:   # pouring from the lowest face pixels (nose, mouth, chin)
                low = sorted(face, key=lambda p: -p[1])[:max(4, len(face) // 6)]
                for (x, y) in pick(cv, low, 2 + n): cv.drip(x, y, 10 + cv.r.randint(0, 8))
                for (x, y) in pick(cv, edge, 1): cv.chip(x, y, 1)
    for st in range(1, stage + 1):
        out = troll_more(out, px, st, seed)
    if stage == 3:
        out = troll_extreme(out, px, seed)
    return out


# ---- particle tiles (8x8, drawn like the game's own small debris: black outline, 2-3 shades, one highlight)
def T(rows, keymap):
    return [[keymap[ch] for ch in r] for r in rows]

K = {'.': 0, 'k': BLACK, 'r': RED, 'd': DKRED, 'w': WHITE, 'l': LGREY, 'g': GREY, 'G': DGREY, 'b': BROWN,
     '1': 7, '2': 8, '3': 9}          # 1-3: the fighter's own skin / bone / shell ramp (drawn on its palette line)
PARTS = {
    'drop':  T(['........', '...k....', '..krk...', '..krrk..', '.krrrdk.', '.krwrdk.', '..kddk..', '...kk...'], K),
    'blob':  T(['........', '.kkk.kk.', 'krrrkrrk', 'krwrrrdk', 'krrrrddk', '.kdrrdk.', '..kddk..', '...kk...'], K),
    'gob':   T(['..kk....', '.krrk.k.', 'krwrkkrk', 'krrrrrdk', '.kdrrdk.', 'kdk.kk..', 'kk......', '........'], K),
    'tooth': T(['........', '..kkkk..', '.kwwwlk.', '.kwwwlk.', '.kwwlgk.', '..kwgk..', '..krdk..', '...kk...'], K),
    'meat':  T(['........', '..kkkk..', '.k112kk.', 'k1122rdk', 'k123rrdk', '.kdrrdk.', '..kkkk..', '........'], K),
    'eye':   T(['..kkkk..', '.kwwwwk.', 'kwwkkwlk', 'kwwkkwlk', 'kwwwwllk', '.klllgk.', '..kkrk..', '....rd..'], K),
    'bone':  T(['........', 'kk...kk.', 'k1k.k12k', '.k1k12k.', '..k12k..', '.k123k..', 'k13k.k3k', 'kk...kk.'], K),
    'chip':  T(['........', '...kk...', '..k12k..', '.k1123k.', '.k2223k.', '..k33k..', '...kk...', '........'], K),
    'shard': T(['........', '.kkk....', '.k12kk..', '..k223k.', '..k233k.', '...k3k..', '....k...', '........'], K),
    'jaw':   T(['........', 'kkk.....', 'k12kkkk.', 'k1wkwk2k', '.k2222k.', '..kkk3k.', '.....kk.', '........'], K),
    'bolt':  T(['........', '..kkkk..', '.kwlggk.', '.klggGk.', '..kgGk..', '..kgGk..', '..kgGk..', '...kk...'], K),
    'nut':   T(['........', '..kkkk..', '.kwlggk.', 'kwlkkgGk', 'klgkkGGk', '.kgGGGk.', '..kkkk..', '........'], K),
    'plate': T(['........', '.kkkkk..', 'kl1112k.', 'k11223k.', '.k2233kk', '.k333kGk', '..kkkkk.', '........'], K),
    'oil':   T(['........', '...k....', '..kGk...', '..kGkk..', '.kGkkk..', '.kgkkk..', '..kkk...', '........'], K),
    'spark': T(['...w....', '...w..l.', '.l.ww.w.', '..wllw..', 'wwlwwlww', '..wllw..', '.w.ww.l.', '...w....'], K),
}
SETS = {  # what flies off a fighter that takes a punch (picked in order, wrapping). Robots never bleed.
    'troll': ['drop', 'blob', 'drop', 'gob', 'tooth', 'drop', 'meat', 'blob', 'drop', 'eye'],
    'skel': ['chip', 'bone', 'shard', 'chip', 'tooth', 'shard', 'jaw', 'chip', 'bone', 'shard'],
    'robot': ['spark', 'plate', 'bolt', 'oil', 'nut', 'spark', 'plate', 'oil', 'bolt', 'spark'],
}


def pack_tile(px):
    return b''.join(bytes((r[i] << 4) | r[i + 1] for i in range(0, 8, 2)) for r in px)


# ---- skeletons and robots: things break off, drawn chunky and shaded like the game's own art
# (2-3 px wide forms with a dark side and a light side, no single-pixel speckle).
# Skull bone is the ramp (7 is bone white on the skeleton line) plus white 12.
# Robot shell is the ramp (green on the robot line) plus white 12 shine; the visor is black with red eyes.
# Robots never bleed: no red is ever added to a robot.
import math
N4 = ((1, 0), (-1, 0), (0, 1), (0, -1))
N8 = N4 + ((1, 1), (-1, 1), (1, -1), (-1, -1))
AVOID = {'skel': (2, 3, 11, LGREY), 'robot': (2, 3, 11, LGREY, 6), 'troll': (2, 3, 11, LGREY)}   # pads, glove


class Hard(Canvas):
    def __init__(self, px, rnd, kind):
        super().__init__(px, rnd); self.kind = kind
        self.MAT = RAMP + (WHITE,)
        av = AVOID[kind]
        self.ok = [[not any(self.get(x + dx, y + dy) in av for dx in range(-2, 3) for dy in range(-2, 3))
                    for x in range(self.W)] for y in range(self.H)]
    def get(self, x, y):   # outside the block counts as solid: the head goes on in the next block
        return self.p[y][x] if 0 <= x < self.W and 0 <= y < self.H else -1
    def inb(self, x, y):
        return 0 <= x < self.W and 0 <= y < self.H
    def mat(self, x, y):
        return self.inb(x, y) and self.p[y][x] in self.MAT and self.ok[y][x]
    def mats(self):
        return [(x, y) for y in range(self.H) for x in range(self.W) if self.mat(x, y)]
    def rim(self):   # material just inside the black outline
        return [(x, y) for (x, y) in self.mats() if any(self.get(x + dx, y + dy) == 0 for dx in (-2, 0, 2) for dy in (-2, 0, 2))]
    def inner(self, d=3):
        return [(x, y) for (x, y) in self.mats()
                if all(self.get(x + dx, y + dy) != 0 for dx in range(-d, d + 1) for dy in range(-d, d + 1))]
    def shade(self, x, y, step=1):
        c = self.get(x, y)
        if c in self.MAT and self.ok[y][x]:
            for _ in range(step): c = {WHITE: 8, 7: 8, 8: 9, 9: 9}[c]
            self.put(x, y, c)
    def lite(self, x, y, c=None):
        if self.mat(x, y): self.put(x, y, c if c is not None else (WHITE if self.kind == 'robot' else 7))
    def blob(self, x, y, r):
        pts = set()
        for k in range(3):
            cx = x + self.r.randint(-r // 2, r // 2); cy = y + self.r.randint(-r // 2, r // 2)
            rr = max(2, r - self.r.randint(0, max(1, r // 3)))
            for yy in range(cy - rr, cy + rr + 1):
                for xx in range(cx - rr, cx + rr + 1):
                    if (xx - cx) ** 2 + (yy - cy) ** 2 <= rr * rr: pts.add((xx, yy))
        return pts
    def path(self, x, y, n, a=None, bend=.35):
        a = self.r.uniform(0, 2 * math.pi) if a is None else a
        pts = []; fx, fy = x + .5, y + .5
        for i in range(n * 2):
            p = (int(fx), int(fy))
            if not pts or pts[-1] != p: pts.append(p)
            if len(pts) >= n: break
            fx += math.cos(a) * .5; fy += math.sin(a) * .5; a += self.r.uniform(-bend, bend) * .5
        return pts

    # ---- bone / metal marks
    def crack(self, x, y, n, a=None, core=BLACK, on=None):
        """a crack 2 px wide that tapers: black core, the side away from the light in shadow,
        the lip on the light side catches the light"""
        on = on or self.mat
        pts = self.path(x, y, n, a)
        for i, (px, py) in enumerate(pts):
            if not on(px, py) and self.get(px, py) != core: break
            self.put(px, py, core)
            if i < len(pts) * 2 // 3:            # wide part
                if on(px + 1, py): self.put(px + 1, py, core if i < len(pts) // 3 else 9)
                if on(px + 1, py + 1): self.shade(px + 1, py + 1)
                if self.mat(px - 1, py - 1) and core == BLACK: self.lite(px - 1, py - 1)
        return pts
    def chip(self, x, y, r):
        """a piece broken off the silhouette: gone, black outline on the new edge,
        a 2 px break face behind it (dark next to the edge, mid further in)"""
        depth = 2 if self.kind == 'robot' else r
        dist = self.dist0()
        gone = [(xx, yy) for (xx, yy) in self.blob(x, y, r) if self.inb(xx, yy) and dist[yy][xx] <= depth and (self.mat(xx, yy)
                or (self.inb(xx, yy) and self.p[yy][xx] == BLACK and self.ok[yy][xx]
                    and any(self.get(xx + dx, yy + dy) == 0 for dx, dy in N8)))]
        for (xx, yy) in gone: self.put(xx, yy, 0)
        self.drop_crumbs()
        edge = {(xx + dx, yy + dy) for (xx, yy) in gone for dx, dy in N8 if self.get(xx + dx, yy + dy) > 0}
        for (xx, yy) in edge:
            if self.mat(xx, yy): self.put(xx, yy, BLACK)
        band = {(xx + dx, yy + dy) for (xx, yy) in edge for dx, dy in N4 if self.mat(xx + dx, yy + dy)}
        for (xx, yy) in band: self.put(xx, yy, 9)
        for (xx, yy) in {(xx + dx, yy + dy) for (xx, yy) in band for dx, dy in N4 if self.mat(xx + dx, yy + dy)
                         and self.p[yy + dy][xx + dx] != 9}:
            self.shade(xx, yy)
        return gone, edge
    def dist0(self):
        """steps from each pixel to the nearest transparent pixel inside the block"""
        INF = 99; d = [[0 if self.p[y][x] == 0 else INF for x in range(self.W)] for y in range(self.H)]
        q = [(x, y) for y in range(self.H) for x in range(self.W) if d[y][x] == 0]; i = 0
        while i < len(q):
            x, y = q[i]; i += 1
            for dx, dy in N4:
                xx, yy = x + dx, y + dy
                if self.inb(xx, yy) and d[yy][xx] > d[y][x] + 1: d[yy][xx] = d[y][x] + 1; q.append((xx, yy))
        return d
    def islands(self):
        """number of separate pieces that do not reach the block edge"""
        seen = set(); n = 0
        for y0 in range(self.H):
            for x0 in range(self.W):
                if self.p[y0][x0] == 0 or (x0, y0) in seen: continue
                comp = [(x0, y0)]; seen.add((x0, y0)); i = 0; edge = False
                while i < len(comp):
                    x, y = comp[i]; i += 1
                    if x in (0, self.W - 1) or y in (0, self.H - 1): edge = True
                    for dx, dy in N8:
                        q = (x + dx, y + dy)
                        if self.inb(*q) and q not in seen and self.p[q[1]][q[0]] != 0: seen.add(q); comp.append(q)
                n += 1          # every piece counts: a chip may not split anything, even at the block edge
        return n
    def safe_chip(self, pts, r, tries=6):
        """chip at one of pts, but never cut the head into floating pieces"""
        before = self.islands()
        for _ in range(tries):
            if not pts: return None
            x, y = self.r.choice(pts); keep = [row[:] for row in self.p]
            res = self.chip(x, y, r)
            if self.islands() <= before: return res
            for yy in range(self.H): self.p[yy][:] = keep[yy]
        return None
    def drop_crumbs(self):
        """pieces left floating after a chip are gone too (unless they reach the block edge,
        where the head goes on in the next block)"""
        seen = set()
        for y0 in range(self.H):
            for x0 in range(self.W):
                if self.p[y0][x0] == 0 or (x0, y0) in seen: continue
                comp = [(x0, y0)]; seen.add((x0, y0)); i = 0; edge = False
                while i < len(comp):
                    x, y = comp[i]; i += 1
                    if x in (0, self.W - 1) or y in (0, self.H - 1): edge = True
                    for dx, dy in N8:
                        q = (x + dx, y + dy)
                        if self.inb(*q) and q not in seen and self.p[q[1]][q[0]] != 0: seen.add(q); comp.append(q)
                if not edge and len(comp) < 24 and all(self.ok[y][x] for x, y in comp):
                    for (x, y) in comp: self.put(x, y, 0)
    def cave(self, x, y, r, on=None):
        """a hole: black inside, the rim shaded deep at the top (we look into it) and light at the bottom lip"""
        on = on or self.mat
        pts = [(xx, yy) for (xx, yy) in self.blob(x, y, r) if on(xx, yy) or self.get(xx, yy) == BLACK]
        pts = [p for p in pts if self.inb(*p) and self.ok[p[1]][p[0]]]
        for (xx, yy) in pts: self.put(xx, yy, BLACK)
        ring = {(xx + dx, yy + dy) for (xx, yy) in pts for dx, dy in N8 if self.mat(xx + dx, yy + dy)}
        for (xx, yy) in ring:
            below_hole = (xx, yy - 1) in pts or (xx, yy - 2) in pts
            if below_hole: self.lite(xx, yy)
            else: self.put(xx, yy, 9)
        for (xx, yy) in ring:
            for dx, dy in N4:
                if self.mat(xx + dx, yy + dy) and (xx + dx, yy + dy) not in ring and self.r.random() < .6: self.shade(xx + dx, yy + dy)
        return pts
    def scuff(self, x, y, r):
        """dull grazed patch: solid one-step shade, darker core"""
        for yy in range(y - r, y + r + 1):
            for xx in range(x - r, x + r + 1):
                d2 = (xx - x) ** 2 + (yy - y) ** 2
                if d2 <= r * r and self.mat(xx, yy): self.shade(xx, yy, 2 if d2 <= (r - 1) ** 2 // 2 else 1)
    def runoff(self, x, y, n, c1, c2, w=2):
        """a 2 px wide run down the surface (marrow on bone, oil on metal) ending in a fat drop"""
        for i in range(n):
            if not (self.inb(x, y) and self.ok[y][x]) or self.p[y][x] == 0: y -= 1; break
            self.put(x, y, c1)
            if w > 1 and self.get(x + 1, y) > 0 and self.ok[y][min(x + 1, self.W - 1)]: self.put(x + 1, y, c2)
            y += 1
            if self.r.random() < .08: x += self.r.choice((-1, 1))
        for (dx, dy, c) in ((-1, 0, c1), (0, 0, c1), (1, 0, c2), (0, 1, c2), (-1, 1, c1)):
            if self.get(x + dx, y + dy) > 0: self.put(x + dx, y + dy, c)
    def sockets(self):
        return [(x, y) for y in range(self.H) for x in range(self.W) if self.p[y][x] == BLACK and self.ok[y][x]
                and sum(self.get(x + dx, y + dy) == BLACK for dx, dy in N8) >= 6
                and sum(self.mat(x + dx, y + dy) for dx in range(-3, 4) for dy in range(-3, 4)) >= 14]

    # ---- robot only
    def dent(self, x, y, r):
        """pushed-in metal: the upper-left of the dish in shadow, the lower-right lip catches the light"""
        for yy in range(y - r, y + r + 1):
            for xx in range(x - r, x + r + 1):
                d2 = (xx - x) ** 2 + (yy - y) ** 2
                if d2 > r * r or not self.mat(xx, yy): continue
                if d2 <= (r // 2) ** 2 and (xx - x) + (yy - y) <= 0: self.put(xx, yy, DGREY)   # paint cracked off
                elif (xx - x) + (yy - y) <= 0: self.put(xx, yy, 9)
                elif d2 >= (r - 1) ** 2: self.put(xx, yy, WHITE)
                else: self.shade(xx, yy)
    def scrape(self, x, y, n):
        """paint scraped to bare metal: a white streak with a grey edge under it"""
        pts = self.path(x, y, n, self.r.choice((0.3, -0.3, 2.8, 3.4)), .15)
        for (px, py) in pts:
            if self.mat(px, py): self.put(px, py, WHITE)
            if self.mat(px, py + 1): self.put(px, py + 1, DGREY)
    def visor(self):
        eyes = [(x, y) for y in range(self.H) for x in range(self.W) if self.p[y][x] in (RED, DKRED) and self.ok[y][x]]
        if not eyes: return [], []
        vis = [(x, y) for y in range(self.H) for x in range(self.W) if self.p[y][x] == BLACK
               and any(abs(x - ex) <= 7 and abs(y - ey) <= 4 for ex, ey in eyes)
               and sum(self.get(x + dx, y + dy) == BLACK for dx, dy in N8) >= 7]
        return vis, eyes
    def glass_crack(self, x, y, n):
        """crack in the black visor glass: grey line with a light edge, splitting in two"""
        on = lambda xx, yy: self.get(xx, yy) == BLACK
        a = self.r.uniform(0, 2 * math.pi)
        for k, da in enumerate((0, .7, -.7)):
            pts = self.path(x, y, n if k == 0 else n // 2, a + da, .2)
            for i, (px, py) in enumerate(pts):
                if not on(px, py) and self.get(px, py) not in (GREY, LGREY): break
                self.put(px, py, LGREY if i < 2 else GREY)
                if k == 0 and i < len(pts) // 2 and on(px, py - 1): self.put(px, py - 1, DGREY)
    def tear(self, pts, r):
        """a piece of shell ripped off: torn bright metal lip, wires hanging out of the gap"""
        res = self.safe_chip(pts, r)
        if not res: return
        gone, edge = res
        for (xx, yy) in edge:
            for dx, dy in N4:
                if self.get(xx + dx, yy + dy) == 9: self.put(xx + dx, yy + dy, LGREY)
        low = [p for p in edge if self.get(*p) == BLACK and self.get(p[0], p[1] + 1) == 0]
        if low:
            bx, by = max(low, key=lambda p: p[1]); self.wires(bx, by + 1, 2)
    def wires(self, x, y, k):
        """cables 2 px thick hanging down: rubber (brown / dark), bare (white / grey)"""
        cols = ((BROWN, DGREY), (WHITE, GREY), (GREY, DGREY))
        for j in range(k):
            c1, c2 = cols[(j + self.r.randint(0, 2)) % 3]; xx = x + 3 * j - 2 * (k // 2); yy = y
            L = 4 + self.r.randint(0, 4)
            for i in range(L):
                if self.inb(xx, yy) and self.ok[yy][xx] and self.p[yy][xx] in (0, BLACK, 9, DGREY):
                    self.put(xx, yy, c1)
                    if self.inb(xx + 1, yy) and self.p[yy][xx + 1] in (0, BLACK, 9, DGREY): self.put(xx + 1, yy, c2)
                yy += 1
                if i == L // 2: xx += self.r.choice((-1, 1))
            self.spark(xx, yy, small=True) if self.r.random() < .5 else None
    def blast(self, x, y, r):
        """paint and plating blown off: a black core, a dark-grey burnt ring, the green around it scorched,
        a bright torn lip on the top edge"""
        pts = [(xx, yy) for (xx, yy) in self.blob(x, y, r) if self.mat(xx, yy)]
        S = set(pts)
        for (xx, yy) in pts:
            d2 = (xx - x) ** 2 + (yy - y) ** 2
            self.put(xx, yy, BLACK if d2 <= (r // 2) ** 2 else DGREY)
        ring = {(xx + dx, yy + dy) for (xx, yy) in pts for dx, dy in N8 if self.mat(xx + dx, yy + dy)} - S
        for (xx, yy) in ring:
            if (xx, yy + 1) in S: self.put(xx, yy, LGREY)           # torn lip on top
            else: self.put(xx, yy, 9)
        for (xx, yy) in {(xx + dx, yy + dy) for (xx, yy) in ring for dx, dy in N4 if self.mat(xx + dx, yy + dy)} - ring:
            self.shade(xx, yy)
        return pts
    def guts(self, x, y, r):
        """blown-open hole: black inside, chunky 2x2 circuit blocks, torn lip, wires, a spark"""
        pts = self.cave(x, y, r)
        for (xx, yy) in pts:
            if xx % 3 == 0 and yy % 3 == 0:
                for (dx, dy, c) in ((0, 0, GREY), (1, 0, DGREY), (0, 1, DGREY), (1, 1, DGREY)):
                    if (xx + dx, yy + dy) in pts: self.put(xx + dx, yy + dy, c)
        if pts:
            bx, by = max(pts, key=lambda p: p[1]); self.wires(bx - 1, by, 2)
            sx, sy = self.r.choice(pts); self.spark(sx, sy)
    def spark(self, x, y, small=False):
        arm = 1 if small else 2
        for i in range(-arm, arm + 1):
            for (xx, yy) in ((x + i, y), (x, y + i)):
                if self.inb(xx, yy) and self.ok[yy][xx]: self.put(xx, yy, WHITE if abs(i) < arm else LGREY)
        if not small:
            for dx, dy in ((1, 1), (-1, -1), (1, -1), (-1, 1)):
                if self.inb(x + dx, y + dy) and self.ok[y + dy][x + dx] and self.p[y + dy][x + dx] == 0: self.put(x + dx, y + dy, LGREY)
    def snap_antenna(self, clean):
        """break off the top third of one antenna. Antennas are found on the clean block:
        a stack of short runs (<= 4 px) with nothing above it. Only the spike's own pixels go."""
        runs = {}
        for y in range(self.H):
            x = 0
            while x < self.W:
                if clean[y][x] == 0: x += 1; continue
                x0 = x
                while x < self.W and clean[y][x] != 0: x += 1
                if x - x0 <= 4: runs.setdefault(y, []).append((x0, x - 1))
        spikes = []
        for y in sorted(runs):
            for (a0, a1) in runs[y]:
                for sp in spikes:
                    if sp[-1][0] == y - 1 and a0 <= sp[-1][2] + 1 and a1 >= sp[-1][1] - 1: sp.append((y, a0, a1)); break
                else:
                    if y == 0 or all(clean[y - 1][x] == 0 for x in range(a0, a1 + 1)): spikes.append([(y, a0, a1)])
        spikes = [sp for sp in spikes if len(sp) >= 5]
        if not spikes: return
        sp = self.r.choice(spikes)
        cut = sp[0][0] + len(sp) * 2 // 3
        for (y, a0, a1) in sp:
            if y < cut:
                for x in range(a0, a1 + 1): self.put(x, y, 0)
        row = [r for r in sp if r[0] == cut]
        if row:
            y, a0, a1 = row[0]
            for x in range(a0, a1 + 1): self.put(x, y, BLACK)
            self.spark((a0 + a1) // 2, y - 1, small=True)


def damage_hard(kind, px, stage, seed):
    clean = [row[:] for row in px]
    out = [row[:] for row in px]
    for s in range(1, stage + 1):
        cv = Hard(out, random.Random(seed * 7 + s), kind)
        mats = cv.mats()
        if len(mats) < 40: break
        rim = cv.rim(); inner = cv.inner(2) or mats; deep = cv.inner(3) or inner
        top = sorted(rim, key=lambda p: p[1])[:max(3, len(rim) // 4)]
        low = sorted(rim, key=lambda p: -p[1])[:max(3, len(rim) // 4)]
        big = len(mats) > 150
        if kind == 'skel':
            # 1: a long crack and a grazed patch; a corner chipped
            # 2: a piece of the dome knocked off, an eye socket caved in, marrow running out of the crack
            # 3: a bigger piece of the dome gone, cheekbone / jaw broken off, a hole through the skull
            sock = cv.sockets()
            if s == 1:
                for (x, y) in pick(cv, inner, 2 + big): cv.crack(x, y, 13)
                for (x, y) in pick(cv, inner, 1 + big): cv.scuff(x, y, 3)
                cv.safe_chip(rim, 2); cv.safe_chip(top, 2)
            if s == 2:
                cv.safe_chip(top, 3)
                for (x, y) in pick(cv, sock, 1):
                    cv.cave(x, y, 2); cv.crack(x, y - 3, 8, -math.pi / 2)
                for (x, y) in pick(cv, inner, 1 + big):
                    pts = cv.crack(x, y, 12)
                    ex, ey = max(pts, key=lambda p: p[1]); cv.runoff(ex, ey + 1, 9, RED, DKRED)
                for (x, y) in pick(cv, deep, 1 if big else 0):
                    cv.cave(x, y, 2)
                    for a in (-2.0, 1.0): cv.crack(x + int(3 * math.cos(a)), y + int(3 * math.sin(a)), 7, a)
                cv.safe_chip(low, 3)
            if s == 3:
                cv.safe_chip(top, 4)
                cv.safe_chip(low, 3)
                for (x, y) in pick(cv, deep, 1 if big else 0):
                    cv.cave(x, y, 3)
                    for a in (-2.3, -0.8, 0.9): cv.crack(x + int(4 * math.cos(a)), y + int(4 * math.sin(a)), 7, a)
                    cv.runoff(x, y + 3, 9, RED, DKRED)
                for (x, y) in pick(cv, sock, 1): cv.cave(x, y, 3)
                # last stage is extreme: the skull is coming apart
                cv.safe_chip(top, 4); cv.safe_chip(rim, 3)
                for (x, y) in pick(cv, cv.inner(2) or inner, 1 + big):
                    cv.cave(x, y, 2 + big)
                    for a in (-1.9, 0.2, 2.4): cv.crack(x + int(3 * math.cos(a)), y + int(3 * math.sin(a)), 8, a)
                for (x, y) in pick(cv, inner, 2 + big):
                    pts = cv.crack(x, y, 9)
                    ex, ey = max(pts, key=lambda p: p[1]); cv.runoff(ex, ey + 1, 9 + cv.r.randint(0, 5), RED, DKRED)
                for (x, y) in pick(cv, inner, 1 + big): cv.scuff(x, y, 3)
        else:
            vis, eyes = cv.visor()
            # 1: a dent, a scrape down to bare metal, a crack in the visor glass
            # 2: a piece of shell torn off with wires hanging, an antenna snapped and sparking,
            #    the visor cracked across, oil running out of a dent
            # 3: a panel blown open (circuits, wires, spark), an eye smashed dark, oil pouring
            if s == 1:
                for (x, y) in pick(cv, inner, 1): cv.dent(x, y, 4)
                for (x, y) in pick(cv, mats, 2 + big): cv.scrape(x, y, 8)
                for (x, y) in pick(cv, vis, 1): cv.glass_crack(x, y, 8)
                for (x, y) in pick(cv, inner, 1 if len(mats) > 100 else 0):
                    cv.blast(x, y, 2); cv.runoff(x, y + 2, 6, BLACK, DGREY)
            if s == 2:
                for (x, y) in pick(cv, inner, 1 if len(mats) > 100 else 0): cv.blast(x, y, 3)
                cv.tear(rim, 2)
                cv.snap_antenna(clean)
                for (x, y) in pick(cv, vis, 1): cv.glass_crack(x, y, 9)
                for (x, y) in pick(cv, inner, 1):
                    cv.dent(x, y, 3); cv.runoff(x, y + 2, 8, BLACK, DGREY)
                cv.tear(rim, 3)
                for (x, y) in pick(cv, inner, 1 + big): cv.runoff(x, y, 10, BLACK, DGREY)
            if s == 3:
                for (x, y) in pick(cv, inner, 1 if len(mats) > 100 else 0):
                    pts = cv.blast(x, y, 5)
                    if pts: cv.guts(x, y, 2)
                cv.tear(rim, 3)
                if eyes:
                    ex, ey = cv.r.choice(eyes)
                    for (x, y) in eyes:
                        if abs(x - ex) <= 4 and abs(y - ey) <= 2: cv.put(x, y, DGREY if (x // 2 + y) % 2 else BLACK)
                    cv.put(ex, ey, LGREY)
                for (x, y) in pick(cv, inner, 1): cv.runoff(x, y, 11, BLACK, DGREY)
                # last stage is extreme: the head is coming apart
                for (x, y) in pick(cv, cv.inner(2) or inner, 1 if len(mats) > 80 else 0):
                    if cv.blast(x, y, 4): cv.guts(x, y, 2)
                cv.tear(rim, 4)
                for (x, y) in pick(cv, inner, 1 + big): cv.runoff(x, y, 13 + cv.r.randint(0, 4), BLACK, DGREY)
                for (x, y) in pick(cv, vis, 2): cv.glass_crack(x, y, 10)
    return tidy(out, clean)


def troll_wound(cv, x, y, r, bone):
    pts = [(xx, yy) for (xx, yy) in cv.blob(x, y, r) if cv.mat(xx, yy)]
    S = set(pts)
    for (xx, yy) in pts: cv.put(xx, yy, DKRED if (xx - x) ** 2 + (yy - y) ** 2 <= 2 else RED)
    if bone:
        for (xx, yy) in ((x, y), (x + 1, y), (x, y - 1)):
            if (xx, yy) in S: cv.put(xx, yy, WHITE if (xx, yy) == (x, y - 1) else LGREY)
    for (xx, yy) in {(xx + dx, yy + dy) for (xx, yy) in pts for dx, dy in N8 if cv.mat(xx + dx, yy + dy)} - S:
        if (xx, yy + 1) in S: cv.lite(xx, yy)
        else: cv.put(xx, yy, BLACK if (xx, yy - 1) in S else 9)
    return pts


def troll_more(out, clean, st, seed):
    """what makes each troll stage clearly worse than the last
    1 (75 %): a swollen bruised eye, a cut that bleeds, a nosebleed
    2 (50 %): a black eye, an open wound, blood running down the face"""
    if st == 3: return out
    out = [row[:] for row in out]
    cv = Hard(out, random.Random(seed * 17 + st), 'troll')
    mats = cv.mats()
    if len(mats) < 40: return out
    face = cv.face_pixels(FEAT['troll'], 12)
    if not face: return out
    low = sorted(face, key=lambda p: -p[1])[:max(3, len(face) // 6)]
    if st == 1:
        for (x, y) in pick(cv, face, 1): cv.bruise(x, y, 4, core=True)
        for (x, y) in pick(cv, face, 1):
            cv.cut(x, y, 4, 4); cv.runoff(x, y + 1, 7, RED, DKRED)
        for (x, y) in pick(cv, low, 1): cv.runoff(x, y, 8, RED, DKRED)
    if st == 2:
        for (x, y) in pick(cv, face, 1): cv.bruise(x, y, 5, core=True)
        for (x, y) in pick(cv, face, 1):
            pts = troll_wound(cv, x, y, 2, False)
            if pts:
                bx, by = max(pts, key=lambda p: p[1]); cv.runoff(bx, by + 1, 11, RED, DKRED)
        for (x, y) in pick(cv, low, 2): cv.runoff(x, y, 10 + cv.r.randint(0, 4), RED, DKRED)
    return tidy(out, clean)


def troll_extreme(out, clean, seed):
    """last stage for trolls: an eye knocked out of its socket, deep wounds with bone showing,
    a chunk of ear / scalp torn off with a bloody edge, blood pouring"""
    out = [row[:] for row in out]
    cv = Hard(out, random.Random(seed * 13 + 3), 'troll')
    mats = cv.mats()
    if len(mats) < 40: return tidy(out, clean)
    face = cv.face_pixels(FEAT['troll'], 12) or cv.inner(2) or mats
    big = len(mats) > 150
    rim = cv.rim(); top = sorted(rim, key=lambda p: p[1])[:max(3, len(rim) // 4)]
    # eye: a white blob in the upper half of the face goes dark and bloody
    ys = sorted(p[1] for p in face); mid = ys[len(ys) // 2] if ys else 0
    whites = [(x, y) for y in range(cv.H) for x in range(cv.W) if cv.p[y][x] == WHITE and cv.ok[y][x] and y <= mid
              and any((x - fx) ** 2 + (y - fy) ** 2 <= 36 for fx, fy in face[::7])]
    if whites:
        x0, y0 = cv.r.choice(whites); st = [(x0, y0)]; seen = {(x0, y0)}
        while st and len(seen) < 24:
            x, y = st.pop()
            for dx, dy in N8:
                q = (x + dx, y + dy)
                if q not in seen and cv.get(*q) in (WHITE, LGREY, GREY): seen.add(q); st.append(q)
        for (x, y) in seen: cv.put(x, y, DKRED)
        cx = sum(x for x, y in seen) // len(seen); cy = sum(y for x, y in seen) // len(seen)
        cv.put(cx, cy, BLACK); cv.put(cx + 1, cy, BLACK)
        cv.runoff(cx, cy + 1, 10 + cv.r.randint(0, 6), RED, DKRED)
    # deep wounds: dark-red pit, red rim, lit upper lip, bone showing in the middle, blood running
    for (x, y) in pick(cv, face, 2 + big):
        r = 3
        pts = [(xx, yy) for (xx, yy) in cv.blob(x, y, r) if cv.mat(xx, yy)]
        S = set(pts)
        for (xx, yy) in pts: cv.put(xx, yy, DKRED if (xx - x) ** 2 + (yy - y) ** 2 <= 2 else RED)
        for (xx, yy) in ((x, y), (x + 1, y), (x, y - 1)):
            if (xx, yy) in S: cv.put(xx, yy, WHITE if (xx, yy) == (x, y - 1) else LGREY)   # bone in the wound
        for (xx, yy) in {(xx + dx, yy + dy) for (xx, yy) in pts for dx, dy in N8 if cv.mat(xx + dx, yy + dy)} - S:
            if (xx, yy + 1) in S: cv.lite(xx, yy)
            else: cv.put(xx, yy, BLACK if (xx, yy - 1) in S else 9)
        if pts:
            bx, by = max(pts, key=lambda p: p[1]); cv.runoff(bx, by + 1, 10 + cv.r.randint(0, 6), RED, DKRED)
    # torn chunk: the new edge bleeds
    res = cv.safe_chip(top, 3)
    if res:
        gone, edge = res
        for (xx, yy) in edge:
            for dx, dy in N4:
                if cv.get(xx + dx, yy + dy) in (9, 8): cv.put(xx + dx, yy + dy, RED)
        low = [p for p in edge if cv.get(*p) == BLACK]
        if low:
            bx, by = max(low, key=lambda p: p[1]); cv.runoff(bx, by + 1, 8, RED, DKRED)
    return tidy(out, clean)


def tidy(out, clean):
    """nothing may float: added pixels (wires, sparks, drops) on the block border could hang in mid-air
    next to an empty neighbour block, so they go; then any piece that does not reach the block edge
    and holds none of the original sprite goes too"""
    H = len(out); W = len(out[0])
    for y in range(H):
        for x in range(W):
            if clean[y][x] == 0 and (x in (0, W - 1) or y in (0, H - 1)): out[y][x] = 0
    seen = set()
    for y0 in range(H):
        for x0 in range(W):
            if out[y0][x0] == 0 or (x0, y0) in seen: continue
            comp = [(x0, y0)]; seen.add((x0, y0)); i = 0
            while i < len(comp):
                x, y = comp[i]; i += 1
                for dx, dy in N8:
                    xx, yy = x + dx, y + dy
                    if 0 <= xx < W and 0 <= yy < H and (xx, yy) not in seen and out[yy][xx]: seen.add((xx, yy)); comp.append((xx, yy))
            if not any(clean[y][x] for x, y in comp):
                for x, y in comp: out[y][x] = 0
    return out


def oil(px):
    """the game's red blood squirt as black oil: red -> black, a dark grey sheen on the
    upper-left edge of every drop (robots never bleed)."""
    H, W = len(px), len(px[0]); out = [r[:] for r in px]
    for y in range(H):
        for x in range(W):
            v = px[y][x]
            if v in (RED, DKRED):
                edge = (y == 0 or not px[y - 1][x]) or (x == 0 or not px[y][x - 1])
                out[y][x] = GREY if edge else DGREY        # dark oil with a sheen; black vanished on the dark fence
    return out
