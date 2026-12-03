"""Audit repository-local script references before or after Phase 6 archival.

Run from the repository with its project Python (msgspec is used for the
knowledge pack). Only tracked public paths and this audit script are read.
Prints a JSON receipt, or exits nonzero with --check if an archive still has
an active inbound reference or a historical candidate remains unarchived.
"""
import argparse
import ast
from collections import defaultdict, deque
from contextlib import closing
from fnmatch import fnmatchcase
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import subprocess

import msgspec

from build_knowledge_pack import source_pins

TOKEN = re.compile(r"[A-Za-z0-9_-]+")
ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = "scripts/archive/"
HISTORICAL = re.compile(r"_(?:[0-9]{3}(?:_epoch[0-9]+|_full[0-9]+)?|0_[0-9]{2})\.py$")
HISTORICAL_JSON = re.compile(r"(?:.*_VERIFICATION|TIMING_0\..*_VERIFICATION_ARCHIVE|RELIC_RECOGNITION_022_.*)\.json$")
ROOTS = {"pyproject.toml", "run.cmd", "README.md", "CLOUD_HANDOFF.md"}
RETIRED_ONE_OFF = {
    # Uses the old top-level guest providers and per-guest battle controls.
    "scripts/verify_guest_readers_review.py",
}
TEXT = {".py", ".json", ".toml", ".cmd", ".sh", ".ps1", ".yaml", ".yml", ".md"}
SCRIPT_PATH = re.compile(r"\bscripts/([^\s'\x22<>]+)")
# These functions hash the files enumerated at the time of the run. They do
# not assert that any particular script exists or execute the matches.
HASH_INVENTORIES = {
    ("scripts/player_ui_verification.py", "scripts/verify_player*py"),
    ("scripts/verify_full_available.py", "scripts/**/*.py"),
}

def tracked_paths():
    output = subprocess.check_output(["git", "ls-files", "-z", "--",
                                      "rouge", "tests", "scripts", "research",
                                      "verification/legacy-root", ".github", ":(top,glob)*.json", *sorted(ROOTS)],
                                     cwd=ROOT)
    return set(output.decode().split("\0")) - {""}


def original_script(path):
    return "scripts/" + path.removeprefix(ARCHIVE) if path.startswith(ARCHIVE) else path


def script_inventory(paths):
    return {original_script(path): path for path in sorted(paths)
            if path.startswith("scripts/") and Path(path).suffix in {".py", ".sh", ".cmd", ".ps1"}}


def folded_string(node):
    """Resolve the static parts of concatenation and f-strings."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(folded_string(value) for value in node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div)):
        separator = "/" if isinstance(node.op, ast.Div) else ""
        return folded_string(node.left) + separator + folded_string(node.right)
    return "*"


def scan_text(path, content, tokens, scripts, parse_failures, hash_inventories, unresolved):
    found = defaultdict(set)
    for number, line in enumerate(content.splitlines(), 1):
        # The archived spelling names the archived file, so it does not
        # establish a dependency on the original scripts/ path.
        if path == "README.md" or path == "CLOUD_HANDOFF.md":
            line = " ".join(match[0] for match in SCRIPT_PATH.finditer(line.replace("\\", "/"))
                            if not match[0].startswith(ARCHIVE))
        else:
            line = re.sub(r"scripts[/\\]+archive[/\\]+[\w./\\-]+", "", line)
        for token in TOKEN.findall(line):
            if token in tokens:
                found[tokens[token]].add(f"{path}:{number}")
    if not path.endswith(".py"):
        return found
    # Legacy scripts need not parse under current Python. Their plain text
    # references still participate; parse failures in live roots are visible.
    try:
        tree = ast.parse(content, filename=path)
    except SyntaxError:
        parse_failures.add(path)
        return found
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and node.args and isinstance(node.func, ast.Attribute):
            if node.func.attr in ("glob", "rglob", "iglob"):
                prefix = folded_string(node.func.value)
                pattern = folded_string(node.args[0])
                if "/scripts" in prefix:
                    pattern = "scripts/" + ("**/" if node.func.attr == "rglob" else "") + pattern
                if (path, pattern) in HASH_INVENTORIES:
                    hash_inventories.add(f"{path}:{node.lineno} ({pattern})")
                elif pattern.startswith("scripts/"):
                    for target in scripts:
                        # A top-level glob does not read archive/ descendants.
                        if fnmatchcase(target, pattern) and (
                            "**/" in pattern or target.count("/") == pattern.count("/")
                        ):
                            found[target].add(f"{path}:{node.lineno} (glob {pattern})")
        if isinstance(node, ast.JoinedStr) or (
            isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Div))
        ):
            pattern = folded_string(node).replace("scripts.", "scripts/").replace("\\", "/")
            if "/scripts/" in pattern:
                pattern = "scripts/" + pattern.split("/scripts/", 1)[1]
            if pattern.startswith("scripts/") and not pattern[len("scripts/"):].strip("*"):
                unresolved.add((path, node.lineno, ast.unparse(node)))
            elif pattern.startswith("scripts/"):
                for target in scripts:
                    if fnmatchcase(target, pattern) or fnmatchcase(target.removesuffix(".py"), pattern):
                        found[target].add(f"{path}:{node.lineno} (computed {pattern})")
    return found


def knowledge_pins(scripts):
    pins = defaultdict(set)
    digests = defaultdict(set)
    database = ROOT / "rouge/data/knowledge.sqlite"
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        for bundle, provenance in db.execute("SELECT bundle_id, provenance_msgpack FROM bundles"):
            for path, digest, _ in source_pins(msgspec.msgpack.decode(provenance)):
                if path in scripts:
                    pins[path].add(f"rouge/data/knowledge.sqlite:{bundle} (source_pins {digest})")
                    digests[path].add(digest)
    return pins, digests


def archive_audit(args):
    paths = tracked_paths() | {Path(__file__).relative_to(ROOT).as_posix()}
    scripts = script_inventory(paths)
    legacy_json = {Path(path).name for path in paths if (
        "/" not in path or path.startswith("verification/legacy-root/")
    ) and HISTORICAL_JSON.fullmatch(Path(path).name)}
    files = {name: (ROOT / path).read_text(encoding="utf-8-sig")
             for name, path in scripts.items() if path.endswith(".py")}
    candidates = {name for name, content in files.items()
                  if name.count("/") == 1 and (
                      name in RETIRED_ONE_OFF or HISTORICAL.search(name) or (
                          Path(name).stem.startswith(("verify_", "probe_", "finalize_"))
                          and any(target in legacy_json for target in re.findall(r"[\w.]+\.json", content))
                      )
                  )}
    retired_tests = set(args.retired_test)
    if retired_tests - paths:
        raise ValueError(f"Unknown test paths: {sorted(retired_tests - paths)}")
    roots = {name for name in scripts if name not in candidates}
    roots |= {path for path in paths - retired_tests if (
        (path.startswith(("rouge/", "tests/", ".github/")) and not path.startswith("tests/archive/"))
        or path in ROOTS or path == "scripts/knowledge_sources.json"
    ) and Path(path).suffix in TEXT}
    tokens = {Path(name).stem: name for name in scripts}
    parse_failures = set()
    hash_inventories = set()
    unresolved = set()

    reasons, digests = knowledge_pins(scripts)
    pin_mismatches = {path: sorted(expected) for path, expected in sorted(digests.items())
                      if expected != {sha256((ROOT / scripts[path]).read_bytes()).hexdigest()}}
    # Source manifests for special validators can sit outside the SQLite
    # bundle provenance. Follow each accessible research JSON named by live
    # sources, then follow its public JSON links to the source pins.
    research_json = {path for path in paths if path.startswith("research/") and path.endswith(".json")}
    research_pattern = re.compile(r"\bresearch/[\w./-]+\.json\b")
    seen = set()
    research_seen = set()
    audit_script = Path(__file__).relative_to(ROOT).as_posix()
    pending = deque(sorted((roots | set(reasons)) - {audit_script}))
    while pending:
        source = pending.popleft()
        if source in seen:
            continue
        seen.add(source)
        if source in scripts and scripts[source].startswith(ARCHIVE):
            continue
        actual = scripts.get(source, source)
        content = files.get(source)
        if content is None:
            content = (ROOT / actual).read_text(encoding="utf-8-sig")
        refs = scan_text(source, content, tokens, scripts, parse_failures, hash_inventories, unresolved)
        for manifest in sorted(set(research_pattern.findall(content)) & research_json - research_seen):
            research_seen.add(manifest)
            document = json.loads((ROOT / manifest).read_bytes())
            for target, digest, _ in source_pins(document):
                if target in scripts:
                    refs[target].add(f"{manifest} (source_pins {digest}; reached from {source})")
            pending.append(manifest)
        for target, locations in refs.items():
            if target != source:
                reasons[target].update(locations)
                pending.append(target)
    archived = {name for name, path in scripts.items() if path.startswith(ARCHIVE)}
    keep = roots & scripts.keys() | set(reasons)
    numbered = {name for name in candidates if HISTORICAL.search(name)}
    reviewed_dynamic = {
        ("scripts/build_stage_entry_configuration_296.py", "target / 'scripts' / Path(__file__).name"):
            "Copies the executing builder itself.",
        ("tests/test_knowledge_pack.py", "'scripts/' + builder"):
            "The local builders mapping gives the five manifest-pinned filenames.",
    }
    return {
        "script_inventory": len(scripts),
        "historical_candidates": len(candidates),
        "archived_count": len(archived),
        "archived_numbered_count": len(numbered & archived),
        "referenced_historical_count": len(candidates & reasons.keys()),
        "referenced_numbered_count": len(numbered & reasons.keys()),
        "archive_numbered_count": len(numbered - keep - archived),
        "knowledge_pinned_scripts": {path: sorted(digests[path]) for path in sorted(digests)},
        "knowledge_pin_mismatches": pin_mismatches,
        "scanned_live_sources": len(seen),
        "scanned_research_manifests": len(research_seen),
        "hash_only_inventories": sorted(hash_inventories),
        "reviewed_dynamic_paths": {f"{path}:{line}": reviewed_dynamic[path, expr]
                                   for path, line, expr in sorted(unresolved) if (path, expr) in reviewed_dynamic},
        "unresolved_dynamic_paths": [f"{path}:{line} ({expr})"
                                     for path, line, expr in sorted(unresolved)
                                     if (path, expr) not in reviewed_dynamic],
        "live_parse_failures": sorted(parse_failures & seen),
        "retired_tests_excluded": sorted(retired_tests),
        "archived": {name: scripts[name] for name in sorted(archived)},
        "archive_candidates": sorted(candidates - keep - archived),
        "unexpected_archives": sorted(archived - candidates),
        "archived_live_references": sorted(archived & set(reasons)),
        "retained_script_references": {k: sorted(reasons[k]) for k in sorted(reasons)},
        "retained_script_roots": sorted(roots & scripts.keys()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retired-test", action="append", default=[],
                        help="Tracked test planned for archival, repeatable in preview mode")
    parser.add_argument("--check", action="store_true", help="Fail on incomplete or unsafe archival")
    args = parser.parse_args()
    result = archive_audit(args)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(args.check and any(result[key] for key in (
        "archive_candidates", "unexpected_archives", "archived_live_references", "live_parse_failures",
        "knowledge_pin_mismatches", "unresolved_dynamic_paths",
    )))


if __name__ == "__main__":
    raise SystemExit(main())
