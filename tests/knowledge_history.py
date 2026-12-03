"""Exercise retired calculations against their exact historical input trees."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from rouge.data_ref.knowledge_store import source_validation


def historical_subject(case, module, manifest, field, extra=()):
    case.enterClassContext(source_validation())
    target = Path(case.enterClassContext(TemporaryDirectory()))
    root = module.parents[2]
    members = json.loads((root / manifest).read_bytes())[field]
    relative = module.relative_to(root)
    for name in [*members, manifest, *extra, relative]:
        original = root / name
        if name in members and name.startswith('rouge/') and name.endswith('.py'):
            original = root / 'research/knowledge-source-originals' / (Path(name).name + '.txt')
        destination = target / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(original.read_bytes())
    return target / relative
