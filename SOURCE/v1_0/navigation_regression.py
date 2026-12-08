import os,sys,pexpect
from pathlib import Path
from PIL import ImageGrab
exe=os.environ.get('BLASTEM_PATH','/mnt/data/XMLF_XMLH_Runtime_Test_2026-11-23/blastem64-1.0.0/blastem')
rom=sys.argv[1];dst=Path(sys.argv[2]);dst.mkdir(parents=True,exist_ok=True)
p=pexpect.spawn(exe,['-d','-r','U','-m','gen',rom,'640','480'],cwd=os.path.dirname(exe),env={**os.environ,'SDL_AUDIODRIVER':'dummy','DISPLAY':os.environ.get('QA_DISPLAY',':104'),'SDL_VIDEODRIVER':'x11','LIBGL_ALWAYS_SOFTWARE':'1'},encoding='utf-8',timeout=60)
def cmd(s):p.sendline(s);p.expect_exact('> ',timeout=75);return p.before
try:
 p.expect_exact('> ',timeout=12)
 cmd('frames 150')
 for j in range(12):
  cmd('binddown "gamepads.1.start"');cmd('frames 3');cmd('bindup "gamepads.1.start"');cmd('frames 3');cmd('frames 90')
  s=cmd('print/x pc').strip().replace('\r',' ');v=cmd('vdpsprites');img=ImageGrab.grab(xdisplay=os.environ.get('QA_DISPLAY',':104')).crop((192,144,832,624));img.save(dst/f'{j:02d}.png')
  print(j,s,'sprite count:',v.count('Sprite '),flush=True)
finally:
 try:p.sendline('quit');p.expect(pexpect.EOF,timeout=3)
 except Exception:p.terminate(force=True)
