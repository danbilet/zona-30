"""UNO Q host service. Linux BlueZ + local Arduino Router, offline, no pairing."""
import asyncio
import os
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent / 'vendor'))
from dbus_next import BusType, Message, MessageType, Variant
from dbus_next.aio import MessageBus
import msgpack
from meter import Observations

DEVICE = 'org.bluez.Device1'
ADAPTER = 'org.bluez.Adapter1'
PROPS = 'org.freedesktop.DBus.Properties'
OBJECTS = 'org.freedesktop.DBus.ObjectManager'
DBUS = 'org.freedesktop.DBus'
STATUS = Path('/run/zona30/status')
SOCKET = '/var/run/arduino-router.sock'


async def call(bus, path, interface, method, signature='', body=None, dest='org.bluez'):
    request = Message(destination=dest, path=path, interface=interface, member=method,
                      signature=signature, body=body or [])
    result = await asyncio.wait_for(bus.call(request), 7)
    if result.message_type == MessageType.ERROR:
        raise RuntimeError(f'{method}: {result.error_name} {result.body}')
    return result.body


class Radio:
    def __init__(self):
        self.ready = False
        self.observed = Observations()
        self.adapter = None

    def event(self, msg):
        if msg.message_type != MessageType.SIGNAL:
            return
        now = time.monotonic()
        if msg.interface == OBJECTS and msg.member == 'InterfacesAdded':
            path, items = msg.body
            if DEVICE in items:
                self.observed.update(path, items[DEVICE], now)
        elif msg.interface == OBJECTS and msg.member == 'InterfacesRemoved':
            self.observed.remove(msg.body[0])
            if msg.body[0] == self.adapter:
                self.ready = False
        elif msg.interface == PROPS and msg.member == 'PropertiesChanged':
            kind, updates, invalid = msg.body
            if kind == DEVICE:
                self.observed.update(msg.path, updates, now, invalid=invalid)
            elif kind == ADAPTER and msg.path == self.adapter:
                for key in ('Powered', 'Discovering'):
                    if key in updates and not updates[key].value:
                        self.ready = False

    async def session(self, bus):
        bus.add_message_handler(self.event)
        for interface in (OBJECTS, PROPS):
            rule = f"type='signal',sender='org.bluez',interface='{interface}'"
            await call(bus, '/org/freedesktop/DBus', DBUS, 'AddMatch', 's', [rule], DBUS)
        objects, = await call(bus, '/', OBJECTS, 'GetManagedObjects')
        paths = [path for path, obj in objects.items() if ADAPTER in obj]
        if not paths:
            raise RuntimeError('No BLE adapter yet')
        self.adapter = paths[0]
        for path, items in objects.items():
            if DEVICE in items:
                self.observed.update(path, items[DEVICE], time.monotonic(), initial=True)
        if not objects[self.adapter][ADAPTER]['Powered'].value:
            await call(bus, self.adapter, PROPS, 'Set', 'ssv',
                       [ADAPTER, 'Powered', Variant('b', True)])
        params = {'Transport': Variant('s', 'le'), 'DuplicateData': Variant('b', True)}
        await call(bus, self.adapter, ADAPTER, 'SetDiscoveryFilter', 'a{sv}', [params])
        await call(bus, self.adapter, ADAPTER, 'StartDiscovery')
        self.ready = True
        print('BLE listening', flush=True)
        while self.ready and bus.connected:
            await asyncio.sleep(2)
            result, = await call(bus, self.adapter, PROPS, 'Get', 'ss', [ADAPTER,'Discovering'])
            self.ready = result.value

    async def run(self):
        while True:
            bus = None
            try:
                self.observed = Observations()
                bus = await MessageBus(bus_type=BusType.SYSTEM).connect()
                await self.session(bus)
            except Exception as exc:
                print('BLE:', str(exc), flush=True)
            finally:
                self.ready = False
                if bus:
                    bus.disconnect()
            await asyncio.sleep(2)


class Link:
    def __init__(self, path=SOCKET):
        self.path = path
        self.writer = None
        self.seq = 0

    def close(self):
        if self.writer:
            self.writer.close()
            self.writer = None

    async def exchange(self, level):
        if not self.writer:
            self.reader, self.writer = await asyncio.open_unix_connection(self.path)
            self.unpacker = msgpack.Unpacker(raw=False, max_buffer_size=8192)
        self.seq = (self.seq+1) % 60000
        self.writer.write(msgpack.packb([0, self.seq, 'zonaMeter', [level]]))
        await self.writer.drain()
        while True:
            data = await self.reader.read(2048)
            if not data:
                raise ConnectionError('Router disconnected')
            self.unpacker.feed(data)
            for msg in self.unpacker:
                if isinstance(msg,list) and len(msg)==4 and msg[:2]==[1,self.seq]:
                    if msg[2] is not None or type(msg[3]) is not int or not 0 <= msg[3] <= 15:
                        raise ValueError(f'Unexpected router reply: {msg[2:]}')
                    return msg[3]


async def main():
    radio = Radio()
    link = Link()
    scan = None
    last_error = None
    last_ok = time.monotonic()
    try:
        while True:
            meter = radio.observed.meter
            now = time.monotonic()
            level = meter.level(now) if radio.ready else 14
            mask = -1
            try:
                mask = await asyncio.wait_for(link.exchange(level), 1.8)
                last_error = None
                last_ok = time.monotonic()
                # No scanning unless our firmware is actually running.
                if scan is None or scan.done():
                    scan = asyncio.create_task(radio.run())
                if mask & 8:
                    os.sync()
                    return 30
            except Exception as exc:
                link.close()
                if str(exc) != last_error:
                    print('MCU:', repr(exc), flush=True)
                    last_error = str(exc)
                if time.monotonic()-last_ok > 60 and scan is not None:
                    scan.cancel()
                    scan = None
            tmp = STATUS.with_suffix('.tmp')
            tmp.write_text(f'{int(radio.ready)} {mask} {level} {meter.count} {int(now)}\n')
            tmp.replace(STATUS)
            await asyncio.sleep(.25 if mask >= 0 else 1)
    finally:
        if scan:
            scan.cancel()
        link.close()


if __name__ == '__main__':
    sys.exit(asyncio.run(main()))
