"""Copy exact approved synthetic fixture bytes from a SHA-pinned ZIP."""
from pathlib import Path
import hashlib, json, sys, zipfile

ROOT=Path(__file__).resolve().parent
EXPECTED='fa4c1082f4d326608f81089968f2d194ba46578b8bae309abb1435da3d1bd791'
PATHS=('registry.json','TEST-01/NAME.txt','TEST-02/NAME.txt','TEST-02/PROOF.txt')
def digest(raw): return hashlib.sha256(raw).hexdigest()

if __name__=='__main__':
    source=Path(sys.argv[1])
    if digest(source.read_bytes())!=EXPECTED:
        raise SystemExit('Upstream release SHA mismatch')
    fixtures={}
    with zipfile.ZipFile(source) as bundle:
        version=bundle.read('VERSION').decode().strip()
        for name in PATHS:
            entry='fixtures/'+name
            raw=bundle.read(entry)
            if digest(raw)!=json.loads(bundle.read('PACKAGE-MANIFEST.json'))[entry]:
                raise SystemExit('Upstream fixture SHA mismatch')
            fixtures[name]=raw
    for name, raw in fixtures.items():
        dest=ROOT/'fixtures'/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        with dest.open('xb') as f: f.write(raw)
    origin={'version':version,'archive_sha256':EXPECTED,'fixtures':{name:digest(raw) for name,raw in fixtures.items()}}
    with (ROOT/'upstream.json').open('x',encoding='utf-8',newline='\n') as f:
        f.write(json.dumps(origin,indent=2,sort_keys=True)+'\n')
