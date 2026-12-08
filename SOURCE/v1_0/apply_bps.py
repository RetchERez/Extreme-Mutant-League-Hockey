#!/usr/bin/env python3
"""Offline BPS patch applier with built-in CRC checks. Standard library only.
Use: python apply_bps.py original_game.md patch.bps output_game.md
The patch file alone contains no original ROM image.
"""
import sys,struct,zlib
from pathlib import Path

def vli(b,i):
 v=0;shift=1
 while True:
  if i>=len(b): raise ValueError('Truncated BPS VLI')
  n=b[i];i+=1
  v+=(n&0x7f)*shift
  if n&0x80:return v,i
  shift<<=7;v+=shift

def signed(n):return -(n//2) if n&1 else n//2

def apply(src,patch):
 if not patch.startswith(b'BPS1'): raise ValueError('Not BPS')
 if len(patch)<16:raise ValueError('Too short')
 want_src,want_out,crc_patch=struct.unpack_from('<III',patch,len(patch)-12)
 if zlib.crc32(patch[:-4])!=crc_patch:raise ValueError('Patch checksum mismatch')
 if zlib.crc32(src)!=want_src:raise ValueError('Wrong source ROM CRC32')
 pos=4
 srcsize,pos=vli(patch,pos);outsize,pos=vli(patch,pos);metasize,pos=vli(patch,pos)
 pos+=metasize
 if srcsize!=len(src):raise ValueError('Wrong source ROM size')
 out=bytearray();source_rel=0;target_rel=0
 while len(out)<outsize:
  action,pos=vli(patch,pos);typ=action&3;count=(action>>2)+1
  if len(out)+count>outsize:raise ValueError('Patch output would overflow')
  if typ==0:
   out.extend(src[len(out):len(out)+count])
  elif typ==1:
   if pos+count>len(patch)-12:raise ValueError('Truncated literals')
   out.extend(patch[pos:pos+count]);pos+=count
  elif typ==2:
   offset,pos=vli(patch,pos);source_rel+=signed(offset)
   if not 0<=source_rel<=len(src)-count:raise ValueError('Bad source copy')
   out.extend(src[source_rel:source_rel+count]);source_rel+=count
  else:
   offset,pos=vli(patch,pos);target_rel+=signed(offset)
   if not 0<=target_rel<len(out):raise ValueError('Bad target copy')
   for _ in range(count):
    if target_rel>=len(out):raise ValueError('Target copy out of bounds')
    out.append(out[target_rel]);target_rel+=1
 if pos!=len(patch)-12:raise ValueError('Unexpected trailing data')
 if zlib.crc32(out)!=want_out:raise ValueError('Target checksum mismatch')
 return bytes(out)

if __name__=='__main__':
 if len(sys.argv)!=4:
  print(__doc__);sys.exit(2)
 source,delta,dest=map(Path,sys.argv[1:]);out=apply(source.read_bytes(),delta.read_bytes())
 if dest.resolve()==source.resolve():raise ValueError('Refusing to overwrite original')
 dest.write_bytes(out)
 print('BPS OK',dest,'size',len(out),'CRC32',f'{zlib.crc32(out):08X}')
