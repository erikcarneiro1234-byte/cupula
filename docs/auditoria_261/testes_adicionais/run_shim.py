"""Roda a suite original (copia) no Windows emulando so a semantica POSIX de caminhos do core.validate
(relative_to com '/' em vez de '\\'). Nao altera arquivos; o patch e em memoria."""
import sys, unittest, hashlib, json
from pathlib import Path
root = Path(sys.argv[1]).resolve(); sys.path.insert(0, str(root))
import core
from snapshot import checked
def validate():
    manifest=json.loads(checked(core.ROOT/'core_manifest.json'))
    expected={p.relative_to(core.ROOT).as_posix() for p in (core.ROOT/'fixtures').iterdir()}|{'sentinel_fixtures/series.json','guardian_fixtures.json'}
    if set(manifest)!=expected: raise ValueError('Manifesto incompleto')
    raw={n:checked(core.ROOT/n) for n in sorted(expected)}
    if any(hashlib.sha256(b).hexdigest()!=manifest[n] for n,b in raw.items()): raise ValueError('Fixture divergente')
    return manifest,raw
core.validate = validate
suite = unittest.defaultTestLoader.discover(str(root/'tests'), top_level_dir=str(root/'tests'))
r = unittest.TextTestRunner(verbosity=2).run(suite)
