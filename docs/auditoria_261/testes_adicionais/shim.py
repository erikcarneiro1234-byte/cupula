import sys, hashlib, json
from pathlib import Path
ROOT = Path(sys.argv[1]).resolve(); sys.path.insert(0, str(ROOT))
import core, snapshot
def validate():
    manifest=json.loads(snapshot.checked(core.ROOT/'core_manifest.json'))
    expected={p.relative_to(core.ROOT).as_posix() for p in (core.ROOT/'fixtures').iterdir()}|{'sentinel_fixtures/series.json','guardian_fixtures.json'}
    if set(manifest)!=expected: raise ValueError('Manifesto incompleto')
    raw={n:snapshot.checked(core.ROOT/n) for n in sorted(expected)}
    if any(hashlib.sha256(b).hexdigest()!=manifest[n] for n,b in raw.items()): raise ValueError('Fixture divergente')
    return manifest,raw
core.validate = validate
