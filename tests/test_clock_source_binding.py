"""Each generation must match independently, even when the other still verifies."""

import json
import shutil

import pytest

from rouge.core.resources import PROJECT
from rouge.data_ref.clock_sources import verified_clock_source


@pytest.mark.parametrize(("timer", "manifest"), [
    ("regeneration_clock.py", "regeneration-clock-source.json"),
    ("sp_recovery_clock.py", "sp-recovery-clock-source.json"),
])
def test_changed_clock_source_rejects_binding(tmp_path, timer, manifest):
    evidence = json.loads((PROJECT / "rouge/data" / manifest).read_text(encoding="utf8"))
    artifacts = evidence["source_artifacts_sha256"]
    paths = {"rouge/data_ref/" + timer}
    for name in artifacts:
        if name in ("rouge/mechanist_explosion_math.py", "rouge/regeneration_clock.py"):
            filename = name.split("/")[-1]
            paths.add("research/knowledge-source-originals/" + filename + ".txt")
            paths.add("rouge/data_ref/" + filename)
        else:
            paths.add(name)
    for name in paths:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PROJECT / name, target)
    assert verified_clock_source(tmp_path, timer, artifacts)
    for name in paths:
        target = tmp_path / name
        original = target.read_bytes()
        target.write_bytes(original + b" ")
        assert not verified_clock_source(tmp_path, timer, artifacts), name
        target.write_bytes(original)
