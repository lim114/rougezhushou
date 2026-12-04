"""Exercise the shipped battle reader through the local scheme and native host."""
from copy import deepcopy
from time import monotonic
from unittest.mock import patch

import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from rouge.data_ref import current_battle_reference as battle
from rouge.engine.battle_timeline import timeline
from rouge.ui.player_map_reader import make_reader
from rouge.ui.player_reference_window import ReferenceWindow
from rouge.ui.web_host import ensure_rouge_scheme_registered


def test_compiled_checkpoint_and_conditional_branch_are_distinct():
    result = battle.stage_reference("ro6_n_1_3")
    preview = timeline(result)
    route = preview["routes"][10]
    assert [step["wait"] for step in route["steps"] if step["kind"] == "WAIT_FOR_SECONDS"] == [5, 5, 5, 5, 4]
    first_wait = next(step for step in route["steps"] if step["kind"] == "WAIT_FOR_SECONDS")
    assert first_wait["until"] - first_wait["at"] == pytest.approx(5)
    assert preview["groups"]["wave:1"] == "第 1 波"
    scripted = [row for row in preview["spawns"] if row["group"].startswith("branch:")]
    assert scripted
    assert all(row["route"] is None and row["candidate"] for row in scripted)


def test_conditional_wait_draws_no_placeholder_or_warp_segment():
    result = battle.stage_reference("ro6_n_1_3")
    level = result["level"]
    level["routes"] = [{
        "motionMode": "FLY", "startPosition": {"row": 0, "col": 0},
        "endPosition": {"row": 0, "col": 2},
        "checkpoints": [
            {"type": "WAIT_FOR_PLAY_TIME", "position": {"row": 0, "col": 1}, "time": 20},
            {"type": "DISAPPEAR", "position": {"row": 0, "col": 1}, "time": 0},
            {"type": "APPEAR_AT_POS", "position": {"row": 0, "col": 2}, "time": 0},
            {"type": "WAIT_CURRENT_WAVE_TIME", "position": {"row": 0, "col": 1}, "time": 12},
        ],
    }]
    route = timeline(result)["routes"][0]
    assert route["connect"] is False
    steps = {row["kind"]: row for row in route["steps"]}
    assert steps["WAIT_FOR_PLAY_TIME"]["cell"] == route["start"]
    assert steps["WAIT_FOR_PLAY_TIME"]["wait"] == 20
    assert steps["DISAPPEAR"]["cell"] is None
    assert steps["APPEAR_AT_POS"]["cell"] == route["end"]
    assert steps["WAIT_CURRENT_WAVE_TIME"]["wait"] == 12


@pytest.fixture
def surface():
    ensure_rouge_scheme_registered()
    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    host = owner.reference_window = ReferenceWindow(owner)
    owner.present = host.present
    page = make_reader("battle", {"id": "ro6_n_1_3"}, owner, page_owner=owner)
    page.prepare = page.panel.refresh_reference
    assert host.present(page)
    yield app, host, page
    host.close()
    if host.web_host is not None:
        host.web_host.shutdown()
    owner.close()
    owner.deleteLater()
    app.processEvents()


def js(app, host, code, *, require_truthy=False):
    end = monotonic() + 8
    while monotonic() < end:
        result = []
        host.web_host.local_page.runJavaScript(code, result.append)
        while not result and monotonic() < end:
            app.processEvents()
            QTest.qWait(5)
        if result and (result[0] or not require_truthy):
            return result[0]
        QTest.qWait(20)
    pytest.fail(f"Local reader did not render {code}")


def test_local_canvas_seek_and_exact_avatar_target_survive_environment_refresh(surface):
    app, host, page = surface
    panel = page.panel
    canvas = "document.querySelector('#battle-canvas')"
    assert js(app, host, canvas + "?.width > 0", require_truthy=True)
    assert js(app, host, "document.querySelector('#battle-group').value") == "wave:1"
    assert js(app, host, """
      (() => {
        const route = document.querySelector('#battle-route');
        route.value = '10'; route.dispatchEvent(new Event('change'));
        const time = document.querySelector('#battle-time');
        time.value = 1.4; time.dispatchEvent(new Event('input'));
        return document.querySelector('#battle-waiting').textContent;
      })()
    """).startswith("转译基底·α · 定点停留")
    assert panel.focus_enemy("5")
    assert js(app, host, "document.querySelector('#battle-enemy-5 button')?.getAttribute('aria-expanded') === 'true'",
              require_truthy=True)
    state = {"config": {"difficulty": {"value": 5}, "zone": {"id": "zone_1"},
                        "squad": {"id": "rogue_6_band_1"}},
             "relics": {"rogue_6_start_4": {"held": True}}}
    prior = deepcopy(state)
    panel.set_run_context(state)
    assert js(app, host, "document.querySelector('.battle-environment')?.textContent.includes('保密等级 5')",
              require_truthy=True)
    assert js(app, host, "document.querySelector('#battle-route').value") == "10"
    js(app, host, """(() => {
      const grade = document.querySelector('#battle-grade');
      grade.value = 2; grade.dispatchEvent(new Event('change')); return true;
    })()""")
    assert js(app, host, "document.querySelector('footer')?.textContent.includes('模拟保密等级 2')", require_truthy=True)
    assert state == prior
    assert panel.run_config["difficulty"] == {"value": 5}


def test_pair_and_native_grid_share_host_and_withdraw_invalid_stage(surface):
    app, host, page = surface
    web = host.web_host.web_view
    assert js(app, host, "Boolean(document.querySelector('#battle-pair'))", require_truthy=True)
    js(app, host, "document.querySelector('#battle-pair').click()")
    assert js(app, host, "document.querySelector('.battle-badges')?.textContent.includes('紧急作战')", require_truthy=True)
    emergency = host.pages.currentWidget()
    assert emergency.panel.stage_id == "ro6_e_1_3"
    assert host.web_host.web_view is web
    js(app, host, "document.querySelector('#battle-native-map').click()")
    assert host.pages.currentWidget().panel.stage_id == "ro6_e_1_3"
    host.navigate(host.cursor - 1)
    assert js(app, host, "Boolean(document.querySelector('#battle-pair'))", require_truthy=True)
    js(app, host, "document.querySelector('#battle-pair').click()")
    assert host.pages.currentWidget() is page
    with patch.object(battle, "stage_reference", return_value=None):
        assert page.panel.refresh_reference() is False
    assert js(app, host, "!document.querySelector('#battle-canvas')", require_truthy=True)
