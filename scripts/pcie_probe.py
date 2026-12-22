"""Read selected IODeviceTree properties. Keep sizes only, never MMIO addresses."""
import json
import re
import struct
from probe import label, number, read


def parse(data):
    raw = re.search(r'"reg" = <([0-9a-fA-F]+)>',data)
    if not raw:
        raise ValueError('reg absent')
    blocks = bytes.fromhex(raw[1])
    if not blocks or len(blocks)%16:
        raise ValueError('reg incomplet')
    return dict(name=label(data,'name'),compatible=label(data,'compatible'),
                ports=number(data,'#ports'),
                sizes=[length for _,length in struct.iter_unpack('<QQ',blocks)])


if __name__ == '__main__':
    data=read('-p','IODeviceTree','-r','-n','apcie0','-d','1')
    report=parse(data)
    children=read('-p','IODeviceTree','-r','-n','apcie0','-d','2')
    report['bridges']=sorted({int(n) for n in re.findall(r'\bpci-bridge(\d+)@',children)})
    print(json.dumps(report,indent=2))
