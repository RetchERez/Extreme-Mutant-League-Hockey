#!/usr/bin/env python3
"""Check that the 30 modified Football death frames are indexed from
its actual state-17 initializer at ROM 0xC958C; not a natural-kill test."""
from pathlib import Path
import sys,json,zlib,struct
sys.path.insert(0,str(Path(__file__).resolve().parent))
from build_xmlf_v093 import PLAN
b=Path(sys.argv[1]).read_bytes(); assert len(b)==0x100000 and zlib.crc32(b)==0xDCE29C9D
# Byte tables C9574..C957B: start frames for orientation byte 0-7;
# C957C..C9583: frame endings; C9584..C958B: palette/animation selectors.
starts=list(b[0xc9574:0xc957c]);ends=list(b[0xc957c:0xc9584]);variants=list(b[0xc9584:0xc958c]);
assert starts==[48,80,37,37,40,40,32,32]
assert ends==[79,110,56,56,62,62,44,44]
assert variants==[1,1,3,3,2,2,2,2]
# MOVE.B #$11,(A2) (state 17) must be present at C95D4 and C95CE route.
assert b[0xc95d4:0xc95d8]==bytes.fromhex('14bc0011'),b[0xc95d4:0xc95d8].hex()
rows=[]
for g,(orientation,fx) in PLAN.items():
 routes=[]
 for o in [2*g,2*g+1]:
  s,e=starts[o],ends[o]
  # Only the first 12 frame steps of each death are modified.
  affected=sorted(f for f in fx if s<=f<=e)
  if affected:
   assert all(0<=f-s<=11 for f in affected)
   routes.append({'orientation':o,'base_frame':s,'end_frame':e,'modified_frames':affected})
 assert set().union(*(set(x['modified_frames']) for x in routes))==set(fx),(g,routes,fx)
 rows.append({'group':g,'routes':routes,'modified_frame_count':len(fx)})
report={'status':'PASS','actor_state':17,'death_initializer':'0xC958C',
  'state17_setter':'0xC95D4','frame_start_table':'0xC9574',
  'death_start_frames':starts,'death_end_frames':ends,'original_variant_ids':variants,
  'groups':rows,'total_modified_frames':sum(x['modified_frame_count'] for x in rows),
  'note':'Verifies native death-state routing tables. Does not show an unmodified collision naturally causing death.'}
Path(sys.argv[2]).write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
