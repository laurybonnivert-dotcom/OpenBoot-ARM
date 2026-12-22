"""Decode the compiled J313 or laboratory tables. This is not a loader."""
import struct,sys,json
from pathlib import Path

def check(ok,what):
    if not ok: raise ValueError(what)

def u(b,i,n=4):
    check(i+n<=len(b),'short field')
    return int.from_bytes(b[i:i+n],'little')

def entries(b,pos):
    while pos<len(b):
        size=u(b,pos+1,1)
        check(size>=2 and pos+size<=len(b),'entry length')
        yield pos,b[pos:pos+size]
        pos+=size

def verify(m,p,t,profile='j313'):
    check(profile in ('j313','t6040-lab'),'profile')
    lab = profile == 't6040-lab'
    n = 12 if lab else 8
    base = 0x5000000000 if lab else 0xf00000000
    spacing = 0x100000000 if lab else 0x10000000
    for b,sig in zip((m,p,t),(b'APIC',b'PPTT',b'GTDT')):
        check(b[:4]==sig and len(b)==u(b,4),'header')
    rows=[row for _,row in entries(m,44)]
    check([(r[0],len(r)) for r in rows]==[(11,80)]*n+[(12,24),(14,16),(15,20)],'GIC structure')
    for i,r in enumerate(rows[:n]):
        check(u(r,4)==u(r,8)==i and u(r,12)&1,'CPU ID')
        affinity = (int(i>=4)<<16) | ((i//4)<<8) | (i%4)
        check(u(r,68,8)==affinity,'MPIDR')
        if lab:
            check(r[76]==int(i>=4) and u(r,20)==0,'efficiency/PMU')
    check(u(rows[n],8,8)==base and rows[n][20]==3,'GICD')
    check(u(rows[n+1],4,8)==base+spacing and u(rows[n+1],12)==n*0x20000,'GICR')
    check(u(rows[n+2],8,8)==base+2*spacing,'ITS')
    nodes=dict(entries(p,36))
    check(len(nodes)==1+n+n//4 and all(len(r)==20 and r[0]==0 for r in nodes.values()),'PPTT structure')
    clusters=[k for k,r in nodes.items() if u(r,8)==36]
    check(len(clusters)==n//4 and u(nodes[36],8)==0,'clusters')
    leaves=[r for r in nodes.values() if u(r,4)&8]
    check(len(leaves)==n,'cores')
    for i,r in enumerate(leaves):
        check(u(r,12)==i and u(r,8)==clusters[i//4],'PPTT parent/UID')
    check((u(t,56),u(t,64))==(17,18),'timer')
    return dict(cpus=n,clusters=n//4,gicr=hex(u(rows[n+1],4,8)),timers=[17,18])

def main(folder,profile):
    names=('madt','pptt','gtdt')
    raw=[(folder/(n+'.raw')).read_bytes() for n in names]
    report=verify(*raw,profile=profile)
    for n,b in zip(names,raw):
        data=bytearray(b)
        data[9]=0
        data[9]=(-sum(data))&255
        (folder/(n+'.aml')).write_bytes(data)
    fv=folder/'lab.fv'
    if fv.exists():
        blob=fv.read_bytes()
        length=u(blob,48,2)
        check(blob[40:44]==b'_FVH' and len(blob)==u(blob,32,8) and 56<=length<=len(blob),'FV header')
        check(sum(v[0] for v in struct.iter_unpack('<H',blob[:length]))%65536==0,'FV checksum')
        for n in names:
            data=(folder/(n+'.aml')).read_bytes()
            check(blob.count(data)==1 and sum(data)%256==0,'FV '+n)
        report['fv_bytes']=len(blob)
    print(json.dumps(report))
if __name__=='__main__': main(Path(sys.argv[1]),sys.argv[2] if len(sys.argv)>2 else 'j313')
