"""Actual Arduino Router <-> pseudo-UART <-> C++ panel using real RPClite.

No physical port, system bus, Apple Bluetooth or shutdown command is used.
"""
import asyncio
import os
import pty
import subprocess
import sys
import tempfile
import tty
from pathlib import Path
from test_receiver import rx, root


def finish(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(2)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


async def run(binary):
    with tempfile.TemporaryDirectory(dir='/tmp') as tmp:
        master, slave = pty.openpty()
        tty.setraw(slave)
        os.set_blocking(master, False)
        path = tmp + '/router.sock'
        serial = os.ttyname(slave)
        def start_router():
            return subprocess.Popen([binary,'-u',path,'-m','127.0.0.1:0','-p',serial])
        board = subprocess.Popen([str(root/'work/test-panel'),'--router',str(master)],pass_fds=(master,),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL)
        router = None
        link = rx.Link(path)
        try:
            for n in range(2):
                # Timeout on cold start followed by a router-only restart.
                await asyncio.sleep(2.1 if n == 0 else .5)
                router = start_router()
                async def handshake():
                    while True:
                        assert router.poll() is None and board.poll() is None
                        try:
                            result = await asyncio.wait_for(link.exchange(rx.HELLO),1.2)
                            assert result==39, result
                            return
                        except (OSError,ValueError,asyncio.TimeoutError):
                            link.close()
                            await asyncio.sleep(.2)
                await asyncio.wait_for(handshake(),15)
                await asyncio.wait_for(rx.probe(path),3)
                for level in [14,0,1,6,13,9,2,0]:
                    assert await asyncio.wait_for(link.exchange(level),1)==7
                # A forged or stale acknowledgement cannot halt a fresh session.
                try:
                    await asyncio.wait_for(link.exchange(rx.ACCEPT_HALT),1)
                    raise AssertionError('unexpected ack')
                except ValueError:
                    pass
                link.close()
                finish(router)
                print('PASS: real Arduino Router + RPClite /',('late boot','router-only restart')[n])
        finally:
            link.close()
            finish(board)
            finish(router)
            os.close(slave)
            os.close(master)

if __name__=='__main__':
    asyncio.run(run(sys.argv[1]))
