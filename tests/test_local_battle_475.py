"""Exercise the shipped battle reader through the local scheme and native host."""
from copy import deepcopy
from time import monotonic
from unittest.mock import patch
from urllib.parse import unquote, urlsplit
import json

import pytest
from PySide6.QtTest import QTest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QWidget

from rouge.data_ref import current_battle_reference as battle
from rouge.data_ref.tomimi_reference import target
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
def surface(request):
    ensure_rouge_scheme_registered()
    app = QApplication.instance() or QApplication([])
    owner = QWidget()
    host = owner.reference_window = ReferenceWindow(owner)
    owner.present = host.present
    stage_id = getattr(request, "param", "ro6_n_1_3")
    page = make_reader("battle", {"id": stage_id}, owner, page_owner=owner)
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


def test_ember_trail_reference_covers_exact_configurations():
    stages = battle.packet()["version"]["current"]["details"]["stages"]
    unavailable = {key for key, stage in stages.items()
                   if target({"id": key, "stage": stage}) is None}
    matched = {}
    for key, stage in stages.items():
        link = battle.prts_ember_trail({"id": key, "stage": stage})
        if link:
            matched[key] = link
    assert len(matched) == 50
    assert set(matched) == unavailable
    assert len(set(matched.values())) == 50
    for stage_id, mode in [("ro6_n_3_1_dlc1", "普通"), ("ro6_e_3_1_dlc1", "紧急作战")]:
        url = urlsplit(matched[stage_id])
        assert (url.scheme, url.netloc, url.query) == ("https", "prts.wiki", "")
        assert unquote(url.path) == "/w/ISW-NO_预算否决(熄日余径)"
        assert unquote(url.fragment) == mode


@pytest.mark.parametrize("surface", ["ro6_n_3_1_dlc1"], indirect=True)
def test_ember_trail_reader_applies_local_grade_and_keeps_held_items_separate(surface):
    app, host, page = surface
    state = {
        "config": {"difficulty": {"value": 5}, "zone": {"id": "zone_1"},
                   "squad": {"id": "rogue_6_band_1"}},
        "relics": {"rogue_6_start_4": {"held": True}, "rogue_6_start_1": {"held": False}},
    }
    prior = deepcopy(state)
    panel = page.panel
    panel.set_run_context(state)
    assert js(app, host, """document.querySelector('.battle-links')?.textContent
      .includes('PRTS · 熄日余径')""", require_truthy=True)
    footer = "document.querySelector('footer')?.textContent"
    assert js(app, host, footer + ".includes('采用本局已读保密等级 5')", require_truthy=True)
    assert js(app, host, "document.querySelectorAll('footer figure').length") == 1
    js(app, host, """(() => {
      const grade = document.querySelector('#battle-grade');
      grade.value = '16'; grade.dispatchEvent(new Event('change')); return true;
    })()""")
    assert js(app, host, footer + ".includes('采用模拟保密等级 16')", require_truthy=True)
    assert js(app, host, footer + ".includes('本局记录') && " + footer + ".includes('保密等级 5')")
    with patch("PySide6.QtGui.QDesktopServices.openUrl", return_value=True) as opened:
        assert panel.open_prts()
        url, = opened.call_args.args
        assert url.query() == ""
        assert url.fragment() == "普通"
        assert url.path() == "/w/ISW-NO_预算否决(熄日余径)"
    assert state == prior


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


def test_enemy_relic_toggle_only_changes_the_local_preview(surface, tmp_path):
    from rouge.storage.run_state import RunState

    app, host, page = surface
    run = RunState(tmp_path / "run.json")
    run.state["config"] = {"difficulty": {"value": 5}, "zone": {"id": "zone_1"}}
    run.state["relics"] = {
        "rogue_6_relic_legacy_88": {"held": True},
        "rogue_6_relic_fight_25": {"held": True},
        "rogue_6_relic_legacy_84": {"held": False},
    }
    original = deepcopy(run.state)
    file_before = run.file.read_bytes() if run.file.exists() else None
    panel = page.panel
    panel.set_run_context(run.state)
    assert js(app, host, "document.querySelector('#battle-enemy-relics')?.checked", require_truthy=True)
    forecast = panel.overview.document.payload
    assert [item["id"] for item in forecast["applied_relics"]] == ["rogue_6_relic_legacy_88"]
    assert forecast["applied_relics"][0]["attributes"] == ["生命"]
    assert [item["id"] for item in forecast["other_relics"]] == ["rogue_6_relic_fight_25"]
    # Click the rendered control through the Qt window, at its default size.
    hit = """(() => {
        const input = document.querySelector('#battle-enemy-relics');
        if (!input) return '';
        const box = input.getBoundingClientRect();
        const x = Math.floor(box.x + box.width / 2), y = Math.floor(box.y + box.height / 2);
        return document.elementFromPoint(x, y) === input ? JSON.stringify([x, y]) : '';
    })()"""
    view = host.web_host.web_view
    x, y = json.loads(js(app, host, hit, require_truthy=True))
    QTest.mouseClick(view.focusProxy(), Qt.MouseButton.LeftButton, pos=QPoint(x, y))
    assert js(app, host, "document.querySelector('footer')?.textContent.includes('难度基准对照')",
              require_truthy=True)
    base = panel.overview.document.payload
    assert not base["applied_relics"]
    assert any(before["stats"] != after["stats"] for before, after in zip(forecast["enemies"], base["enemies"]))
    x, y = json.loads(js(app, host, hit, require_truthy=True))
    QTest.mouseClick(view.focusProxy(), Qt.MouseButton.LeftButton, pos=QPoint(x, y))
    assert js(app, host, "document.querySelector('footer')?.textContent.includes('作用于我方')",
              require_truthy=True)
    assert panel.overview.document.payload["applied_relics"] == forecast["applied_relics"]
    assert run.state == original
    assert (run.file.read_bytes() if run.file.exists() else None) == file_before
