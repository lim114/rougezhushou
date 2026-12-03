"""Exercise retired calculations against their exact historical input trees."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from rouge.data_ref.knowledge_store import source_validation


def historical_subject(case, module, manifest, field, extra=()):
    case.enterClassContext(source_validation())
    target = Path(case.enterClassContext(TemporaryDirectory()))
    root = module.parents[1]
    members = json.loads((root / manifest).read_bytes())[field]
    for name in [*members, manifest, *extra, 'rouge/' + module.name]:
        original = root / name
        if name in ('rouge/catalog.py', 'rouge/skill_sp_increment_reference.py'):
            original = root / 'research/knowledge-source-originals' / (Path(name).name + '.txt')
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(original.read_bytes())
    return target / 'rouge' / module.name
