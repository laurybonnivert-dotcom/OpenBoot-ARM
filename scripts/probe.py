import json, re, subprocess

def read(*args):
    return subprocess.check_output(['ioreg',*args],text=True)

def node(name):
    return read('-p','IODeviceTree','-r','-n',name,'-d','1')

def number(data,key):
    raw = re.search('"'+key+'" = <([a-fA-F0-9]+)>',data)[1]
    return int.from_bytes(bytes.fromhex(raw),'little')

def label(data,key):
    return re.search('"'+key+'" = <"([^"]+)"',data)[1]

def probe():
    chosen, product, cpus, io = map(node,['chosen','product','cpus','arm-io'])
    root = read('-rd1','-c','IOPlatformExpertDevice')
    tree = read('-p','IODeviceTree','-n','cpus','-r')
    return dict(model=label(root,'model'),board=label(root,'compatible'),
                soc=label(product,'product-soc-name'),io=label(io,'compatible'),
                chip=hex(number(chosen,'chip-id')),board_id=number(chosen,'board-id'),
                ram=number(chosen,'dram-size'),p=number(cpus,'p-core-count'),
                e=number(cpus,'e-core-count'),clusters=number(cpus,'cpu-cluster-count'),
                units=re.findall(r'cpu[0-9]+@([0-9a-f]+)\s',tree))
if __name__ == '__main__':
    print(json.dumps(probe(),indent=2))
