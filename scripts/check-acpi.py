"""Decode the compiled J313 tables. This is not a loader."""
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

def verify(m,p,t):
    for b,sig in zip((m,p,t),(b'APIC',b'PPTT',b'GTDT')):
        check(b[:4]==sig and len(b)==u(b,4),'header')
    rows=[row for _,row in entries(m,44)]
    check([(r[0],len(r)) for r in rows]==[(11,80)]*8+[(12,24),(14,16),(15,20)],'GIC structure')
    for i,r in enumerate(rows[:8]):
        check(u(r,4)==u(r,8)==i and u(r,12)&1,'CPU ID')
        check(u(r,68,8)==(i%4 + (i//4)*0x10100),'MPIDR')
    check(u(rows[8],8,8)==0xf00000000 and rows[8][20]==3,'GICD')
    check(u(rows[9],4,8)==0xf10000000 and u(rows[9],12)==0x100000,'GICR')
    check(u(rows[10],8,8)==0xf20000000,'ITS')
    nodes=dict(entries(p,36))
    check(len(nodes)==11 and all(len(r)==20 and r[0]==0 for r in nodes.values()),'PPTT structure')
    clusters=[k for k,r in nodes.items() if u(r,8)==36]
    check(len(clusters)==2 and u(nodes[36],8)==0,'clusters')
    leaves=[r for r in nodes.values() if u(r,4)&8]
    check(len(leaves)==8,'cores')
    for i,r in enumerate(leaves):
        check(u(r,12)==i and u(r,8)==clusters[i//4],'PPTT parent/UID')
    check((u(t,56),u(t,64))==(17,18),'timer')
    return dict(cpus=8,clusters=2,gicr=hex(u(rows[9],4,8)),timers=[17,18])

def main(folder):
    names=('madt','pptt','gtdt')
    raw=[(folder/(n+'.raw')).read_bytes() for n in names]
    report=verify(*raw)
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
if __name__=='__main__': main(Path(sys.argv[1]))
