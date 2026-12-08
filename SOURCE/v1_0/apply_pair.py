#!/usr/bin/env python3
"""Apply BOTH XMLF and XMLH core-gore v1.0 BPS patches offline.
Usage: python TOOLS/apply_pair.py ORIGINAL_FOOTBALL ORIGINAL_HOCKEY OUTPUT_DIRECTORY
Never overwrites input or existing output; does not download or distribute ROMs.
"""
import sys,zlib
from pathlib import Path
from apply_bps import apply

def main():
 if len(sys.argv)!=4:
  raise SystemExit(__doc__)
 f,h,out=map(Path,sys.argv[1:]);out=out.resolve();out.mkdir(parents=True,exist_ok=True)
 base=Path(__file__).resolve().parent.parent/'PATCHES'
 games=[('Football',f,'XMLF_v1.0_NativeDeathDebris.bps',0xDCE29C9D,0xAAB8EF13,'Mutant_League_Football_XMLF_v1.0.md'),
        ('Hockey',h,'XMLH_v1.0_SpeciesDeathEffects.bps',0x3529180F,0x89535EE9,'Mutant_League_Hockey_XMLH_v1.0.md')]
 for name,src,patch,fromcrc,tocrc,filename in games:
  data=src.read_bytes();actual=zlib.crc32(data)
  if actual!=fromcrc:raise ValueError(f'{name} source CRC32 {actual:08X} not expected {fromcrc:08X}; no output created')
  dest=out/filename
  if dest.exists():raise FileExistsError(f'Will not overwrite existing output: {dest}')
  if src.resolve()==dest.resolve():raise ValueError('Refusing to overwrite clean ROM')
  target=apply(data,(base/patch).read_bytes())
  assert zlib.crc32(target)==tocrc
  dest.write_bytes(target)
  print(f'{name}: {len(target):,} bytes, CRC32 {tocrc:08X} -> {dest}')
if __name__=='__main__':main()
