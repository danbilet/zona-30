"""Private D-Bus and simulated BlueZ. Optionally connect real Router and C++ panel."""
import asyncio, os, sys, tempfile, subprocess, time, pty, tty
from pathlib import Path
from unittest.mock import patch
from test_receiver import rx, BEACON, properties, Variant, root
from router_integration import finish
from dbus_next import Message, MessageType
from dbus_next.aio import MessageBus

P='/org/bluez/hci0'
DEVICE_PATH=P+'/dev_11_22_33_44_55_66'
async def run(address, directory, router_binary=None):
    os.environ['DBUS_SYSTEM_BUS_ADDRESS']=address
    fake=await MessageBus(bus_address=address).connect()
    await fake.request_name('org.bluez')
    powered=False
    discovering=False
    log=[]
    rejected=False
    def handler(msg):
        nonlocal powered,discovering,rejected
        if msg.message_type != MessageType.METHOD_CALL:
            return
        log.append(msg.member)
        if msg.member=='GetManagedObjects':
            return Message.new_method_return(msg,'a{oa{sa{sv}}}',[{P:{rx.ADAPTER:{'Powered':Variant('b',powered)}}}])
        if msg.member=='Set':
            powered=msg.body[2].value
        if msg.member=='SetDiscoveryFilter':
            assert msg.body[0]['Transport'].value=='le'
            if not rejected:
                assert msg.body[0]['DuplicateData'].value
                rejected=True
                return Message.new_error(msg,'org.bluez.Error.NotSupported','Old BlueZ')
            assert 'DuplicateData' not in msg.body[0]
        if msg.member=='StopDiscovery':
            discovering=False
            fake.send(Message.new_signal(P,rx.PROPS,'PropertiesChanged','sa{sv}as',
                      [rx.ADAPTER,{'Discovering':Variant('b',False)},[]]))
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
                assert tag==0 and name==rx.ROUTE
                notices.append(params[0])
                reply = 15 if halt else 7
                if params[0]==rx.HELLO: reply=39
                if params[0]==rx.ACCEPT_HALT: reply=23
                writer.write(rx.msgpack.packb([1,seq,None,reply]))
                await writer.drain()
        writer.close()
    async def until(check,timeout=4):
        t=time.monotonic()
        while not check():
            if time.monotonic()-t>timeout:
                raise RuntimeError(f'timeout: {log}, {notices}')
            await asyncio.sleep(.04)
    sock=directory+'/sim.sock'
    if router_binary:
        master,slave=pty.openpty()
        tty.setraw(slave)
        os.set_blocking(master,False)
        panel=subprocess.Popen([str(root/'work/test-panel'),'--router',str(master)],pass_fds=(master,),
                               stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        router=subprocess.Popen([router_binary,'-u',sock,'-m','127.0.0.1:0','-p',os.ttyname(slave)])
        os.set_blocking(panel.stdout.fileno(),False)
        frames=[]
        def shown(n):
            data=os.read(panel.stdout.fileno(),1024) if ready() else b''
            if data:
                frames.extend(int(f) for f in data.splitlines())
            return frames and frames[-1]==n
        def ready():
            import select
            return select.select([panel.stdout.fileno()],[],[],0)[0]
        link=rx.Link(sock)
        try:
            with patch.object(rx,'Link',return_value=link),patch.object(rx,'STATUS',Path(directory)/'real-status'),patch('os.sync') as sync:
                task=asyncio.create_task(rx.main())
                await until(lambda: discovering and shown(1),15)
                await fake.send(Message.new_signal('/',rx.OBJECTS,'InterfacesAdded','oa{sa{sv}}',
                                [DEVICE_PATH,{rx.DEVICE:properties(-84,BEACON)}]))
                await until(lambda: shown(24))
                for i in range(13):
                    await fake.send(Message.new_signal(DEVICE_PATH,rx.PROPS,'PropertiesChanged','sa{sv}as',
                                                       [rx.DEVICE,properties(-28,BEACON),[]]))
                    await asyncio.sleep(.14)
                await until(lambda: shown(104))
                await until(lambda: shown(1),10)
                await fake.send(Message.new_signal(DEVICE_PATH,rx.PROPS,'PropertiesChanged','sa{sv}as',
                                                   [rx.DEVICE,properties(-48,BEACON),[]]))
                await until(lambda: shown(104))
                panel.stdin.write(bytes([5]));panel.stdin.flush()
                assert await asyncio.wait_for(task,7)==30
                sync.assert_called_once()
                await until(lambda: shown(22))
                print('PASS: private D-Bus -> receiver -> real Router -> compiled sketch -> matrix -> A+C ack, no shutdown',frames)
        finally:
            finish(panel)
            finish(router)
            os.close(slave);os.close(master)
            fake.disconnect()
        return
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
            assert notices[0]==rx.HELLO and rejected
            await until(lambda:'StopDiscovery' in log,7)
            await until(lambda:log.count('StartDiscovery')>=2)
            assert notices[-1]==13
            await until(lambda:notices[-1]==0,5)
            await fake.send(Message.new_signal(DEVICE_PATH,rx.PROPS,'PropertiesChanged','sa{sv}as',
                                               [rx.DEVICE,properties(-48,BEACON),[]]))
            await until(lambda:notices[-1]==13)

            halt=True
            assert await asyncio.wait_for(task,2)==30
            sync.assert_called_once()
            assert notices[-1]==rx.ACCEPT_HALT
            print('PASS: BlueZ fallback, discovery refresh, silence, reacquisition and halt handshake')
    fake.disconnect()

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        config=Path(tmp)/'demo.conf'
        config.write_text('<busconfig><type>session</type><listen>unix:path='+tmp+'/bus</listen><auth>EXTERNAL</auth><policy context="default"><allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/></policy></busconfig>')
        proc=subprocess.Popen([sys.argv[1] if len(sys.argv)>1 else 'dbus-daemon','--config-file='+str(config),'--nofork','--print-address=1'],stdout=subprocess.PIPE,text=True)
        try:
            address=proc.stdout.readline().strip()
            assert address.startswith('unix:')
            asyncio.run(run(address,tmp,sys.argv[2] if len(sys.argv)>2 else None))
        finally:
            proc.terminate();proc.wait(timeout=4)
