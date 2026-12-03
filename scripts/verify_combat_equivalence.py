"""Compare public results from two checkouts, using the same scenario generator.

Run once with --root pointing at the original checkout and --save baseline.json,
then with --root pointing at the candidate and --compare baseline.json.
Only scenario inputs and output digests are written. JSON order is significant.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False).encode()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--save", type=Path)
    action.add_argument("--compare", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.root.resolve()))
    from rouge.engine.damage import calculate_damage
    from rouge.engine.reporting import format_report
    from scripts.capture_phase_baseline_036 import scenarios

    rows = []
    for scenario in scenarios():
        result = calculate_damage(scenario)
        rows.append(
            {
                "scenario": scenario,
                "result": digest(result),
                "sections": digest(result["report"]["sections"]),
                "player": digest(format_report(result)),
                "technical": digest(format_report(result, technical=True)),
            }
        )
    if args.save:
        args.save.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf8")
    else:
        baseline = json.loads(args.compare.read_text(encoding="utf8"))
        if len(rows) != len(baseline):
            raise SystemExit(f"Scenario count changed: {len(baseline)} -> {len(rows)}")
        for index, (before, after) in enumerate(zip(baseline, rows), 1):
            if before != after:
                changed = [key for key in after if after[key] != before[key]]
                raise SystemExit(f"Case {index} {after['scenario']}: changed {changed}")
    print(f"{len(rows)} cases, digest {digest(rows)}")


if __name__ == "__main__":
    main()
