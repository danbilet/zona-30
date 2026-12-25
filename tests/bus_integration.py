"""Private D-Bus daemon + fake BlueZ + local MsgPack MCU; never contacts system BLE."""
import asyncio, os, sys, tempfile, subprocess, time
from pathlib import Path
from unittest.mock import patch
from test_receiver import rx, BEACON, properties, Variant
from dbus_next import Message, MessageType
from dbus_next.aio import MessageBus

P='/org/bluez/hci0'
DEVICE_PATH=P+'/dev_11_22_33_44_55_66'
async def run(address, directory):
    os.environ['DBUS_SYSTEM_BUS_ADDRESS']=address
    fake=await MessageBus(bus_address=address).connect()
    await fake.request_name('org.bluez')
    powered=False
    discovering=False
    log=[]
    def handler(msg):
        nonlocal powered,discovering
        if msg.message_type != MessageType.METHOD_CALL:
            return
        log.append(msg.member)
        if msg.member=='GetManagedObjects':
            return Message.new_method_return(msg,'a{oa{sa{sv}}}',[{P:{rx.ADAPTER:{'Powered':Variant('b',powered)}}}])
        if msg.member=='Set':
            powered=msg.body[2].value
        if msg.member=='SetDiscoveryFilter':
            assert msg.body[0]['DuplicateData'].value and msg.body[0]['Transport'].value=='le'
        if msg.member=='StartDiscovery':
            discovering=powered
        if msg.member=='Get':
            return Message.new_method_return(msg,'v',[Variant('b',discovering)])
        return Message.new_method_return(msg)
    fake.add_message_handler(handler)
    notices=[]
    halt=False
    async def mcu(reader,writer):
        unpack=rx.msgpack.Unpacker(raw=False)
        while data:=await reader.read(1024):
            unpack.feed(data)
            for tag,seq,name,params in unpack:
                assert tag==0 and name=='zonaMeter'
                notices.append(params[0])
                writer.write(rx.msgpack.packb([1,seq,None,15 if halt else 7]))
                await writer.drain()
        writer.close()
    async def until(check,timeout=4):
        t=time.monotonic()
        while not check():
            if time.monotonic()-t>timeout:
                raise RuntimeError(f'timeout: {log}, {notices}')
            await asyncio.sleep(.04)
    sock=directory+'/sim.sock'
    server=await asyncio.start_unix_server(mcu,path=sock)
    link=rx.Link(sock)
    async with server:
        with patch.object(rx,'Link',return_value=link),patch.object(rx,'STATUS',Path(directory)/'status'),patch('os.sync') as sync:
            task=asyncio.create_task(rx.main())
            await until(lambda: discovering and 0 in notices)
            await fake.send(Message.new_signal('/',rx.OBJECTS,'InterfacesAdded','oa{sa{sv}}',[DEVICE_PATH,{rx.DEVICE:properties(-84,BEACON)}]))
            await until(lambda: 0<notices[-1]<5)
            for i in range(12):
                await fake.send(Message.new_signal(DEVICE_PATH,rx.PROPS,'PropertiesChanged','sa{sv}as',[rx.DEVICE,properties(-28),[]]))
                await asyncio.sleep(.16)
            await until(lambda:notices[-1]==13)
            assert rx.STATUS.read_text().startswith('1 7 13 ')
            await until(lambda:notices[-1]==0,6)
            halt=True
            assert await asyncio.wait_for(task,2)==30
            sync.assert_called_once()
            print('PASS: D-Bus → BlueZ stub → Linux receiver → socket MCU stub',notices)
    fake.disconnect()

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        config=Path(tmp)/'demo.conf'
        config.write_text('<busconfig><type>session</type><listen>unix:path='+tmp+'/bus</listen><auth>EXTERNAL</auth><policy context="default"><allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/></policy></busconfig>')
        proc=subprocess.Popen([sys.argv[1] if len(sys.argv)>1 else 'dbus-daemon','--config-file='+str(config),'--nofork','--print-address=1'],stdout=subprocess.PIPE,text=True)
        try:
            address=proc.stdout.readline().strip()
            assert address.startswith('unix:')
            asyncio.run(run(address,tmp))
        finally:
            proc.terminate();proc.wait(timeout=4)
