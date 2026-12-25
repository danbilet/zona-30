"""Run the board's shell decisions against test commands only, without privileges."""
from pathlib import Path
import tempfile, os, subprocess, shlex
root=Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    def script(name,body):
        f=d/name
        f.write_text('#!/bin/sh\nset -eu\n'+body+'\n')
        f.chmod(0o755)
    script('id','echo arduino')
    script('sudo','''if [ "$1" = -n ]; then exit 1; fi
test "$*" = "sh ./install.sh"
echo install >> "$TRACE"''')
    script('passwd','''if [ "$#" -gt 0 ]; then echo "arduino $ACCOUNT 0"; exit 0; fi
echo passwd >>"$TRACE"
if [ "$ACCOUNT" = L ];then exit 1;fi''')
    script('chage','''if [ "$EXPIRED" = 1 ];then echo 'Last password change : password must be changed';fi''')
    # Only the named commands exist on PATH, no system sudo, passwd, or systemctl.
    for name in ('dirname','grep','awk'):
        (d/name).symlink_to('/usr/bin/'+name)
    (d/'python3').symlink_to(os.sys.executable)
    # Copy the actual Python files so the import check executes.
    import shutil
    shutil.copytree(root/'field/kit/board', d/'board')
    src=(root/'board/prepare.sh').read_text().replace('/opt/openocd/bin/openocd',str(d/'id')).replace('/usr/bin/systemctl',str(d/'id'))
    (d/'board/prepare.sh').write_text(src)
    for state,expired,expected in [('P','1',['passwd','install']),('NP','0',['passwd','install']),
                                   ('P','0',['install']),('L','0',['passwd'])]:
        trace=d/(state+expired)
        r=subprocess.run(['/bin/sh','./prepare.sh'],cwd=d/'board',capture_output=True,
                  env={'PATH':str(d),'TRACE':str(trace),'ACCOUNT':state,'EXPIRED':expired})
        assert trace.exists() and trace.read_text().splitlines()==expected, (state,r.stderr,r.stdout)
        assert bool(r.returncode)==(state=='L')
    print('PASS: board account states P, P expired, NP, rejected L')
    service=(root/'board/zona30.service').read_text().splitlines()
    post=next(l for l in service if l.startswith('ExecStopPost=')).split('=+',1)[1]
    command=shlex.split(post.replace('$$','$'))
    assert command[:2]==['/bin/sh','-c']
    script('record','echo "$*" >>"$TRACE"')
    assert command[2].count('/usr/bin/systemctl')==1
    command[2]=command[2].replace('/usr/bin/systemctl',str(d/'record'))
    stop=d/'stop'
    for code,status in [('killed','30'),('exited','1'),('exited','0'),('exited','30')]:
        subprocess.run(command,env={'PATH':str(d),'TRACE':str(stop),'EXIT_CODE':code,
                       'EXIT_STATUS':status},cwd=d,check=True)
        if status!='30' or code!='exited':assert not stop.exists()
    assert stop.read_text().splitlines()==['--no-block halt']
    print('PASS: shutdown condition only fires on confirmed exit 30 (systemctl simulated)')
