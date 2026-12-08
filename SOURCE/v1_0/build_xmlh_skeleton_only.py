#!/usr/bin/env python3
"""XMLH v0.5.2 species-corrected skeleton fragmentation and XOR palette fix.

Input original CRC32 3529180F. Outputs development ROM (local only)
and manifest. Only skeleton species id 1 gets new bones-only death.

Original format investigated by scheeseman486/mightyweenie under BSD-3-Clause:
- game/src/rom/gfx.gd
- game/src/sim/player_anims.gd
- game/src/custom/custom_player.gd
No code copied from those files.
"""
from pathlib import Path
from PIL import Image, ImageDraw
import struct, zlib, hashlib, sys, json

BASE_CRC=0x3529180F
S_LIST=0x1BF000
S_ANIM=0x1BF100
S_FRAMES=0x1BF200
TILES=0x1BEA00
TILES_LIMIT=0x1BF000
ORIG_LIST=0x1C264
ORIG_ANIM=0x3F2FC
LIST_TABLE=0x1C48C
CHECK_EXPECTED=0x1FFD7C


def u16(b,p):return struct.unpack_from('>H',b,p)[0]
def u32(b,p):return struct.unpack_from('>I',b,p)[0]
def w16(b,p,v):struct.pack_into('>H',b,p,v)
def w32(b,p,v):struct.pack_into('>I',b,p,v)
def s8(x):return x if x<128 else x-256

def read_orig_frames(b):
    anim=ORIG_ANIM
    assert u16(b,anim)==64 and b[anim+2]==1 and b[anim+3]==9
    base=u32(b,anim+4)
    variants=[u16(b,anim+8+i*2) for i in range(8)]
    orig=[]
    for i in range(9):
        ptr=anim+(variants[0]>>2)+i*2
        frame=base+struct.unpack_from('>h',b,ptr)[0]
        pieces=[bytes(b[frame+2+k*6:frame+8+k*6]) for k in range(u16(b,frame))]
        orig.append(pieces)
    return orig

def packtiles(im):
    assert im.mode=='P' and im.width%8==0 and im.height%8==0
    out=bytearray()
    for x0 in range(0,im.width,8):
      for y0 in range(0,im.height,8):
       for y in range(8):
        for x in range(0,8,2):
         a=im.getpixel((x0+x,y0+y));z=im.getpixel((x0+x+1,y0+y)); assert 0<=a<16 and 0<=z<16
         out.append(a*16+z)
    return bytes(out)

def bone(i):
 im=Image.new('P',(8,16),0);d=ImageDraw.Draw(im)
 # ivory long bone, shadow and joints. Rotates through four hand-authored poses
 if i%2==0:
  d.line((2+(i==2),3,5,12),fill=11,width=4)
  d.line((2,3,5,12),fill=9,width=2)
  d.ellipse((0,1,5,5),fill=10);d.ellipse((2,11,7,15),fill=10)
  d.point((1,2),fill=9);d.point((6,13),fill=9)
 else:
  d.line((5,3,2+(i==3),12),fill=11,width=4)
  d.line((5,3,2,12),fill=9,width=2)
  d.ellipse((3,0,7,5),fill=10);d.ellipse((0,10,5,15),fill=10)
  d.point((6,2),fill=9);d.point((1,13),fill=9)
 return im

def ribs(i):
 im=Image.new('P',(16,16),0);d=ImageDraw.Draw(im)
 for j in range(3):
  off=(i&1)
  d.arc((2+j*1+off,1+j*2,12+j*1,9+j*2),0,170,fill=11,width=3)
  d.arc((3+j*1+off,1+j*2,11+j*1,9+j*2),0,155,fill=9,width=1)
 d.line((8,3,8+(i-1),12),fill=10,width=2)
 return im

def jaw(i):
 im=Image.new('P',(8,8),0);d=ImageDraw.Draw(im)
 for x,y in [(1,1),(2,2),(3,2),(4,2),(5,2),(6,1)]:
  d.point(((x+i)%8,y),fill=10)
 d.arc((0,0,7,7),0,180,fill=9,width=2)
 d.point((2,5),fill=11);d.point((5,5),fill=11)
 return im

def shards(i):
 im=Image.new('P',(8,8),0);d=ImageDraw.Draw(im)
 pts=[[(1,0),(3,2),(2,5),(6,7)],[(6,0),(4,3),(5,7),(2,6)],[(1,6),(2,2),(6,1),(4,7)],[(4,1),(1,3),(5,4),(6,7)]][i]
 d.line(pts,fill=10,width=2);d.point(pts[0],fill=9)
 return im

def skull(i):
 im=Image.new('P',(16,16),0);d=ImageDraw.Draw(im)
 dx=(i%2)*2
 d.ellipse((3+dx,1,12+dx,11),fill=11)
 d.ellipse((4+dx,2,11+dx,9),fill=9)
 d.rectangle((5+dx,10,10+dx,13),fill=10)
 d.rectangle((5+dx,7,6+dx,8),fill=5)
 d.rectangle((10+dx,7,11+dx,8),fill=5)
 d.point((8+dx,10),fill=5)
 for x in range(6+dx,11+dx,2):d.point((x,12),fill=9)
 return im

ART={"long_bone":bone,"ribcage":ribs,"jaw":jaw,"splinters":shards,"skull_fragment":skull}
# The rink's player palette lines 1 and 2 both have neutral, fixed 12-15:
# 12 white, 13 mid-grey, 14 dark-grey, 15 black.
# Previous 9/10/11 indices were team/ice dependent and created colored bones.
BONE_REMAP={0:0,9:12,10:13,11:14,5:15}
def neutral_bone(im):
    im=im.copy()
    im.putdata([BONE_REMAP[int(c)] for c in im.getdata()])
    assert set(im.getdata()).issubset({0,12,13,14,15})
    return im

# Hand-placed debris positions across 9 original frames.
PATHS={
 "long_bone":[(-7,-24),(-19,-27),(-30,-31),(-41,-26),(-48,-20),(-54,-9),(-52,0),(-48,11),(-39,22)],
 "ribcage":[(11,-18),(17,-22),(23,-27),(31,-24),(38,-18),(41,-6),(41,6),(39,15),(32,23)],
 "jaw":[(-10,-16),(-16,-18),(-21,-20),(-25,-22),(-31,-17),(-35,-12),(-39,-3),(-36,9),(-33,16)],
 "splinters":[(2,-12),(5,-17),(9,-19),(12,-22),(18,-17),(24,-10),(30,-2),(36,8),(40,16)],
 "skull_fragment":[(-13,-28),(-16,-28),(-18,-30),(-20,-28),(-23,-27),(-29,-17),(-30,-8),(-30,3),(-25,11)]
}
# Concurrent additional sprite pieces limited to four. At no moment new blood/eye effects.
SCHEDULE=[['long_bone'],['long_bone','ribcage'],['long_bone','ribcage','skull_fragment'],
 ['long_bone','ribcage','skull_fragment','jaw'],
 ['long_bone','ribcage','skull_fragment','splinters'],
 ['long_bone','ribcage','jaw','splinters'],
 ['long_bone','ribcage','jaw','splinters'],
 ['long_bone','jaw','splinters'],['ribcage','jaw','splinters']]

def palette(b):
 cols=[]
 for k in range(16):
  v=u16(b,0x1BD2A+2*k)
  cols.append((round((v>>1&7)*255/7),round((v>>5&7)*255/7),round((v>>9&7)*255/7)))
 return cols

def build(source,out,manifest,preview):
 src=source.read_bytes()
 assert len(src)==0x200000 and zlib.crc32(src)==BASE_CRC,(len(src),hex(zlib.crc32(src)))
 r=bytearray(src)
 # Validate zero-fill candidate; no claim that runtime hasn't used it elsewhere.
 assert set(r[TILES:0x1BF900])=={0}
 assert u32(r,LIST_TABLE+4)==ORIG_LIST
 assert u32(r,LIST_TABLE)==ORIG_LIST
 oldptrs=[u32(r,LIST_TABLE+i*4) for i in range(7)]
 original=read_orig_frames(r)
 # Preserve the list for species 0 (referee). Distinct list for 1 (skeleton).
 r[S_LIST:S_LIST+35*4]=r[ORIG_LIST:ORIG_LIST+35*4]
 w32(r,S_LIST+33*4,S_ANIM)
 w32(r,LIST_TABLE+4,S_LIST)
 for i in (0,2,3,4,5,6):assert u32(r,LIST_TABLE+i*4)==oldptrs[i]
 # Sprite tile graphics in the ROM-addressable original 2MiB window.
 assetdata={};at=TILES
 for name,draw in ART.items():
  imgs=[neutral_bone(draw(i)) for i in range(4)];length=len(packtiles(imgs[0]));offsets=[]
  for im in imgs:
   buf=packtiles(im);assert at%32==0 and at+len(buf)<=TILES_LIMIT
   r[at:at+len(buf)]=buf;offsets.append(at);at+=len(buf)
  assetdata[name]={"offsets":offsets,"dims":list(imgs[0].size),"bytes":length*4}
 # New 9-frame record: stock speed and 8 variants, originally shared and all unchanged.
 w16(r,S_ANIM,64);r[S_ANIM+2]=1;r[S_ANIM+3]=9;w32(r,S_ANIM+4,S_FRAMES)
 list_base=S_ANIM+0x30
 for direction in range(8):w16(r,S_ANIM+8+direction*2,(list_base-S_ANIM)*4)
 frameptr=S_FRAMES;frameoffs=[]
 for i,oldpieces in enumerate(original):
  frameoffs.append(frameptr-S_FRAMES)
  pieces=list(oldpieces)
  for name in SCHEDULE[i]:
   xx,yy=PATHS[name][i];off=assetdata[name]['offsets'][i%4]
   w,h=assetdata[name]['dims']; size=((w//8-1)<<2)|(h//8-1)
   pieces.append(struct.pack('>bbBBH',xx,yy,size,0x00,off//32))
  assert len(pieces)<=9
  w16(r,frameptr,len(pieces));frameptr+=2
  for piece in pieces:r[frameptr:frameptr+6]=piece;frameptr+=6
 assert frameptr<0x1BF900
 for j,off in enumerate(frameoffs):w16(r,list_base+j*2,off)
 # Adjust the game checksum to match new native data; no bypass of checksum routine.
 assert u32(r,CHECK_EXPECTED)==0x3583AC09
 newvalue=sum(u32(r,x) for x in range(0,0x1FFD60,4) if x!=0x18C)&0xffffffff
 w32(r,CHECK_EXPECTED,newvalue)
 w16(r,0x18E,0)
 sega=sum(u16(r,x) for x in range(0x200,len(r),2))&65535
 w16(r,0x18E,sega)
 assert sum(u32(r,x) for x in range(0,0x1FFD60,4) if x!=0x18C)&0xffffffff==u32(r,CHECK_EXPECTED)
 assert u32(r,S_LIST+33*4)==S_ANIM
 assert u32(r,LIST_TABLE+4)==S_LIST
 assert u32(r,LIST_TABLE+0*4)==ORIG_LIST
 assert u32(r,LIST_TABLE+2*4)==oldptrs[2]
 assert src[0x1C48C+4*2:0x1C48C+4*3]==r[0x1C48C+4*2:0x1C48C+4*3]
 # All original pieces remain in every frame, and all additions point to valid ROM tiles.
 for fi in range(9):
  fp=S_FRAMES+frameoffs[fi];n=u16(r,fp)
  assert n==len(original[fi])+len(SCHEDULE[fi])
  for j,piece in enumerate(original[fi]):assert r[fp+2+j*6:fp+8+j*6]==piece
  for j in range(n):
   p=fp+2+j*6;tile=u16(r,p+4);size=r[p+2]
   cells=(((size>>2)&3)+1)*((size&3)+1)
   assert tile>=0x800 and tile*32+cells*32<=len(r)
   if j>=len(original[fi]):
    assert r[p+3]==0x00, 'Use team attribute XOR, yielding palette line 1 for team A and line 2 for team B'
    tilebytes=r[tile*32:tile*32+cells*32]
    assert all(((q>>4) in (0,12,13,14,15) and (q&15) in (0,12,13,14,15)) for q in tilebytes)
 out.write_bytes(r)
 # Render first frame and progression for visual QA using original Genesis palette.
 cols=palette(src)
 # For preview, use constant player-line grayscale 12-15 rather than rink line-3 color slot.
 W=9*148;H=168;im=Image.new('RGB',(W,H),(27,28,35));d=ImageDraw.Draw(im)
 for t in range(9):
  frame=Image.new('RGBA',(126,126),(0,0,0,0))
  for name in SCHEDULE[t]:
   art=neutral_bone(ART[name](t%4));aw,ah=art.size
   temp=Image.new('RGBA',art.size)
   temp.putdata([(*cols[c],255) if c else (0,0,0,0) for c in art.getdata()])
   x,y=PATHS[name][t];frame.alpha_composite(temp,(int(x+61),int(y+55)))
  scale=1
  im.paste(frame,(t*148+8,10),frame)
  d.text((t*148+10,139),f'FRAME {t+1}',fill='white')
 im.save(preview)
 data={
  'project':'XMLH species-corrected skeleton death', 'status':'binary validation; deterministic emulator comparison planned',
  'source_crc32':f'{zlib.crc32(src):08X}', 'target_crc32':f'{zlib.crc32(r):08X}',
  'source_sha256':hashlib.sha256(src).hexdigest(),'target_sha256':hashlib.sha256(r).hexdigest(),
  'sizes':[len(src),len(r)],'skeleton_species_id':1,'robot_species_id':2,'troll_species_id':3,
  'changed_species_animation_list':'0x01C490 (species 1 only)','species_0_referee_unchanged':True,
  'original_death_animation':'0x03F2FC','new_list':f'0x{S_LIST:06X}',
  'new_animation':f'0x{S_ANIM:06X}', 'new_frame_base':f'0x{S_FRAMES:06X}',
  'original_piece_bytes_retained':True,'asset_pieces_per_frame':list(map(len,SCHEDULE)),
  'asset_types':list(ART), 'sprite_tile_offsets':{k:[f'0x{x:06X}' for x in v['offsets']] for k,v in assetdata.items()},
  'new_debris_palette_lines':[1,2],'debris_sprite_attr':'0x00','blood_assets_added':False,'eyeball_assets_added':False,'new_skeleton_debris_concurrent_max':4,
  'palette_indices_used':[12,13,14,15],
  'palette_basis':'team A attr 0x20 XOR piece 0x00 = palette line 1; team B attr 0x40 XOR 0x00 = palette line 2; both indices 12-15 are neutral',
  'internal_rom_checksum':f'{newvalue:08X}','sega_header_checksum':f'{sega:04X}',
  'caveats':['Uses zero-filled low ROM area pending runtime tracing',
    'Sprite flicker/performance should be tested in emulators and real hardware',
    'Existing stock explosion colors are retained',
    'No other species damage or deaths were modified']}
 manifest.write_text(json.dumps(data,indent=2)+'\n')
 print(json.dumps({k:data[k] for k in ('source_crc32','target_crc32','asset_types','new_skeleton_debris_concurrent_max')},indent=2))

if __name__=='__main__':
 if len(sys.argv)!=5:sys.exit('usage: build_xmlh_skeleton_only.py SOURCE.md TARGET.md MANIFEST.json PREVIEW.png')
 build(*[Path(p) for p in sys.argv[1:]])
