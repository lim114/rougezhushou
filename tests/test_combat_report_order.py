"""Section order observed on 8049a3b6a with the same two added relic effects."""

import pytest

from rouge.engine.damage import calculate_damage
from rouge.engine.reporting import build_report


@pytest.mark.parametrize(
    ("operator", "skill", "expected"),
    [
        (
            "silverash",
            1,
            "timing dp execution deployment_cost protection talents mechanics relic_protection "
            "panel_native_finalization calculation_context event_clock_streams_0 event_clock_recharge_streams_0",
        ),
        (
            "kaltsit",
            2,
            "timing execution skill_stats damage healing control ammo talents mechanics relic_protection "
            "relic_control panel_native_finalization output_breakdown_damage calculation_context "
            "event_clock_streams_0 event_clock_recharge_streams_0 output_domain_damage output_domain_healing",
        ),
    ],
)
def test_fee_protection_and_conditional_control_order(operator, skill, expected):
    scenario = dict(operator=operator, skill=skill, timing_mode="frames")
    result = calculate_damage(scenario)
    result["relic_features"].append(dict(kind="status_duration_delta", value=0.1))
    result["relic_protection"].append(dict(kind="shield_layers", value=1, name="测试", relic_id="test"))
    report = build_report(scenario, result)
    assert [section["id"] for section in report["sections"]] == expected.split()
