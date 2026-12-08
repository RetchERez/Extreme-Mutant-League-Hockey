"""Parse Hockey fight animations (research + build helper)."""
import struct
U8=lambda d,a:d[a]; S8=lambda d,a:struct.unpack_from('b',d,a)[0]
U16=lambda d,a:struct.unpack_from('>H',d,a)[0]; U32=lambda d,a:struct.unpack_from('>I',d,a)[0]
SIZE_TILES=None
def anim_frames(d, anim, dirn=0):
    nfr=d[anim+3]; base=U32(d,anim+4); w=U16(d,anim+8+2*dirn); flip=(w&3)
    a0=anim+(w>>2); out=[]
    for f in range(nfr):
        fo=U16(d,a0+2*f); fr=base+fo; n=U16(d,fr); pcs=[]
        for i in range(n):
            p=fr+2+6*i; pcs.append(dict(dx=S8(d,p),dy=S8(d,p+1),size=d[p+2],flags=d[p+3],tile=U16(d,p+4)))
        out.append(dict(addr=fr,flip=flip,pieces=pcs))
    return out
def sets(d):
    r={}
    for t,base in ((0,0x1D0F4),(2,0x1D108),(3,0x1D11C)):
        r[t]=[U32(d,base+4*i) for i in range(5)]
    return r

SZ={}  # size byte low nibble -> (w,h) tiles; Genesis: bits 3-2 = w-1, bits 1-0 = h-1
def wh(size): return ((size>>2)&3)+1, (size&3)+1
def tile_px(d, idx):
    a=idx*32; t=d[a:a+32]; px=[]
    for r in range(8):
        row=[]
        for b in t[4*r:4*r+4]: row += [b>>4, b&15]
        px.append(row)
    return px
def render(d, frame, pal, flipx=False):
    """returns (img RGBA, ox, oy) image of frame; origin at (ox,oy)"""
    from PIL import Image
    pcs=frame['pieces']; xs=[];ys=[]
    for p in pcs:
        w,h=wh(p['size']); xs+=[p['dx'],p['dx']+8*w]; ys+=[p['dy'],p['dy']+8*h]
    x0,y0=min(xs),min(ys); W,H=max(xs)-x0,max(ys)-y0
    im=Image.new('RGBA',(W,H),(0,0,0,0)); P=im.load()
    for p in reversed(pcs):
        w,h=wh(p['size']); hf=p['flags']&8; vf=p['flags']&16
        for tx in range(w):
            for ty in range(h):
                t=tile_px(d,p['tile']+tx*h+ty)
                for yy in range(8):
                    for xx in range(8):
                        c=t[yy][xx]
                        if c: P[p['dx']-x0+8*tx+xx, p['dy']-y0+8*ty+yy]=pal[c]+(255,)
    return im,-x0,-y0
