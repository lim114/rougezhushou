from copy import deepcopy

from rouge.data_ref.current_battle_reference import stage_reference
from rouge.storage.run_state import RunState
from rouge.ui.dps_calculation import DpsCalculation, DpsInputs


def test_dps_reuses_silverash_shield_and_cycle_reference(tmp_path):
    run = RunState(tmp_path / "run.json")
    run.state["operators"]["silverash"] = {
        "scope": "run", "present": True,
        "fields": {"elite": 2, "level": 90, "selected_skill": 1, "trust": 100, "potential": 1},
        "skill_ranks": {"1": 10},
    }
    before = deepcopy(run.state)
    page = DpsCalculation(run, lambda _: {}).calculate(DpsInputs(operator="silverash"))
    assert page["level"] == 90 and page["skill"] == 1 and page["rank"] == 10
    assert page["result"]["skill"]["total_healing"] == 0
    assert page["result"]["skill"]["total_damage"] == 0
    assert page["result"]["skill"]["initial_seconds"] == 6
    assert page["result"]["skill"]["cycle_seconds"] == 29
    assert run.state == before


def test_current_only_stage_target_uses_pinned_enemy_attributes(tmp_path):
    run = RunState(tmp_path / "run.json")
    calculator = DpsCalculation(run, lambda _: {})
    stage = stage_reference("ro6_e_3_4_dlc1")
    page = calculator.calculate(DpsInputs(operator="silverash", skill=1, enemy="0"), stage)
    assert page["stage"] == "ro6_e_3_4_dlc1"
    assert page["targets"][0]["name"] == "空值体 · 普通"
    section = next(row for row in page["result"]["sections"] if row["id"] == "enemy_environment")
    values = {row["key"]: row["value"] for row in section["metrics"]}
    # Current archive: 5000/320/100/20, with an urgent rune ×1.5 HP,
    # ×1.2 attack and ×1.2 defense. No difficulty grade has been read.
    assert values == {"maxHp": 7500, "atk": 384, "def": 120, "magicResistance": 20,
                      "damage_factor": 1}
    assert any("level_enemy_replace" in line for line in page["result"]["warnings"])


def test_archive_simulation_and_hydra_history_leave_run_record_intact(tmp_path):
    run = RunState(tmp_path / "run.json")
    run.state["operators"]["silverash"] = {
        "scope": "run", "present": True,
        "fields": {"elite": 2, "level": 90, "selected_skill": 3, "trust": 100, "potential": 4},
        "skill_ranks": {"3": 10},
    }
    run.state["config"]["squad"] = {"id": "rogue_6_band_6", "name": "矛头分队", "effect_verified": True}
    run.state["last_read"] = run.state["started_at"] + 2
    when = run.state["started_at"] + 1
    run.state["relics"]["rogue_6_start_4"] = {"held": False}
    run.state["history"] = [{"at": when, "kind": "relic_confirmed", "id": "rogue_6_start_4"}]
    before = deepcopy(run.state)
    calculator = DpsCalculation(run, lambda _: {})
    simulated = calculator.calculate(DpsInputs(operator="silverash", level=80, rank=7, window_seconds=5))
    restored = calculator.calculate(DpsInputs(operator="silverash", apply_run_settings=False, elapsed=15))
    assert (simulated["level"], simulated["rank"]) == (80, 7)
    assert simulated["result"]["specified_window"]
    assert (restored["level"], restored["rank"]) == (90, 10)
    assert restored["result"]["stats"]["hp"] == 2498
    assert restored["result"]["stats"]["defense"] == 582
    assert restored["result"]["skill"]["initial_seconds"] == 5
    assert any("襁褓九头蛇" in note for note in restored["result"]["warnings"])
    assert not restored["result"]["complete"]
    assert run.state == before
