#!/usr/bin/env python3
"""XMLH v0.70: extra goalie death fragments, using unmodified ORIGINAL ROM art.

The game uses species 4 and animation ID 3 when a goalie is killed. This
creates an alternate species-4 animation list with a larger frame sequence.
The original frame records and each original sprite piece are preserved.
Only already-existing small sprite pieces from the SAME original goalie death
animation are duplicated and moved, keeping their palette XOR and tile data.
No new blood or eyeballs on skeletons, and no arena changes.

Inputs: unmodified user Hockey ROM and the previous v0.6.1 three-species
patch output. Do not distribute modified ROMs; distribute BPS patches only.
"""
import argparse,hashlib,json,struct,zlib
from pathlib import Path
U16=lambda b,i:struct.unpack_from('>H',b,i)[0]
U32=lambda b,i:struct.unpack_from('>I',b,i)[0]
def W16(b,i,v):struct.pack_into('>H',b,i,v)
def W32(b,i,v):struct.pack_into('>I',b,i,v)

# The source record has eleven pointers (0..10). 3 is the goalie death anim.
SPECIES=4
TABLE_PTR=0x1C48C+4*SPECIES
GOALIE_LIST=0x1C408
GOALIE_ANIM=0x1FEF2
NEW_LIST=0x1BFA00
NEW_ANIM=0x1BFA40
NEW_FRAME_BASE=0x1BFB00
CHECK=0x1FFD7C

# Frame X/Y coordinates for copied original goo/armor fragments.
# A little extra debris builds naturally during the disintegration sequence.
EXTRAS={
 0:[],1:[],2:[],
 3:[(-43,-45,6,2)],
 4:[(36,-45,6,2),(-45,-31,7,1)],
 5:[(40,-29,6,2),(-49,-23,7,1)],
 6:[(46,-24,6,2),(-54,-10,7,1),(30,-47,6,2)],
 7:[(-48,-3,6,2),(48,-5,7,1),(3,-55,6,2)],
 8:[(-39,12,6,2),(37,8,7,1),(-6,-52,6,2)],
 9:[(-29,24,6,2),(29,24,7,1),(4,-41,6,2)],
 10:[(-20,31,6,2),(23,31,7,1)]
}
# (x,y,source_frame_index,source_piece_index) 6.2 and 7.1 are
# small original falling debris sprites with unchanged palette information.


def frame_orig(b,anim):
 n=b[anim+3];v=U16(b,anim+8);at=anim+(v>>2);base=U32(b,anim+4)
 out=[]
 for i in range(n):
  offs=struct.unpack_from('>h',b,at+2*i)[0]
  p=base+offs
  assert 0<p<len(b)-2
  pieces=[bytes(b[p+2+6*j:p+8+6*j]) for j in range(U16(b,p))]
  out.append(pieces)
 return out

def build(original_path,prepatched_path,output,manifest):
 original=Path(original_path).read_bytes();src=Path(prepatched_path).read_bytes()
 assert len(original)==len(src)==0x200000
 assert zlib.crc32(original)==0x3529180F
 assert U32(src,TABLE_PTR)==GOALIE_LIST
 assert U32(src,GOALIE_LIST+3*4)==GOALIE_ANIM
 assert set(src[NEW_LIST:0x1C0000])=={0},'reserved data area occupied'
 frames=frame_orig(src,GOALIE_ANIM)
 assert len(frames)==11
 b=bytearray(src)
 # GOALIE_LIST is only eleven entries; do not touch other shared species.
 b[NEW_LIST:NEW_LIST+11*4]=src[GOALIE_LIST:GOALIE_LIST+11*4]
 W32(b,NEW_LIST+3*4,NEW_ANIM)
 W32(b,TABLE_PTR,NEW_LIST)
 W16(b,NEW_ANIM,U16(src,GOALIE_ANIM))
 b[NEW_ANIM+2]=src[GOALIE_ANIM+2]
 b[NEW_ANIM+3]=11
 W32(b,NEW_ANIM+4,NEW_FRAME_BASE)
 # The original goalie death animation has eight directional variants.
 for v in range(8):W16(b,NEW_ANIM+8+2*v,(0x30)*4)
 at=NEW_FRAME_BASE
 offsets=[];manifest_frames=[]
 for i,orig in enumerate(frames):
  offsets.append(at-NEW_FRAME_BASE)
  added=[]
  for x,y,source_frame,source_piece in EXTRAS.get(i,[]):
   piece=frames[source_frame][source_piece]
   # Only duplicate the actual ORIGINAL graphics. Keep size, attribute, tile.
   assert len(piece)==6
   new=struct.pack('>bb',x,y)+piece[2:]
   added.append(new)
  assert len(added)<=3
  W16(b,at,len(orig)+len(added));at+=2
  for piece in orig+added:
   b[at:at+6]=piece;at+=6
  manifest_frames.append({'frame':i,'original_pieces':len(orig),'added_pieces':len(added),'total_pieces':len(orig)+len(added)})
 assert at<0x1C0000,(hex(at))
 for i,o in enumerate(offsets):W16(b,NEW_ANIM+0x30+i*2,o)
 # Important: recalibrate both full-ROM original-game checksum and Sega header checksum.
 W32(b,CHECK,sum(U32(b,i) for i in range(0,0x1FFD60,4) if i!=0x18C)&0xffffffff)
 W16(b,0x18E,0)
 W16(b,0x18E,sum(U16(b,i) for i in range(0x200,len(b),2))&0xffff)
 assert U32(b,CHECK)==sum(U32(b,i) for i in range(0,0x1FFD60,4) if i!=0x18C)&0xffffffff
 assert U16(b,0x18E)==sum(U16(b,i) for i in range(0x200,len(b),2))&0xffff
 assert U32(b,TABLE_PTR)==NEW_LIST
 assert U32(b,NEW_LIST+3*4)==NEW_ANIM
 for i in range(11):
  newpieces=frame_orig(b,NEW_ANIM)[i]
  assert newpieces[:len(frames[i])]==frames[i]
 # No original team, arena, or original frame graphics overwritten.
 assert b[0x18D8A:0x18D8A+23*0x9E]==src[0x18D8A:0x18D8A+23*0x9E]
 assert b[GOALIE_ANIM:GOALIE_ANIM+0x150]==src[GOALIE_ANIM:GOALIE_ANIM+0x150]
 # Original renderer's sprite tile addresses not altered, only extra references.
 output=Path(output);output.parent.mkdir(parents=True,exist_ok=True);output.write_bytes(b)
 m={'feature':'Hockey expanded goalie disintegration using original ROM debris art',
    'source_crc32':f'{zlib.crc32(src):08X}','output_crc32':f'{zlib.crc32(b):08X}',
    'original_crc32':f'{zlib.crc32(original):08X}',
    'source_sha256':hashlib.sha256(src).hexdigest(),'output_sha256':hashlib.sha256(b).hexdigest(),
    'new_species4_list':hex(NEW_LIST),'new_goalie_anim':hex(NEW_ANIM),
    'frame_count':11,'animation_speed_word':U16(b,NEW_ANIM),
    'additional_pieces':sum(v['added_pieces'] for v in manifest_frames),
    'frames':manifest_frames,'original_art_reused_exactly':True,
    'skeleton_blood_eyeballs_added':False,'original_arena_records_unchanged':True,
    'status':'structural checks passed, runtime test pending'}
 Path(manifest).write_text(json.dumps(m,indent=2)+'\n');print(json.dumps(m,indent=2))
if __name__=='__main__':
 parser=argparse.ArgumentParser();
 for x in ['original','previous','output','manifest']:parser.add_argument(x,type=Path)
 a=parser.parse_args();build(a.original,a.previous,a.output,a.manifest)
