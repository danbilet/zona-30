import asyncio
import os
import pathlib
import sys
import tempfile
import unittest

root = pathlib.Path(__file__).absolute().parents[1]
sys.path.insert(0,str(root / 'board'))
sys.path.insert(0,str(root / 'work/vendor'))
os.environ['MSGPACK_PUREPYTHON'] = '1'
import receiver as rx
from meter import Meter, Observations, matches
from dbus_next import Variant

BEACON = b'\x02\x15' + bytes(range(16)) + bytes.fromhex('001e001ac5')
def properties(rssi=None, payload=None):
    p = {}
    if rssi is not None:
        p['RSSI'] = Variant('n',rssi)
    if payload is not None:
        p['ManufacturerData'] = Variant('a{qv}',{76:Variant('ay',payload)})
    return p

class Cases(unittest.TestCase):
    def test_packets(self):
        self.assertTrue(matches(BEACON))
        for i in [0,1,18,19,20,21]:
            b=bytearray(BEACON); b[i]^=1
            self.assertFalse(matches(b))
        for end in range(len(BEACON)): self.assertFalse(matches(BEACON[:end]))
        self.assertTrue(matches(BEACON[:2]+b'0'*16+BEACON[18:]))
    def test_range(self):
        result=[]
        for i in range(-126,0):
            meter=Meter()
            meter.add(i,1)
            result.append(meter.level(1))
        self.assertEqual(result,sorted(result))
        self.assertEqual(set(result),set(range(1,14)))
    def test_lost(self):
        m=Meter()
        for bad in (127,1,-127,0): m.add(bad,0)
        self.assertEqual(m.count,0)
        m.add(-34,1)
        self.assertEqual(m.level(4.99),13)
        self.assertEqual(m.level(5),0)
        m.add(-105,10)
        self.assertEqual(m.level(10),1)
    def test_spike(self):
        m=Meter()
        for t in range(10): m.add(-80,t/5)
        v=m.level(2)
        m.add(-20,2)
        self.assertEqual(m.level(2),v)
        for t in range(11,31): m.add(-33,t/5)
        self.assertEqual(m.level(6),13)
    def test_cache_and_rssi_cannot_resurrect(self):
        o=Observations()
        o.update('d',properties(-46, BEACON),0,initial=True)
        o.update('d',properties(-50),2)
        self.assertEqual(o.meter.level(3),0)
        o.update('d',properties(-46, BEACON),4)
        self.assertGreater(o.meter.level(4),0)
        o.update('d',properties(-44),12)
        self.assertEqual(o.meter.level(12),0)
        self.assertEqual(o.meter.count,1)
        o.update('d',properties(-45,BEACON),14)
        o.update('d',properties(-44,b'foreign'),14.1)
        o.update('d',properties(-42),14.2)
        self.assertEqual(o.meter.count,2)
        o.update('d',properties(-90,BEACON),16)
        o.remove('d')
        o.update('d',properties(-44),16.4)
        self.assertEqual(o.meter.count,3)
        self.assertEqual(o.meter.level(23),0)
    def test_delayed_identical_advertisements_and_loss(self):
        o=Observations()
        o.update('d',properties(-72,BEACON),0)
        for t in (5,10,15):
            self.assertGreater(o.meter.level(t-.1),0)
            o.update('d',properties(payload=BEACON),t)
        self.assertEqual(o.meter.count,4)
        self.assertGreater(o.meter.level(21.9),0)
        self.assertEqual(o.meter.level(22),0)
        # Reacquire from two live split updates, never a stale sample.
        o.update('d',properties(payload=BEACON),23)
        self.assertEqual(o.meter.level(23),0)
        o.update('d',properties(-32),23.1)
        self.assertEqual(o.meter.level(23.1),13)
    def test_split(self):
        o=Observations()
        o.update('d',properties(-90),1)
        o.update('other',properties(-33),1.1)
        o.update('d',properties(payload=BEACON),1.2)
        self.assertEqual(o.meter.level(1.3),1)
        o.update('d',{},2,invalid=['ManufacturerData'])
        o.update('d',properties(-25),2.1)
        self.assertEqual(o.meter.level(8.5),0)
    def test_uuid_only_never_matches(self):
        o=Observations()
        for i in range(10):
            o.update('x',properties(-34,BEACON[:19]+bytes([31])+BEACON[20:]),i)
        self.assertEqual(o.meter.count,0)
    def test_bad_rssi(self):
        o=Observations()
        for i in (0,-127,127):
            o.update('d',properties(i,BEACON),1)
        self.assertEqual(o.meter.count,0)

class RPC(unittest.IsolatedAsyncioTestCase):
    async def test_real_socket(self):
        with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
            sock = str(pathlib.Path(tmp)/'router')
            async def mock(reader,writer):
                unpack = rx.msgpack.Unpacker(raw=False)
                while block:= await reader.read(1024):
                    unpack.feed(block)
                    for tag,seq,name,params in unpack:
                        self.assertEqual((tag,name),(0,'zonaMeter13'))
                        reply=rx.msgpack.packb([1,seq,None,7]) if params[0]!=14 else rx.msgpack.packb([1,seq,[2,'offline'],None])
                        writer.write(reply[:2]);await writer.drain();await asyncio.sleep(.002)
                        writer.write(reply[2:]);await writer.drain()
                writer.close()
            server=await asyncio.start_unix_server(mock,path=sock)
            async with server:
                link=rx.Link(sock)
                for n in range(14):
                    self.assertEqual(await asyncio.wait_for(link.exchange(n),2),7)
                with self.assertRaises(ValueError): await link.exchange(14)
                with self.assertRaises(ValueError): await link.exchange(rx.HELLO)
                with self.assertRaises(ValueError): await link.exchange(rx.ACCEPT_HALT)
                link.close()
                self.assertEqual(await link.exchange(5),7)
                link.close()
                await asyncio.sleep(.01)
if __name__=='__main__': unittest.main()
