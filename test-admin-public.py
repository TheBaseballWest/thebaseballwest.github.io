import importlib.util,json
from pathlib import Path
spec=importlib.util.spec_from_file_location('publisher','apply-preseason.py');p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
d=json.loads(Path('preseason-public.json').read_text());s=Path('index.html').read_text()
assert len(p.sanitize(d)['teams'])==9
d['teams'][0].update(score=99,method='editorial',private_note="PRIVATE NOTE NEVER PUBLISH")
out=p.install(s,d)
assert 'PRIVATE NOTE NEVER PUBLISH' not in out
assert '"'+d['teams'][0]['id']+'":99' in out
assert '99/100' not in out or 'Editorial' in out
assert p.install(out,d)==out
print('Public editorial feed, archive, and projection installation passed')
