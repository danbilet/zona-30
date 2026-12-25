"""Run macOS entry points with a simulated ADB target. Never open a USB device."""
import tempfile,hashlib,shutil,subprocess,os
from pathlib import Path
src=Path(__file__).absolute().parents[1]
mock=r'''#!/bin/bash
set -eu
echo "$*" >>"$TRACE"
case "$*" in
  'version') if [ "$MODE" = blocked ]; then exit 126; fi;;
  'devices') echo 'List of devices attached'
    echo 'ABC device'
    if [ "$MODE" = multi ];then echo 'DEF device';fi;;
  *proc/device-tree/model*) if [ "$MODE" = wrong ];then echo 'Arduino Ventuno Q arduino,monza'; else echo 'Qualcomm platform arduino,imola qcom,qrb2210';fi;;
  *ZONA_READY*) echo ZONA_READY;;
  *chage*)
    case "$MODE" in
      fresh|helper_fail|legacy|passwd_fail|unchanged)
        if test -f "$TRACE.changed" && [ "$MODE" != unchanged ]; then echo 'Last password change : Dec 1, 2026'
        else
          echo 'Last password change : password must be changed'
          if [[ "$MODE" = fresh || "$MODE" = helper_fail ]];then echo '/usr/bin/arduino-passwd';fi
        fi;;
      *) echo 'Last password change : Dec 1, 2026';;
    esac;;
  *'sudo -n arduino-passwd'*) test "$(cat)" = 'Test-Only-30'; if [ "$MODE" = helper_fail ];then exit 1;fi;touch "$TRACE.changed";;
  *'shell -t LC_ALL=C passwd') if [ "$MODE" = passwd_fail ];then exit 1;fi;touch "$TRACE.changed";;
  *'mktemp -d'*) echo '/tmp/zona30.hLVhQs27';;
  *'sh ./prepare.sh'*) if [ "$MODE" = prepare_fail ];then exit 2;fi; echo 'ZONA_INSTALLED';;
  *ZONA_ACTIVE*) if [ "$MODE" = router_fail ];then exit 1;fi;echo ZONA_ACTIVE;;
  *'/run/zona30/status'*)
    case "$MODE" in
      no_beacon) echo '1 7 0 0 -1';;
      frozen) echo '1 7 8 244 230';;
      stale) echo '1 7 7 240 6000';;
      down) echo '0 -1 14 0 -1';;
      *) n=$(grep -c '/run/zona30/status' "$TRACE"); echo "1 7 11 $n 43";;
    esac;;
  *'/opt/openocd/bin/openocd'*) if [ "$MODE" = fail ];then exit 8;fi
    if [ "$MODE" != no_marker ]; then echo PD30_FLASH_OK; fi;;
esac
'''
with tempfile.TemporaryDirectory(prefix='zona 30 ') as d:
    field=Path(d)/'offline kit'
    shutil.copytree(src/'field',field)
    subprocess.run([str(field/'CHECK.command')],check=True,capture_output=True,timeout=12)
    kit=field/'kit'
    assert not (kit/'remoteocd').exists()
    (kit/'adb').write_text(mock)
    with (kit/'SHA256SUMS').open('w') as f:
        for path in sorted(kit.rglob('*')):
            if path.is_file() and path.name!='SHA256SUMS':
                f.write(hashlib.sha256(path.read_bytes()).hexdigest()+'  ./'+str(path.relative_to(kit))+'\n')
    # Only skip waits in the fake device run.
    sleep=Path(d)/'sleep'
    sleep.write_text('#!/bin/sh\nexit 0\n')
    sleep.chmod(0o755)
    for mode in ('blocked','wrong','multi','fresh','repeat','legacy','helper_fail','passwd_fail',
                 'unchanged','prepare_fail','router_fail','no_beacon','stale','frozen','down',
                 'fail','no_marker','halt','disable'):
        trace=Path(d)/mode
        script={'halt':'HALT','disable':'DISABLE'}.get(mode,'START')+'.command'
        inp='\nTest-Only-30\nTest-Only-30\n\n' if mode in ('fresh','helper_fail') else ('STOP\n' if mode=='disable' else '\n\n')
        p=subprocess.run([str(field/script)],cwd=d,env=dict(os.environ,TRACE=str(trace),MODE=mode,PATH=d+':'+os.environ['PATH']),text=True,input=inp,capture_output=True,timeout=14)
        called=trace.read_text()
        assert 'Test-Only-30' not in called+p.stdout+p.stderr
        if mode in ('wrong','multi','blocked'):
            assert p.returncode and 'push' not in called and 'sudo' not in called
            if mode=='blocked': assert 'не запустив adb' in p.stdout
        elif mode in ('fail','no_marker','down'):
            assert p.returncode and 'Приймач увімкнено' not in p.stdout and 'openocd' in called,(p.stdout,p.stderr)
        elif mode in ('passwd_fail','unchanged','prepare_fail','router_fail'):
            assert p.returncode and 'set filename0' not in called
        elif mode in ('no_beacon','stale','frozen'):
            assert not p.returncode and 'Стабільний прийом не підтверджено' in p.stdout,(p.stderr,p.stdout)
            assert 'Є сигнал' not in p.stdout and 'ГОТОВО' not in p.stdout
        elif mode in ('halt','disable'):
            assert not p.returncode and 'sudo' in called and 'push' not in called
        else:
            assert not p.returncode and 'Рівень 11' in p.stdout,(p.stdout,p.stderr,called)
            assert ('sudo -n arduino-passwd' in called)==(mode in ('fresh','helper_fail'))
            assert ('shell -t LC_ALL=C passwd' in called)==(mode in ('legacy','helper_fail'))
            assert 'sudo halt' in called and called.count('/run/zona30/status')>=2
            stage='/tmp/zona30.hLVhQs27/'
            command=next(line for line in called.splitlines() if 'set filename0' in line)
            for filename in ['loader.elf','Zona30.ino.elf-zsk.bin','flash_sketch.cfg']:
                assert stage+filename in called.split(command)[0]
                assert stage+filename in command
            assert "set filename0 "+stage+"loader.elf" in command
            assert "set filename1 "+stage+"Zona30.ino.elf-zsk.bin" in command
        print('PASS:',mode)
    (kit/'flash_sketch.cfg').write_text('corrupted')
    p=subprocess.run([str(field/'START.command'),'--check'],capture_output=True,timeout=5)
    assert p.returncode and 'пошкоджені' in p.stdout.decode()
    print('PASS: corrupt kit rejected')
