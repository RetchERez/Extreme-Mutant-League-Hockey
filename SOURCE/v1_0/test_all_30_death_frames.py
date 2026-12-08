#!/usr/bin/env python3
"""QA-only state injection using original death initializer fields from C958C/C961A."""
import os,sys,pexpect,json
from build_xmlf_v093 import PLAN
from pathlib import Path
from PIL import ImageGrab
exe='/mnt/data/XMLF_XMLH_Runtime_Test_2026-11-23/blastem64-1.0.0/blastem';rom=sys.argv[1];out=Path(sys.argv[2]);out.mkdir(parents=True,exist_ok=True);display=os.environ.get('QA_DISPLAY',':103')
p=pexpect.spawn(exe,['-d','-r','U','-m','gen',rom,'640','480'],cwd=os.path.dirname(exe),env={**os.environ,'DISPLAY':display,'SDL_AUDIODRIVER':'dummy','SDL_VIDEODRIVER':'x11','LIBGL_ALWAYS_SOFTWARE':'1'},encoding='utf8',timeout=90)
def cmd(s):p.sendline(s);p.expect_exact('> ',timeout=90);return p.before
def val(s):return int(cmd('print/x '+s).strip().splitlines()[-1].split(':')[-1],16)
def shot(n):ImageGrab.grab(xdisplay=display).crop((192,144,832,624)).convert('RGB').save(out/(n+'.png'))
try:
 p.expect_exact('> ',timeout=20);cmd('frames 150')
 for j in range(12):
  for s in ['binddown "gamepads.1.start"','frames 3','bindup "gamepads.1.start"','frames 3','frames 90']:cmd(s)
 shot('before');cmd('breakpoint 0xCA526');cmd('frames 4')
 for attempt in range(40):
  if val('[a2+55].b')==1 and 185<=val('d5')<=385 and 180<=val('d6')<=300:break
  cmd('continue')
 else:raise RuntimeError('no target')
 actor=val('a2');print('actor',hex(actor),flush=True)
 for off,v in [(0,17),(28,41),(35,56),(29,2),(1,3),(65,3),(34,0)]:cmd(f'set [a2+{off}].b {v}')
 cmd('delete 0');results=[]
 import re
 def bp(addr):return int(re.search(r'Breakpoint (\d+)',cmd('breakpoint '+hex(addr))).group(1))
 for g,ori,frame in [(g,o,fr) for g,(o,fs) in PLAN.items() for fr in sorted(fs)]:
  bid=bp(0xCA3D4);cmd('continue')
  for i in range(60):
   if val('a2')==actor:break
   cmd('continue')
  else:raise RuntimeError('no state17 draw')
  for off,v in [(55,g),(1,ori),(28,frame)]:cmd(f'set [a2+{off}].b {v}')
  cmd('set d5 280');cmd('set d6 250');cmd('delete '+str(bid));bid=bp(0xC70B8);cmd('continue')
  args={k:val(k) for k in ['[a7].l','[a7+4].w','[a7+6].w','[a7+8].w','[a7+10].w','[a7+12].w','[a7+14].w']};assert args['[a7+14].w']==g and args['[a7+12].w']==frame
  cmd('delete '+str(bid));bid=bp(0xDA9F0);cmd('continue');assert val('pc')==0xDA9F0
  a={k:val(k) for k in ['[a7].l','[a7+8].w','[a7+10].l','[a7+14].l']};before=val('[0xffe67c].b');ret=a['[a7].l'];cmd('delete '+str(bid));bid=bp(ret);cmd('continue');assert val('pc')==ret
  after=val('[0xffe67c].b');entries=[]
  for i in range(before,after):
   addr=0xffe3e4+8*i;entries.append([hex(val(f'[0x{addr:x}].l')),hex(val(f'[0x{addr+4:x}].l'))])
  row={'group':g,'frame':frame,'state17_args':args,'draw_args':a,'before':before,'after':after,'entries':entries};results.append(row);print("frame",g,frame,"pieces",a["[a7+8].w"],"buffer",before,after,flush=True)
  cmd('delete '+str(bid))
  for off,v in [(55,1),(1,3),(28,41),(29,2),(35,56)]:cmd(f'set [0x{(actor+off)&0xffffff:x}].b {v}')
 (out/'all_30_death_frames.json').write_text(json.dumps(results,indent=2));print('PASS ALL',len(results),flush=True)
except Exception as e:print('ERROR',repr(e),flush=True)
finally:
 try:p.sendline('quit');p.expect(pexpect.EOF,timeout=3)
 except Exception:p.terminate(force=True)
