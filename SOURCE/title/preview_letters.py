import sys, numpy as np
sys.path.insert(0, 'src/title'); import logo_art as la
from PIL import Image, ImageDraw
L = np.load('qa/title/hk_logo_layer.npy')
pal = {0: (255, 0, 255), 17: (252, 0, 0), 18: (180, 0, 0), 19: (108, 0, 0), 20: (36, 0, 0), 21: (252, 252, 252)}
def draw(parts, path, S=7, gap=3):
    parts = [la.trim(p) for p in parts]; h = max(p.shape[0] for p in parts); W = sum(p.shape[1] + gap for p in parts)
    im = Image.new('RGB', (W * S, h * S), pal[0]); d = ImageDraw.Draw(im); x0 = 0
    for p in parts:
        for y in range(p.shape[0]):
            for x in range(p.shape[1]):
                d.rectangle([(x0 + x) * S, y * S, (x0 + x) * S + S - 1, y * S + S - 1], fill=pal[int(p[y, x])])
        x0 += p.shape[1] + gap
    im.save(path)
E, M, T = la.letters_from_logo(L)
draw([E, la.letter_X(), T, la.letter_R(), L[8:62, 86:116], L[8:62, 166:192]], 'qa/title/letters_compare.png')
ex, ml = la.build(L, scale=False)
draw([ex], 'qa/title/extreme_full.png', S=4, gap=0)
