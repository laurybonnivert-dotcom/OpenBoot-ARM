"""Static checks only. The physical host and the guest have distinct topologies."""
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUPER = 'c507c8d00f6617a47814d6ce76a798342e3279f7'

def show(repo, ref):
    return subprocess.check_output(['git','-C',str(ROOT/'upstream'/repo),'show',ref],text=True)

def read():
    guest = json.loads(show('windows-on-m1',SUPER+':config/j313-guest-layout.json'))
    mu = 'paulsmir/apple_silicon_platforms_mu'
    family = '4ffc47444fce1f6bdc31f5082278b5d023a537ef:Silicon/Apple/T810XFamilyPkg/'
    dsc = show(mu,family+'T810XFamilyPkg.dsc.inc')
    madt = show(mu,family+'AcpiTables/MADT_Static.aslc')
    vgic = show('paulsmir/m1n1_windows','57541fa9930776f68beefdf5470b7ac2a25faf73:src/hv_vgic.c')
    return guest,dsc,madt,vgic

def check(guest,dsc,madt,vgic):
    def require(ok,message):
        if not ok:
            raise ValueError(message)
    def value(pattern,src):
        matches = re.findall(pattern,src)
        require(len(set(matches))==1,pattern)
        return int(matches[0],0)
    n = guest['cpu_count']
    rows = re.findall(r'^\s*(\d+),\s*(\d+),\s*GET_MPIDR\(([^)]+)\)',madt,re.M)
    require(n==8 and n==value(r'\.PcdCoreCount\|(\d+)',dsc)==len(rows),'CPU count')
    ids = [tuple(int(v) for v in group.split(',')) for _,_,group in rows]
    require(len(set(ids))==n and all(len(v)==4 for v in ids),'MPIDR')
    require(len(set(x[:-1] for x in ids))==value(r'\.PcdClusterCount\|(\d+)',dsc),'clusters')
    require(all(int(a)==int(b)==i for i,(a,b,_) in enumerate(rows)),'GICC UID')
    base = value(r'\.PcdGicRedistributorsBase\|(0x\w+)',dsc)
    require(base==value(r'#define REDIST_BASE_36_BIT\s+(0x\w+)',vgic),'GICR base')
    size = n*value(r'(0x\w+)\s*\*\s*FixedPcdGet32\(PcdCoreCount\)',madt)
    require(size==0x100000,'GICR length')
    num=lambda k:int(guest[k],0)
    areas=[]
    for key,sz in [('firmware','max_size'),('adt','max_size'),('boot_args','size'),('ramdisk','max_size'),('low_mem','size'),('virtual_fb',None)]:
        start=num(key+('_pa' if key=='low_mem' else '_base'))
        length=num(key+'_'+sz) if sz else guest['virtual_fb_stride']*guest['virtual_fb_height']
        require(length>0 and start%16384==0 and num('phys_base')<=start<start+length<=num('ram_end'),key)
        areas.append((start,start+length,key))
    areas.sort()
    for a,b in zip(areas,areas[1:]):
        require(a[1]<=b[0],f'overlap {a[2]} {b[2]}')
    require(guest['virtual_fb_stride']>=4*guest['virtual_fb_width'],'stride')
    return dict(vcpus=n,gicr=hex(base),gicr_bytes=size,regions=len(areas))

if __name__=='__main__':
    print(json.dumps(check(*read())))
