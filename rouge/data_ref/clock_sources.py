"""Bind the original timer evidence and the relocated implementations together."""

from hashlib import sha256
from pathlib import Path

CURRENT = {
    "mechanist_explosion_math.py": "976c219252c4108d5ad246d3037c93fd835f76dff2bb47a7732a8c2755a5e32d",
    "regeneration_clock.py": "cafb8f3ff19578caaa5a27ba1f19cd8eb0b18e4ad1a63915a7ea7ea2bcea08bd",
    "sp_recovery_clock.py": "91af58be114d05e7d01c60862dfb2ac8f8a79b9ccad8bd7a3d78ce38d18149bf",
}


def verified_clock_source(root, timer, artifacts):
    current = root / "rouge/data_ref"
    if sha256((current / timer).read_bytes()).hexdigest() != CURRENT[timer]:
        return False
    for name, expected in artifacts.items():
        path = root / name
        if name in ("rouge/mechanist_explosion_math.py", "rouge/regeneration_clock.py"):
            filename = Path(name).name
            if sha256((current / filename).read_bytes()).hexdigest() != CURRENT[filename]:
                return False
            path = root / "research/knowledge-source-originals" / (filename + ".txt")
        if sha256(path.read_bytes()).hexdigest() != expected:
            return False
    return True
