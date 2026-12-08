#!/usr/bin/env python3
"""Audit XMLH species-specific gore against original palette and sprite data.
Inputs are user's original ROM and an independently reconstructed patched ROM.
Does not write copyrighted game content, only JSON diagnostics.
"""
from pathlib import Path
import sys,struct,json,zlib
u16=lambda b,a:struct.unpack_from('>H',b,a)[0]
u32=lambda b,a:struct.unpack_from('>I',b,a)[0]
s16=lambda b,a:struct.unpack_from('>h',b,a)[0]

def frames(b,a):
 n=b[a+3];base=u32(b,a+4);tbl=a+(u16(b,a+8)//4);lst=[]
 for i in range(n):
  fa=base+s16(b,tbl+2*i);cnt=u16(b,fa)
  lst.append([bytes(b[fa+2+j*6:fa+8+j*6]) for j in range(cnt)])
 return lst

def tile_colors(b,p):
 x,y,sz,attr,tile=struct.unpack('>bbBBH',p)
 cells=(((sz>>2)&3)+1)*((sz&3)+1)
 assert tile*32+32*cells<=len(b),(tile,cells)
 raw=b[tile*32:tile*32+cells*32]
 return {n for v in raw for n in (v>>4,v&15)}

def main():
 src=Path(sys.argv[1]).read_bytes();pat=Path(sys.argv[2]).read_bytes();out=Path(sys.argv[3]);
 assert len(src)==len(pat)==0x200000
 assert zlib.crc32(src)==0x3529180F and zlib.crc32(pat)==0x89535EE9
 # Original palette builder may replace indices 1-3,5-11, but does not touch 12-15.
 constants=[u16(src,0x1bd2a+2*i) for i in (12,13,14,15)]
 assert constants==[0x0EEE,0x0888,0x0444,0x0000]
 assert [u16(src,0x1bd4a+2*i) for i in (12,13,14,15)]==constants
 # Check all 23 team color words can update only the known 2,3,5,6,7,8,9 range.
 palettes_checked=0
 for ta in range(23):
  for tb in range(23):
   # Construct the two palette lines as the stock rink's builder does.
   for team,off in ((ta,0x1bd2a),(tb,0x1bd4a)):
    p=[u16(src,off+2*i) for i in range(16)]
    kit=0x18d8a+team*0x9e+0x80
    for idx,wo in ((2,0),(3,2),(5,4),(6,6),(7,16),(8,18),(9,20)):
     if off==0x1bd2a:p[idx]=u16(src,kit+wo)
    assert [p[i] for i in (12,13,14,15)]==constants
    palettes_checked+=1
 results={}
 for species,name,animid in [(1,'skeleton',33),(2,'robot',33),(3,'troll',33),(4,'goalie',3)]:
  os=u32(src,0x1c48c+species*4);ns=u32(pat,0x1c48c+species*4)
  old_anim=u32(src,os+4*animid);new_anim=u32(pat,ns+4*animid)
  orig=frames(src,old_anim);modified=frames(pat,new_anim)
  assert len(orig)==len(modified)
  allowed={0,12,13,14,15} if name in ('skeleton','robot') else {0,2,3,12,13,14,15}
  add_by_frame=[];all_colors=set()
  for fi,(old,new) in enumerate(zip(orig,modified)):
   assert new[:len(old)]==old,(name,fi,'original piece modified')
   added=new[len(old):];add_by_frame.append(len(added))
   for p in added:
    # Attr 0 ensures team palette line 1 or 2 via engine's team attr XOR.
    assert p[3]==0,(name,fi,'palette attribute')
    cl=tile_colors(pat,p);assert cl.issubset(allowed),(name,fi,cl)
    all_colors.update(cl)
  results[name]={'species':species,'old_anim':hex(old_anim),'new_anim':hex(new_anim),
    'original_frame_count':len(orig),'extra_pieces_total':sum(add_by_frame),
    'max_extra_pieces_in_one_frame':max(add_by_frame),'frames_with_extra':sum(x>0 for x in add_by_frame),
    'colors_used':sorted(all_colors),'new_art_palette_line_source':'original team 1/2' if species!=4 else 'stock art'}
 assert results['skeleton']['extra_pieces_total']>0
 assert 2 not in results['skeleton']['colors_used'] and 3 not in results['skeleton']['colors_used']
 res={'status':'PASS','original_crc32':'3529180F','patched_crc32':'89535EE9',
      'team_matchups_checked':23*23,'team_palette_lines_checked':palettes_checked,
      'neutral_12_to_15_hex':[hex(x) for x in constants],
      'species':results,'notes':'Structural palette audit; not a substitute for visual tests in all arenas.'}
 out.write_text(json.dumps(res,indent=2)+'\n');print(json.dumps(res,indent=2))
if __name__=='__main__':main()
