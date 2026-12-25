"""Exercise the actual macOS installer + remoteocd against an isolated fake USB link."""
import tempfile,hashlib,shutil,subprocess,os
from pathlib import Path
src=Path(__file__).absolute().parents[1]
mock=r'''#!/bin/bash
set -eu
echo "$*" >>"$TRACE"
case "$*" in
  'devices') echo 'List of devices attached'
    echo 'ABC device'
    if [ "$MODE" = multi ];then echo 'DEF device';fi;;
  *proc/device-tree/model*) if [ "$MODE" = wrong ];then echo 'Arduino Ventuno Q arduino,monza'; else echo 'Qualcomm platform arduino,imola qcom,qrb2210';fi;;
  *ZONA_READY*) echo ZONA_READY;;
  *chage*) if [ "$MODE" = fresh ];then echo 'Last password change : password must be changed'; echo '/usr/bin/arduino-passwd';fi;;
  *'sudo -n arduino-passwd'*) test "$(cat)" = 'Test-Only-30';;
  *'mktemp -d'*) echo '/tmp/zona30.hLVhQs27';;
  *'sh ./prepare.sh'*) echo 'ZONA_INSTALLED';;
  *ZONA_ACTIVE*) echo ZONA_ACTIVE;;
  *'/run/zona30/status'*) if [ "$MODE" = no_beacon ]; then echo '1 7 0 0'; else echo '1 7 11 244'; fi;;
  *'/opt/openocd/bin/openocd'*) if [ "$MODE" = fail ]; then exit 8;fi;;
esac
'''
with tempfile.TemporaryDirectory(prefix='zona 30 ') as d:
    field=Path(d)/'offline kit'
    shutil.copytree(src/'field',field)
    kit=field/'kit'
    (kit/'adb').write_text(mock)
    with (kit/'SHA256SUMS').open('w') as f:
        for path in sorted(kit.rglob('*')):
            if path.is_file() and path.name!='SHA256SUMS':
                f.write(hashlib.sha256(path.read_bytes()).hexdigest()+'  ./'+str(path.relative_to(kit))+'\n')
    for mode in ('wrong','multi','fresh','repeat','no_beacon','fail','halt','disable'):
        trace=Path(d)/mode
        script={'halt':'HALT','disable':'DISABLE'}.get(mode,'START')+'.command'
        inp={'fresh':'\nTest-Only-30\nTest-Only-30\n\n','disable':'STOP\n'}.get(mode,'\n\n')
        p=subprocess.run([str(field/script)],cwd=d,env=dict(os.environ,TRACE=str(trace),MODE=mode),text=True,input=inp,capture_output=True,timeout=10)
        called=trace.read_text()
        assert 'Test-Only-30' not in called+p.stdout+p.stderr
        if mode in ('wrong','multi'):
            assert p.returncode and 'push' not in called and 'sudo' not in called
        elif mode=='fail':
            assert p.returncode and 'Приймач увімкнено' not in p.stdout and 'openocd' in called,(p.stdout,p.stderr)
        elif mode=='no_beacon':
            assert not p.returncode and 'Сигналу ще немає' in p.stdout
            assert 'Є сигнал' not in p.stdout and 'ГОТОВО' not in p.stdout
        elif mode in ('halt','disable'):
            assert not p.returncode and 'sudo' in called and 'push' not in called
        else:
            assert not p.returncode and 'Рівень 11' in p.stdout,(p.stdout,p.stderr,called)
            assert ('sudo -n arduino-passwd' in called)==(mode=='fresh')
            assert 'loader.elf' in called and 'filename1' in called and 'Zona30.ino.elf-zsk.bin' in called
            assert 'sudo halt' in called
        print('PASS:',mode)
    (kit/'flash_sketch.cfg').write_text('corrupted')
    p=subprocess.run([str(field/'START.command'),'--check'],capture_output=True,timeout=5)
    assert p.returncode
    print('PASS: corrupt kit rejected')
