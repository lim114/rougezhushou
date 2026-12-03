
from rouge.core.resources import PACKAGE as PACKAGE_ROOT_DIR
from pathlib import Path
import hashlib

def model_signature():
    """Fingerprint installed public calculation code/data, never private files."""
    root = PACKAGE_ROOT_DIR; digest = hashlib.sha256()
    paths = sorted([*root.rglob('*.py'), *(root/'data').rglob('*.json')])
    for path in paths:
        digest.update(path.relative_to(root).as_posix().encode('utf-8'))
        digest.update(b'\0'); digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()
