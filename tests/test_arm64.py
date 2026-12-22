"""Run individual AArch64 routines in RAM only. No reset vector or device access."""
import os
import hashlib
import json
from pathlib import Path
import struct
import subprocess as sp
import sys
import tempfile
import unittest

sys.path.insert(0, 'scripts')
from irq_sources import extract

uc = Path('cache/uc-lab').resolve()
if not (uc/'out/libunicorn.2.dylib').is_file():
    sys.exit('Run sh scripts/build-emulator.sh first')
os.environ['LIBUNICORN_PATH'] = str(uc/'out')
sys.path.insert(0, str(uc))
import unicorn as uni
from unicorn import arm64_const as arm

REF = Path(sys.argv.pop(1))/'m1n1_windows/build'
ACPI = Path(sys.argv.pop(1))
LLVM = Path('cache/toolchain/lib/rustlib/aarch64-apple-darwin/bin')
CODE, LAB, DATA, STOP = 0x1000000, 0x2000000, 0x3000000, 0x4000000
INPUT, RESULT = DATA + 0x1000, DATA + 0x2000


def symbols(elf):
    table={}
    for line in sp.check_output([LLVM/'llvm-nm','-S',elf],text=True).splitlines():
        fields=line.split()
        if len(fields)==4:
            address,size,_,name=fields
            table[name]=(int(address,16),int(size,16))
    return table


def checked_file(folder,manifest,name):
    checks={n:h for h,n in (s.split() for s in Path(manifest).read_text().splitlines())}
    blob=(folder/name).read_bytes()
    if hashlib.sha256(blob).hexdigest()!=checks[name]:
        raise ValueError(f'Unrecognised input: {name}')
    return blob


class Arm64(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp=tempfile.TemporaryDirectory(dir='build')
        cls.addClassCleanup(temp.cleanup)
        root=Path(temp.name)
        objects=[]
        helper = extract(root)/'src'
        for source in (Path('port/topology.c'), Path('port/pcie_layout.c'), Path('port/sgi.c'),
                       Path('port/irouter.c'), Path('tests/irq_fixture.c'), helper/'hv_sgi_target.c'):
            obj=root/(source.stem+'.o')
            sp.run(['clang','--target=aarch64-none-elf','-O2','-Wall','-Werror','-mgeneral-regs-only',
                    '-ffreestanding','-Iport','-I',helper,'-DHV_SGI_TARGET_HOST_TEST',
                    '-c',source,'-o',obj],check=True)
            objects.append(obj)
        elf=root/'lab.elf'
        sp.run([LLVM/'rust-lld','-flavor','gnu',f'-Ttext={LAB:#x}','-e','ob_host_cpu',
                '-o',elf,*objects],check=True)
        sp.run([LLVM/'llvm-objcopy','-O','binary',elf,root/'lab.bin'],check=True)
        cls.lab=(root/'lab.bin').read_bytes()
        cls.img=checked_file(REF,'audit/t6040-lab.sha256','m1n1.bin')
        cls.madt=checked_file(ACPI,'audit/t6040-acpi.sha256','madt.aml')
        cls.cpus=json.loads(Path('tests/j614s-cpus.json').read_text())
        cls.syms=symbols(REF/'m1n1-raw.elf')
        # Both independent builds have these offsets, even with different debug paths.
        expected = {
            'smp_get_mpidr': (0x59a4c, 0x24),
            'smp_get_id': (0x59a70, 0x3c),
            'hv_vgic_redist_decode': (0x431f8, 0x40),
            'hv_stage_role_current': (0x63668, 0x8),
            'aic_set_affinity': (0xa480, 0x38),
            'aic': (0xfc000, 8),
            'hv_sgi_ack_and_take_pending': (0x3a278, 0x28),
            'hv_irq_route_from_vintid': (0x2b764, 0x54),
            'hv_irq_route_register': (0x2b898, 0xec),
            'routes': (0x88078, 12),
            'dynamic_route_count': (0x19a0c0, 8),
            'dynamic_routes': (0x19a0c8, 132),
            'spin_table': (0xbaf678, 0x600),
        }
        if any(cls.syms.get(name) != item for name, item in expected.items()):
            raise ValueError('ELF symbols do not match the T6040 lab binary')
        cls.labsyms=symbols(elf)
        cls.ids=[struct.unpack_from('<Q',cls.madt,44+80*i+68)[0] for i in range(12)]

    def setUp(self):
        self.vm=uni.Uc(uni.UC_ARCH_ARM64,uni.UC_MODE_ARM)
        # The pinned armv8.2-a binary uses LSE atomic exchange in SGI handling.
        self.vm.ctl_set_cpu_model(arm.UC_CPU_ARM64_MAX)
        rw=uni.UC_PROT_READ|uni.UC_PROT_WRITE
        rx=uni.UC_PROT_READ|uni.UC_PROT_EXEC
        self.vm.mem_map(DATA,0x10000,rw)
        self.vm.mem_map(LAB,(len(self.lab)+4095)&~4095,rx)
        self.vm.mem_write(LAB,self.lab)
        # Global data referenced by the four IRQ routines. No physical mappings.
        for name, mode in [('aic', uni.UC_PROT_READ), ('routes', uni.UC_PROT_READ),
                           ('dynamic_route_count', rw)]:
            off, length = self.syms[name]
            self.vm.mem_map(CODE + (off & ~4095), 4096, mode)
            if name == 'routes':
                self.vm.mem_write(CODE + off, self.img[off:off+length])
            if name == 'aic':
                self.vm.mem_write(CODE + off, struct.pack('<Q', INPUT))
        # Copy only the selected routines to their relative offsets.
        pages=set()
        self.addr={n:self.labsyms[n][0] for n in
                   ('ob_host_cpu','ob_vcpu','ob_sgi_plan','ob_checked_vcpu','ob_guest_affinity',
                    'ob_pcie_plan_j614s','ob_irouter_plan','ob_queue_sgi','ob_fake_ack')}
        for name in ('smp_get_mpidr','smp_get_id','hv_vgic_redist_decode','hv_stage_role_current',
                     'aic_set_affinity','hv_sgi_ack_and_take_pending','hv_irq_route_from_vintid',
                     'hv_irq_route_register'):
            offset,length=self.syms[name]
            self.assertTrue(0<length<=512 and 0<offset<len(self.img)-length)
            self.addr[name]=CODE+offset
            for page in range(offset&~4095,offset+length,4096):
                if page not in pages:
                    self.vm.mem_map(CODE+page,4096,rx)
                    pages.add(page)
            self.vm.mem_write(CODE+offset,self.img[offset:offset+length])
        # Synthetic spin_table. Supply model affinities only at observed cpu-id slots.
        off,size=self.syms['spin_table']
        self.assertEqual(size,24*64)
        self.vm.mem_map(CODE+(off&~4095),((off%4096+size+4095)//4096)*4096,uni.UC_PROT_READ)
        for row in self.cpus:
            self.vm.mem_write(CODE+off+64*row['cpu_id'],struct.pack('<Q',self.ids[row['logical']]))

    def call(self,name,*args):
        vm=self.vm
        for i in range(8):
            vm.reg_write(arm.UC_ARM64_REG_X0+i,args[i] if i<len(args) else 0)
        vm.reg_write(arm.UC_ARM64_REG_LR,STOP)
        vm.reg_write(arm.UC_ARM64_REG_SP,DATA+0xf000)
        vm.emu_start(self.addr[name],STOP,count=2048)
        self.assertEqual(vm.reg_read(arm.UC_ARM64_REG_PC),STOP)
        return vm.reg_read(arm.UC_ARM64_REG_X0)

    def test_role(self):
        self.assertEqual(self.call('hv_stage_role_current'),0)

    def test_direct_index_mismatch(self):
        direct=[self.call('smp_get_mpidr',i) for i in range(12)]
        self.assertEqual([i for i in range(12) if direct[i]!=self.ids[i]],[8,9,10,11])

    def test_converted(self):
        for i,mpidr in enumerate(self.ids):
            physical=self.call('ob_host_cpu',i)
            self.assertEqual(physical,self.cpus[i]['cpu_id'])
            self.assertEqual(self.call('smp_get_mpidr',physical),mpidr)
            self.assertEqual(self.call('ob_guest_affinity',i,RESULT),0)
            self.assertEqual(struct.unpack('<Q',self.vm.mem_read(RESULT,8))[0],mpidr)
            host = self.call('smp_get_id',mpidr)
            self.assertEqual(self.call('ob_vcpu',host),i)
            observed = self.call('smp_get_mpidr',host)
            self.assertEqual(self.call('ob_checked_vcpu',host,observed,mpidr),i)

    def test_unknown_affinity_is_ambiguous(self):
        # An unknown affinity returns 0 in this fork, which is also a valid host ID.
        unknown=0xabcdef
        host=self.call('smp_get_id',unknown)
        self.assertEqual(host,0)
        self.assertNotEqual(self.call('smp_get_mpidr',host),unknown)

    def test_affinity_guard(self):
        for unknown in (0xabcdef, 1 << 32, 1 << 16, 1 << 8, 99):
            host = self.call('smp_get_id',unknown)
            observed = self.call('smp_get_mpidr',host)
            self.assertEqual(self.call('ob_checked_vcpu',host,observed,unknown) & 0xffffffff,
                             0xffffffff)
        # Non-affinity flags must not affect the lookup. Empty slots are invalid.
        self.assertEqual(self.call('ob_checked_vcpu',0,1 << 31,0),0)
        for hole in (8,9,24):
            self.assertEqual(self.call('ob_checked_vcpu',hole,0,0) & 0xffffffff,0xffffffff)

    def test_redistributors(self):
        base,size=struct.unpack_from('<QI',self.madt,44+80*12+24+4)
        for i in range(12):
            addr=base+i*0x20000+0x10104
            self.assertEqual(self.call('hv_vgic_redist_decode',addr,base,12,RESULT),1)
            self.assertEqual(struct.unpack('<I4xQ',self.vm.mem_read(RESULT,16)),(i,0x10104))
        self.assertEqual(self.call('hv_vgic_redist_decode',base+size,base,12,RESULT),0)

    def sgi(self, value, sender=0, online=0xfff, invalid=False):
        self.vm.mem_write(RESULT, b'\xff' * 12)
        ret = self.call('ob_sgi_plan', value, sender, online, RESULT)
        self.assertEqual(ret & 0xffffffff, 0xffffffff if invalid else 0)
        plan = struct.unpack('<III', self.vm.mem_read(RESULT, 12))
        if invalid:
            self.assertEqual(plan, (0, 0, 0))
        return plan

    def test_sgi_target_lists(self):
        # Construct requests from the MADT and expectations from the CPU fixture.
        for first in (0, 4, 8):
            mpidr = self.ids[first]
            cluster = ((mpidr >> 8) & 255) << 16 | ((mpidr >> 16) & 255) << 32
            for mask in range(1, 16):
                hosts = sum(1 << row['cpu_id'] for row in self.cpus
                            if (mask << first) & (1 << row['logical']))
                for irq in (0, 15):
                    self.assertEqual(self.sgi(cluster | mask | (irq << 24)),
                                     (mask << first, hosts, irq))

    def test_sgi_others(self):
        all_hosts = sum(1 << row['cpu_id'] for row in self.cpus)
        for row in self.cpus:
            host, uid = row['cpu_id'], row['logical']
            self.assertEqual(self.sgi((1 << 40) | (7 << 24), host),
                             (0xfff ^ (1 << uid), all_hosts ^ (1 << host), 7))

    def test_sgi_offline(self):
        online = (1 << 8) | (1 << 11)
        self.assertEqual(self.sgi(1 << 40, 10, online), (1 << 11, 1 << 13, 0))
        self.assertEqual(self.sgi((1 << 32) | (2 << 16) | 15, 13, online),
                         (online, (1 << 10) | (1 << 13), 0))
        self.assertEqual(self.sgi(1 << 40, 0, 1), (0, 0, 0))

    def test_sgi_empty_or_unpopulated_range(self):
        for rs in range(16):
            for mask in ((0, 0xffff) if rs else (0,)):
                request = (rs << 44) | (9 << 24) | mask
                self.assertEqual(self.sgi(request, sender=10), (0, 0, 9))
                self.assertEqual(self.call('ob_queue_sgi', INPUT, request, 10, 0xfff), 0)
                self.assertEqual(bytes(self.vm.mem_read(INPUT, 16*4)), bytes(16*4))

    def test_sgi_invalid(self):
        for sender in (8, 9, 14, 32):
            self.sgi(1 << 40, sender, invalid=True)
        for online in (0, 0xffe, 0x1fff):
            self.sgi(1, online=online, invalid=True)
        for request in (1 << 15, (1 << 48) | 1, (4 << 16) | 1, (2 << 32) | 1):
            self.assertEqual(self.sgi(request), (0, 0, 0))

    def route(self, value, offset=0x6100, width=8, online=0xfff, status=0):
        self.vm.mem_write(RESULT, b'\xff' * 12)
        ret = self.call('ob_irouter_plan', offset, width, value, online, RESULT)
        self.assertEqual(ret, status)
        target = struct.unpack('<III', self.vm.mem_read(RESULT, 12))
        if status:
            self.assertEqual(target, (0, 0, 0))
        return target

    def test_spi_affinities(self):
        for uid, mpidr in enumerate(self.ids):
            for irq in (32, 857, 1019):
                self.assertEqual(self.route(mpidr, offset=0x6000 + 8 * irq),
                                 (irq, uid, self.cpus[uid]['cpu_id']))
            self.route(mpidr, online=0xfff ^ (1 << uid), status=4)

    def test_spi_invalid(self):
        for offset in (0x60f8, 0x6101, 0x6104, 0x7fe0, 0x100006100):
            self.route(0, offset=offset, status=1)
        for width in (0, 1, 2, 4, 16):
            self.route(0, width=width, status=1)
        self.route(0, online=0x1000, status=1)
        for flag in (1 << 31, 1 << 24, 1 << 40):
            self.route(flag, status=2)
        for unknown in (0xabcdef, 1 << 32, 4, 0x10204):
            self.route(unknown, status=3)

    def test_spi_registration(self):
        # The static 857 route belongs to J313 only. Use a fictitious dynamic pair.
        self.assertEqual(self.call('hv_irq_route_from_vintid', 857),
                         CODE + self.syms['routes'][0])
        self.assertEqual(self.call('hv_irq_route_from_vintid', 89), 0)
        self.assertEqual(self.call('hv_irq_route_register', 601, 89, 1), 1)
        irq, uid, host = self.route(self.ids[11], offset=0x6000 + 8 * 89)
        route = self.call('hv_irq_route_from_vintid', irq)
        self.assertEqual(struct.unpack('<IIB', self.vm.mem_read(route, 9)), (601, 89, 1))
        self.assertEqual((uid, host), (11, 13))
        for hw, guest in ((601, 90), (602, 89), (602, 64), (857, 90), (31, 90)):
            self.assertEqual(self.call('hv_irq_route_register', hw, guest, 1), 0)

    def test_aic_affinity_write(self):
        # Synthetic AIC base is inside the emulator data segment.
        base = DATA + 0x4000
        writes = []
        self.vm.hook_add(uni.UC_HOOK_MEM_WRITE,
                         lambda vm, kind, addr, size, value, ctx: writes.append((addr, size, value)),
                         begin=base, end=DATA + 0xefff)
        for version in (3, 2, 1):
            self.vm.mem_write(INPUT, struct.pack('<QI', base, version))
            self.call('aic_set_affinity', 601, 13)
            expected = [(base + 0x3000 + 4 * 601, 4, 1 << 13)] if version == 1 else []
            self.assertEqual(writes, expected)

    def drain(self, host, inject=0):
        slot = INPUT + 4 * host
        self.vm.mem_write(RESULT, struct.pack('<QII', slot, inject, 0))
        value = self.call('hv_sgi_ack_and_take_pending', slot, self.addr['ob_fake_ack'], RESULT)
        self.assertEqual(self.vm.mem_read(RESULT + 12, 4), struct.pack('<I', 1))
        self.assertEqual(self.vm.mem_read(slot, 4), bytes(4))
        return value

    def test_sgi_coalescing(self):
        for irq in (1, 1, 15):
            value = (1 << 32) | (2 << 16) | (irq << 24) | 9
            self.assertEqual(self.call('ob_queue_sgi', INPUT, value, 0, 0xfff), 0)
        for host in range(24):
            self.assertEqual(self.drain(host), 0x8002 if host in (10, 13) else 0)
        self.assertEqual(self.drain(10), 0)

    def test_sgi_ack_order(self):
        self.assertEqual(self.call('ob_queue_sgi', INPUT, 1 << 40, 10, 0xfff), 0)
        self.assertEqual(self.drain(10), 0)
        # Another SGI arrives during the callback, before the atomic exchange.
        self.assertEqual(self.drain(13, inject=1 << 5), 0x21)
        self.assertEqual(self.drain(13), 0)
        self.assertEqual(self.call('ob_queue_sgi', INPUT, 1 << 40, 10, 0xfff), 0)
        self.assertEqual(self.drain(13), 1)

    def test_pcie(self):
        p=json.loads(Path('tests/j614s-apcie0.json').read_text())
        self.vm.mem_write(INPUT,p['name'].encode()+b'\0')
        self.vm.mem_write(INPUT+32,p['compatible'].encode()+b'\0')
        self.vm.mem_write(INPUT+64,struct.pack('<35Q',*p['sizes']))
        for i in range(4):
            ret=self.call('ob_pcie_plan_j614s',INPUT,INPUT+32,p['ports'],INPUT+64,35,
                          sum(1<<n for n in p['bridges']),i,RESULT)
            if i>=2:
                self.assertEqual(ret & 0xffffffff,0xffffffff)
            else:
                self.assertEqual(ret,0)
                self.assertEqual(struct.unpack('<8I',self.vm.mem_read(RESULT,32)),
                                 (2,16384,32768,16,7+7*i,8+7*i,9+7*i,11+7*i))

if __name__=='__main__': unittest.main()
