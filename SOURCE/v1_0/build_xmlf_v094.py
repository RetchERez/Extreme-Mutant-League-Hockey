#!/usr/bin/env python3
"""v0.94 native sprite-debris refinement for Mutant League Football.

Extends ONLY absolute state-17 death frames, using exact same-bank original
sprite art. This is visually species-neutral: it never introduces new
blood, eyes, or colors into an unidentified graphics group.

Four groups remain hooked from v0.93; group 1 already has 9-12 sprite pieces
so it is not expanded further to avoid adding extra scanline pressure.
The cleaner user-owned 1MiB ROM (CRC32 DCE29C9D) is required as input.
"""
import sys,json
from pathlib import Path
import build_xmlf_v093 as base

# Additional original fragments: (source absolute frame, sprite index, x, y).
# The positions extend the original debris outward over successive frames,
# avoiding odd-looking snaps and keeping pieces close enough to the explosion.
EXTRA={
 0:{
 51:[(51,4,23,-42),(51,5,-28,-45)],
 52:[(51,5,32,-32),(51,6,-26,-24)],
 53:[(51,6,41,-31),(51,7,-40,-16)],
 54:[(54,3,31,-29),(51,5,-45,-5)],
 83:[(83,3,-31,-48),(83,4,38,-36)],
 84:[(83,4,-37,-42),(83,5,38,-44)],
 85:[(83,4,45,-31),(83,5,-49,-22)],
 86:[(83,3,-47,-11),(83,2,51,-18)]},
 2:{
 43:[(43,2,28,-51),(43,1,-25,-63)],
 44:[(44,1,-31,-61),(44,2,33,-37)],
 45:[(43,1,-35,-64),(43,2,43,-29)],
 46:[(43,1,-43,-57),(43,2,49,-24)],
 47:[(46,1,-52,-35),(45,2,55,-16)],
 48:[(46,2,-57,-14),(46,3,63,-8)],
 49:[(46,3,-60,-8),(46,1,62,-6)]},
 3:{
 33:[(33,0,-27,-34),(33,1,24,-26)],
 34:[(33,0,-34,-41),(33,1,36,-24)],
 35:[(33,0,-38,-35),(33,1,37,-24)],
 36:[(33,0,-43,-27),(33,1,44,-22)],
 37:[(33,0,-48,-20),(33,1,50,-17)],
 38:[(33,0,-52,-13),(33,1,54,-11)],
 39:[(33,0,-57,-8),(33,1,59,-5)]}}

def build(source,out,manifest):
 for group,fx in EXTRA.items():
  assert set(fx)==set(base.PLAN[group][1]),f'group {group} would change non-death frames'
  for frame,pieces in fx.items():
   assert len(pieces)==2
   base.PLAN[group][1][frame].extend(pieces)
 base.build(source,out,manifest)
 data=json.loads(Path(manifest).read_text())
 data['version']='v0.94'
 data['source']='clean Football ROM only'
 data['changes_since_v093']='+2 stock-derived sprite fragments in each already-patched death frame for graphics groups 0, 2, and 3. Group 1 unchanged.'
 data['art_style']='original sprite tile data and original palettes only'
 data['limits']='Up to 12 pieces in a death frame; original sports game code and hazards unaffected; simultaneous deaths not stress-tested'
 Path(manifest).write_text(json.dumps(data,indent=2)+'\n')

if __name__=='__main__':
 assert len(sys.argv)==4
 build(*sys.argv[1:])
