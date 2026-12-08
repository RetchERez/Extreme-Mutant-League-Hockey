#!/usr/bin/env python3
"""Corrected MLF absolute death-state debris patch. Requires clean DCE29C9D ROM."""
import sys,struct,zlib,json,hashlib
from pathlib import Path
U16=lambda b,a:struct.unpack_from('>H',b,a)[0]
U32=lambda b,a:struct.unpack_from('>I',b,a)[0]
def W16(b,a,v):struct.pack_into('>H',b,a,v)
def W32(b,a,v):struct.pack_into('>I',b,a,v)
# (source frame, source piece, x, y), same-group original debris, no added organic colors.
# The death initializer at C958C sets absolute frame counters, not generic animation offsets.
# Each entry is (orientation, [(absolute frame, [(source absolute frame, piece, x, y)])]).
PLAN={
0:(1,{51:[(51,3,-32,-30)],52:[(51,4,-37,-35),(51,3,20,-35)],53:[(51,5,-41,-25),(51,4,25,-26)],54:[(54,4,-43,-15)],83:[(83,0,24,-30)],84:[(83,1,30,-35),(83,2,-34,-35)],85:[(83,2,36,-25),(83,3,-40,-26)],86:[(86,4,42,-15)]}),
1:(3,{39:[(40,4,17,-66)],40:[(40,4,-65,-55),(38,8,23,-63)],41:[(40,4,-71,-42),(38,8,28,-53)],42:[(40,4,-73,-29),(38,8,34,-35)],43:[(40,4,-73,-15),(38,8,39,-18)],44:[(44,3,-74,-12),(42,9,43,-12)],45:[(44,3,-76,-8),(42,9,46,-8)],46:[(44,3,-77,-5),(42,9,48,-5)]}),
2:(2,{43:[(43,3,-30,-45)],44:[(43,3,-35,-52),(44,3,22,-45)],45:[(43,3,-42,-45),(44,3,27,-43)],46:[(43,3,-48,-33),(46,4,33,-25)],47:[(43,3,-50,-23),(46,4,38,-19)],48:[(43,3,-52,-14),(46,4,42,-12)],49:[(43,3,-54,-8),(46,4,45,-8)]}),
3:(2,{33:[(33,2,-34,-26)],34:[(33,2,-38,-32),(33,3,32,-29)],35:[(33,2,-42,-29),(33,3,36,-25)],36:[(33,2,-46,-22),(33,3,40,-20)],37:[(33,2,-49,-16),(33,3,44,-14)],38:[(33,2,-52,-10)],39:[(33,3,48,-8)]})}
def checksum(b):
 W32(b,0xfff38,sum(U32(b,a) for a in range(0,0xfff1c,4) if a!=0x18c)&0xffffffff)
 W16(b,0x18e,sum(U16(b,a) for a in range(0x200,len(b),2))&65535)
def build(source,target,manifest):
 orig=Path(source).read_bytes();assert len(orig)==0x100000 and zlib.crc32(orig)==0xdce29c9d
 b=bytearray(orig+b'\xff'*0x300000);W32(b,0x1a4,0x3fffff);results=[];permit=set(range(0x18e,0x190))|set(range(0x1a4,0x1a8))|set(range(0xfff38,0xfff3c))
 for g,(orientation,fx) in PLAN.items():
  rec=U32(orig,0x509f8+4*g);ot,fr,pc,art=[U32(orig,rec+x) for x in (10,14,18,26)];base=0
  limit,idx=U16(orig,ot+4*orientation),U16(orig,ot+4*orientation+2);assert max(fx)<limit
  # Leave the art pointer in original ROM; only frame and piece records are moved.
  nf=0x300000+g*0x10000;np=nf+0x2000;fl=pc-fr;pl=art-pc;assert fl<0x2000 and pl%6==0
  b[nf:nf+fl]=orig[fr:pc];b[np:np+pl]=orig[pc:art];next_idx=pl//6
  frames={}
  for i in sorted(set(fx)|{sf for extras in fx.values() for sf,sp,x,y in extras}):
   a=fr+4*(idx+base+i);s,n=U16(orig,a),U16(orig,a+2);frames[i]=[orig[pc+6*(s+j):pc+6*(s+j+1)] for j in range(n)]
  edits=[]
  for i,extras in fx.items():
   pieces=list(frames[i]);
   for sf,sp,x,y in extras:
    p=bytearray(frames[sf][sp]);assert len(p)==6;p[4]=y&255;p[5]=x&255;pieces.append(bytes(p))
   assert len(pieces)<=12
   a=nf+4*(idx+base+i);W16(b,a,next_idx);W16(b,a+2,len(pieces));payload=b''.join(pieces);b[np+6*next_idx:np+6*next_idx+len(payload)]=payload;next_idx+=len(pieces)
   edits.append({'absolute_frame':i,'frame_index':idx+base+i,'original_count':len(frames[i]),'new_count':len(pieces)})
  assert np+6*next_idx<nf+0x10000
  for off,p in [(14,nf),(18,np)]:W32(b,rec+off,p);permit.update(range(rec+off,rec+off+4))
  assert U32(b,rec+26)==art
  # Every non-target frame is byte-identical, including all normal gameplay poses.
  allowed={idx+base+i for i in fx}
  for j in range(fl//4):
   if j not in allowed:assert b[nf+4*j:nf+4*j+4]==orig[fr+4*j:fr+4*j+4]
  assert b[np:np+pl]==orig[pc:art]
  results.append({'group':g,'actor_state':17,'base':base,'orientation':orientation,'art_pointer':hex(art),'frames':edits})
 checksum(b);assert all(i in permit for i in range(len(orig)) if orig[i]!=b[i]);Path(target).write_bytes(b)
 report={'source_crc32':f'{zlib.crc32(orig):08X}','target_crc32':f'{zlib.crc32(b):08X}','sha256':hashlib.sha256(b).hexdigest(),'groups':results,'death_state_initializer':'0xC958C absolute frame counters','original_art_banks':'unchanged','status':'corrected candidate; controlled renderer QA required'};Path(manifest).write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2))
if __name__=='__main__':build(*sys.argv[1:4])
