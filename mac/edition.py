"""Generate the local, single-file reader and update the static cache manifest."""
from base64 import b64encode
from hashlib import sha256
from pathlib import Path
import json
import re

root = Path(__file__).resolve().parents[1]
src = root / 'docs'
kit = root / 'field'
kit.mkdir(exist_ok=True)
mimes = {'.svg':'image/svg+xml', '.woff2':'font/woff2', '.jpg':'image/jpeg'}
def inline(name):
    file = src / name
    return 'data:'+mimes[file.suffix]+';base64,'+b64encode(file.read_bytes()).decode('ascii')

page = (src/'index.html').read_text()
for sheet in ['fonts.css','sheet.css']:
    css = (src/sheet).read_text()
    css = re.sub(r'url\(["\']?((?:type|assets)/[^\)"\']+)["\']?\)',
                 lambda m:'url("'+inline(m[1])+'")',css)
    page = page.replace(f'<link rel="stylesheet" href="{sheet}">','<style>'+css+'</style>')
for item in (src/'assets').glob('*.svg'):
    name = 'assets/'+item.name
    page = page.replace('"'+name+'"','"'+inline(name)+'"')
page = page.replace('<script src="reader.js"></script>','<script>'+(src/'reader.js').read_text()+'</script>')
licenses = '\n'.join(f.read_text() for f in sorted((src/'type').glob('*OFL.txt')))
page = page.replace('</body>', '<template id="font-licenses">'+licenses+'</template></body>')
(kit/'PD-30.html').write_text(page)

paths = sorted(p.relative_to(src).as_posix() for p in src.rglob('*') if p.is_file()
               and p.suffix in {*mimes, '.css','.html','.js'} and p.name!='sw.js')
digest = sha256(b''.join((src/f).read_bytes() for f in paths)).hexdigest()[:10]
worker = (src/'sw.js').read_text().split('\n',2)[2]
(src/'sw.js').write_text(f"const version='pd30-{digest}';\nconst items={json.dumps(['./']+paths)};\n"+worker)
