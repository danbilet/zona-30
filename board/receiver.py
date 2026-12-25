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
ROUTE = 'zonaMeter13'
HELLO, ACCEPT_HALT = 16, 15
HELLO_REPLY, HALT_REPLY = 32, 16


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
        self.refreshing = False
        self.next_scan = 0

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
                if 'Powered' in updates and not updates['Powered'].value:
                    self.ready = False
                if not self.refreshing and 'Discovering' in updates and not updates['Discovering'].value:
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
        if not objects[self.adapter][ADAPTER]['Powered'].value:
            await call(bus, self.adapter, PROPS, 'Set', 'ssv',
                       [ADAPTER, 'Powered', Variant('b', True)])
        params = {'Transport': Variant('s', 'le'), 'DuplicateData': Variant('b', True)}
        try:
            await call(bus, self.adapter, ADAPTER, 'SetDiscoveryFilter', 'a{sv}', [params])
        except RuntimeError as err:
            if not any(reason in str(err) for reason in ('InvalidArgs','NotSupported','UnknownMethod','Failed')):
                raise
            if 'UnknownMethod' not in str(err):
                params.pop('DuplicateData')
                await call(bus, self.adapter, ADAPTER, 'SetDiscoveryFilter', 'a{sv}', [params])
        await call(bus, self.adapter, ADAPTER, 'StartDiscovery')
        self.ready = True
        self.next_scan = time.monotonic() + 6
        print('BLE listening', flush=True)
        while self.ready and bus.connected:
            await asyncio.sleep(1)
            if not self.ready:
                break
            result, = await call(bus, self.adapter, PROPS, 'Get', 'ss', [ADAPTER,'Discovering'])
            self.ready = result.value
            if self.ready:
                await self.refresh_if_quiet(bus, time.monotonic())

    async def refresh_if_quiet(self, bus, now):
        # Restart our own discovery session, never toggle the system adapter.
        # Keep the meter, so a transient gap doesn't masquerade as a lost target.
        if now < self.next_scan or now-self.observed.meter.last < 3:
            return
        self.refreshing = True
        try:
            await call(bus, self.adapter, ADAPTER, 'StopDiscovery')
            await call(bus, self.adapter, ADAPTER, 'StartDiscovery')
            self.next_scan = now+6
        finally:
            self.refreshing = False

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

    async def request(self, method, params):
        if not self.writer:
            self.reader, self.writer = await asyncio.open_unix_connection(self.path)
            self.unpacker = msgpack.Unpacker(raw=False, max_buffer_size=8192)
        self.seq = (self.seq+1) % 60000
        self.writer.write(msgpack.packb([0, self.seq, method, params]))
        await self.writer.drain()
        while True:
            data = await self.reader.read(2048)
            if not data:
                raise ConnectionError('Router disconnected')
            self.unpacker.feed(data)
            for msg in self.unpacker:
                if isinstance(msg,list) and len(msg)==4 and msg[:2]==[1,self.seq]:
                    if msg[2] is not None:
                        raise ValueError(f'Unexpected router reply: {msg[2:]}')
                    return msg[3]

    async def exchange(self, level):
        result = await self.request(ROUTE, [level])
        flag = {HELLO:HELLO_REPLY, ACCEPT_HALT:HALT_REPLY}.get(level)
        if type(result) is not int or (flag is None and not 0 <= result <= 15) or (
                flag is not None and not flag <= result <= flag+7):
            raise ValueError(f'Unexpected MCU state {result}')
        return result


async def probe(path=SOCKET):
    """Check actual router protocol and permissions on a throwaway connection."""
    link = Link(path)
    try:
        # Disconnect drops only this probe's registration.
        if await link.request('$/register', [f'zonaProbe{os.getpid()}']) is not True:
            raise RuntimeError('Router registration failed')
        try:
            await link.request('$/reset', [])
        except ValueError:
            print('Legacy router without reset, using registration only', flush=True)
    finally:
        link.close()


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
                if link.writer is None:
                    await asyncio.wait_for(link.exchange(HELLO), 1.8)
                mask = await asyncio.wait_for(link.exchange(level), 1.8)
                last_error = None
                last_ok = time.monotonic()
                if scan is None or scan.done():
                    scan = asyncio.create_task(radio.run())
                if mask & 8:
                    # Only a live, newly confirmed request may stop this boot.
                    # Close discovery before acknowledging so Linux can halt.
                    scan.cancel()
                    await asyncio.gather(scan, return_exceptions=True)
                    scan = None
                    os.sync()
                    reply = await asyncio.wait_for(link.exchange(ACCEPT_HALT), 1.8)
                    if reply != (HALT_REPLY | (mask & 7)):
                        raise ValueError('Halt refused by MCU')
                    return 30
            except Exception as exc:
                mask = -1
                link.close()
                if str(exc) != last_error:
                    print('MCU:', repr(exc), flush=True)
                    last_error = str(exc)
                if time.monotonic()-last_ok > 60 and scan is not None:
                    scan.cancel()
                    await asyncio.gather(scan, return_exceptions=True)
                    scan = None
            # Incoming D-Bus events may have advanced the meter during RPC.
            # Sample count, level and timestamp from one consistent snapshot.
            meter = radio.observed.meter
            now = time.monotonic()
            level = meter.level(now) if radio.ready else 14
            tmp = STATUS.with_suffix('.tmp')
            # Field six is the age in ms of the last real sample, -1 if absent.
            age = int((now-meter.last)*1000) if meter.count else -1
            tmp.write_text(f'{int(radio.ready)} {mask} {level} {meter.count} {int(now)} {age}\n')
            tmp.replace(STATUS)
            await asyncio.sleep(.25 if mask >= 0 else 1)
    finally:
        if scan:
            scan.cancel()
            await asyncio.gather(scan, return_exceptions=True)
        link.close()


if __name__ == '__main__':
    if sys.argv[1:] == ['--probe']:
        asyncio.run(asyncio.wait_for(probe(), 5))
    else:
        sys.exit(asyncio.run(main()))
