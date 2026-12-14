"""Assemble deterministic offline distribution from explicit inventory."""
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT=Path(__file__).resolve().parent
FILES=('README.md','VERSION','app.py','connector.py','test_mvp.py','package.py','fixtures/registry.json','fixtures/TEST-01/NAME.txt','fixtures/TEST-02/NAME.txt','fixtures/TEST-02/PROOF.txt')
def digest(data):
    return hashlib.sha256(data).hexdigest()

if __name__=='__main__':
    target=Path(sys.argv[1])
    contents={name:(ROOT/name).read_bytes() for name in FILES}
    contents['PACKAGE-MANIFEST.json']=(json.dumps({name:digest(raw) for name,raw in contents.items()},sort_keys=True,indent=2)+'\n').encode()
    with zipfile.ZipFile(target,'x') as out:
        for name, raw in sorted(contents.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            out.writestr(info,raw)
    with zipfile.ZipFile(target) as package:
        manifest=json.loads(package.read('PACKAGE-MANIFEST.json'))
        assert {name:digest(package.read(name)) for name in FILES}==manifest
    print(digest(target.read_bytes()))
