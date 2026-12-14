"""Build the same ZIP from the same source, excluding all installed state."""
from pathlib import Path
import hashlib, json, sys, zipfile
ROOT=Path(__file__).resolve().parent
selected=('server.mjs','synthetic.mjs','test_mcp.mjs','upstream.json','README.md','package.json','package-lock.json','prepare_upstream.py','package_source.py','fixtures/registry.json','fixtures/TEST-01/NAME.txt','fixtures/TEST-02/NAME.txt','fixtures/TEST-02/PROOF.txt')
def h(raw): return hashlib.sha256(raw).hexdigest()

if __name__=='__main__':
    target=Path(sys.argv[1])
    files={name:(ROOT/name).read_bytes() for name in selected}
    files['PACKAGE-MANIFEST.json']=(json.dumps({name:h(raw) for name,raw in files.items()},sort_keys=True,indent=2)+'\n').encode()
    with zipfile.ZipFile(target,'x') as out:
        for name, raw in sorted(files.items()):
            info=zipfile.ZipInfo(name,(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            out.writestr(info,raw)
    with zipfile.ZipFile(target) as bundle:
        assert {k:h(bundle.read(k)) for k in selected}==json.loads(bundle.read('PACKAGE-MANIFEST.json'))
    print(h(target.read_bytes()))
