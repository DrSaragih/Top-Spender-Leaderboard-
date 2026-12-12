"""Publish an explicit static allowlist; never copy credentials, databases or Python sources."""
from pathlib import Path
import shutil
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import server
out=ROOT/'public'
if out.exists():shutil.rmtree(out)
out.mkdir()
files={'index.html','admin.html','admin.js','programs.js','admin.css',*server.DISPLAY_FILES}
# DISPLAY_FILES includes every active public illustration; remaining assets are archived only.
for name in files:
    source=ROOT/name;target=out/name;target.parent.mkdir(parents=True,exist_ok=True)
    if source.suffix=='.html':target.write_bytes(source.read_bytes().replace(b'__DISPLAY_VERSION__',server.DISPLAY_VERSION.encode()))
    else:shutil.copyfile(source,target)
print('Static build ready: '+server.DISPLAY_VERSION)
