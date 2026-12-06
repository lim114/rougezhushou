import pytest

from rouge.data_ref.current_battle_reference import stage_reference
from rouge.engine.hidden_enemies import match_hidden


@pytest.mark.parametrize(("stage_id", "base"), [
    ("ro6_n_1_1", 15), ("ro6_e_2_5", 28), ("ro6_n_3_1", 38),
    ("ro6_e_4_3", 25), ("ro6_n_5_4", 24), ("ro6_e_6_1", 76),
])
def test_verified_floor_notifies_only_above_ordinary_bounds(stage_id, base):
    stage = stage_reference(stage_id)
    assert match_hidden(stage, 0, base) is None
    result = match_hidden(stage, 0, base + 1)
    assert result["base"] == base
    assert result["unique"] is False
    assert "恶笼草" in {enemy["name"] for enemy in result["enemies"]}


def test_hounds_and_rare_group_can_explain_same_count():
    stage = stage_reference("ro6_n_2_3")
    result = match_hidden(stage, 0, 29)
    assert {enemy["name"] for enemy in result["enemies"]} == {
        "鸭爵", "高普尼克", "流泪小子", "圆仔", "恶笼草", "猎犬proto",
    }
    assert match_hidden(stage, 0, 28) is None


@pytest.mark.parametrize(("stage_id", "total"), [
    ("ro6_n_2_1", 84), ("ro6_n_2_2", 34), ("ro6_n_3_5", 35),
    ("ro6_n_4_7", 37), ("ro6_n_5_1", 31),
])
def test_unresolved_dynamic_or_disagreeing_base_stays_silent(stage_id, total):
    assert match_hidden(stage_reference(stage_id), 0, total) is None
