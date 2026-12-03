
import json
from hashlib import sha256

def same_choice_json(expected, value):
    if type(expected) is not type(value):
        return False
    if type(value) is dict:
        return expected.keys() == value.keys() and all(
            type(key) is str and same_choice_json(expected[key], value[key]) for key in value)
    if type(value) is list:
        return len(expected) == len(value) and all(same_choice_json(a, b) for a, b in zip(expected, value))
    return expected == value


def choice_document_files(root, manifest_name, manifest_hash, names):
    """Verify every pinned document before returning the requested files."""
    root = root.resolve()
    manifest_bytes = (root / manifest_name).read_bytes()
    if sha256(manifest_bytes).hexdigest() != manifest_hash:
        return None
    manifest = json.loads(manifest_bytes)
    selected = {}
    for relative, expected in manifest['files'].items():
        path = root / relative
        if not path.resolve().is_relative_to(root) or not path.is_file():
            return None
        raw = path.read_bytes()
        if len(raw) != expected['bytes'] or sha256(raw).hexdigest() != expected['sha256']:
            return None
        if relative in names:
            selected[relative] = raw
    return selected if len(selected) == len(names) else None
