from rouge.data_ref.current_battle_reference import stage_reference
from rouge.engine.hidden_enemies import match_hidden


def test_multiple_extra_sources_and_one_hound_group():
    stage = stage_reference("ro6_n_3_1")
    assert match_hidden(stage, 0, 38) is None
    assert match_hidden(stage, 0, 40)["combinations"] == [(0, 2, 0), (1, 0, 1)]
    assert match_hidden(stage, 0, 41)["combinations"] == [(0, 2, 1), (1, 2, 0)]
    result = match_hidden(stage, 0, 44)
    assert result["combinations"] == [(1, 4, 1)]
    assert len(result["enemies"]) == 6
    assert not result["unique"]
    assert match_hidden(stage, 0, 45) is None


def test_unreachable_gap_does_not_use_an_interval_or_add_two_hound_groups():
    stage = stage_reference("ro6_n_5_7")
    assert match_hidden(stage, 0, 40) is None
    result = match_hidden(stage, 0, 42)
    assert result["combinations"] == [(0, 9, 0)]
    assert [enemy["name"] for enemy in result["enemies"]] == ["猎犬proto"]
    assert match_hidden(stage, 0, 33 + 9 + 18) is None
