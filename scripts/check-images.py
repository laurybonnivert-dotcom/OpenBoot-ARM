"""Inspect lab outputs without running ARM code."""
from pathlib import Path
import subprocess,sys,re
j,lab=map(Path,sys.argv[1:])
def require(value,msg):
    if not value:
        raise SystemExit(msg)
dump='cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin/llvm-objdump'
for role,op in [('stage0','52800020'),('stage1','52800040'),('assisted','2a1f03e0')]:
    src=Path((j/(role+'.log')).read_text().splitlines()[0])/'m1n1_windows/build'
    asm=subprocess.check_output([dump,'-d',src/'hv_stage_role.o'],text=True)
    require(re.search(r'<hv_stage_role_current>:\s+0:\s+'+op,asm),role)
    origin,copy=('m1n1.macho','m1n1.macho') if role=='assisted' else ('m1n1.bin','m1n1-'+role+'.bin')
    data=(j/copy).read_bytes()
    require(data==(src/origin).read_bytes() and b'Brava Chop' not in data,copy)
    print(role,'OK')
src=lab/'m1n1_windows'
for soc,addr in [('T6040','0x429200000'),('T8103','0x235200000')]:
    code=f'''#include "src/soc.h"
#include "src/midr.h"
_Static_assert(EARLY_UART_BASE=={addr},"UART");
_Static_assert(MIDR_PART_T6040_BRAVA_CHOP_ECORE==0x54,"E");
_Static_assert(MIDR_PART_T6040_BRAVA_CHOP_PCORE==0x55,"P");
'''
    subprocess.run(['clang','-target','aarch64-none-elf','-DTARGET='+soc,'-fsyntax-only','-x','c','-'],cwd=src,input=code,text=True,check=True)
data=(src/'build/m1n1.bin').read_bytes()
for token in [b'openboot-t6040-lab',b'M4 Pro Brava Chop (E core)',b'M4 Pro Brava Chop (P core)']:
    require(token in data,str(token))
print('T6040 + T8103 OK')
