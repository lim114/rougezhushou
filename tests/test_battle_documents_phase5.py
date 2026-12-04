"""Public event → stage → native grid and source-bound reader behavior."""
from copy import deepcopy
from unittest.mock import patch

import pytest
from PySide6.QtWidgets import QApplication, QWidget

from rouge.data_ref import current_battle_reference as stages
from rouge.ui.current_battle_view import CurrentBattlePanel
from rouge.ui.current_event_battles_view import CurrentEventBattlesPanel
from rouge.ui.current_map_position_view import CurrentMapPositionPanel
from rouge.ui.player_reference_window import ReferenceWindow, ToolPage
from rouge.ui.web_host.documents import DocumentPage


@pytest.fixture(scope="module")
def app():
    from rouge.ui.web_host import ensure_rouge_scheme_registered
    ensure_rouge_scheme_registered()
    return QApplication.instance() or QApplication([])


@pytest.fixture
def event(app):
    owner = QWidget()
    host = owner.reference_window = ReferenceWindow(owner)
    owner.present = host.present
    reader = CurrentEventBattlesPanel("黑诞", "choice_ro6_normal2_2")
    root = ToolPage("关联作战", reader, owner)
    root.panel = reader
    root.prepare = reader.refresh_reference
    assert host.present(root)
    assert reader.stages.currentData() is None
    assert not reader.open_battle()
    reader.stages.setCurrentIndex(1)
    assert reader.open_battle()
    stage = host.pages.currentWidget()
    assert stage.source_parent is root and stage.panel.stage_id == reader.stages.currentData()
    app.processEvents()
    yield host, root, stage
    host.close()
    owner.close()
    owner.deleteLater()
    app.processEvents()


def test_event_to_native_grid_and_back(event, app):
    host, root, stage = event
    reader = stage.panel
    assert isinstance(reader.overview.document, DocumentPage)
    assert reader.overview.document.allows("map")
    web = host.web_host.web_view
    assert reader.overview.activate("map")
    grid = host.pages.currentWidget()
    assert isinstance(grid.panel, CurrentMapPositionPanel)
    assert grid.panel.result["stage_id"] == reader.stage_id
    host.navigate(host.cursor - 1)
    app.processEvents()
    assert host.pages.currentWidget() is stage
    assert host.web_host.web_view is web
    assert host.web_host.bridge.route is reader.overview
    host.navigate(host.cursor - 1)
    assert host.pages.currentWidget() is root
    assert host.web_host.bridge.route is root.panel.reader


@pytest.mark.parametrize("missing", [True, False])
def test_broken_stage_with_open_grid_discards_both(event, missing):
    host, root, stage = event
    assert stage.panel.overview.activate("map")
    fresh = deepcopy(stage.panel.result)
    fresh["source_identity"] = {"changed": True}
    with patch.object(stages, "stage_reference", return_value=None if missing else fresh):
        assert not stage.panel.refresh_reference()
    assert host.pages.currentWidget() is root
    assert host.history == [root]
    assert not host.linked_pages
    assert stage.panel.overview.document is None


def test_enemy_cards_are_exact_and_refresh_retains_branch(app):
    panel = CurrentBattlePanel("ro6_b_7")
    try:
        source = panel.result
        assert panel.enemy_key is None and panel.action_key is None
        page = panel.overview.document
        image = page.sections[0].cards[0].image
        assert image.endswith("?sha256=" + source["image"]["sha256"])
        cards = [card for group in page.sections if group.key.startswith("tier-") for card in group.cards]
        assert {c.actions[0].key for c in cards} == {"enemy:" + e["key"] for e in source["enemies"]}
        for card in cards:
            assert panel.overview.activate(card.actions[0].key)
            assert panel.enemy_key == card.actions[0].key.removeprefix("enemy:")
            assert panel.tabs.currentIndex() == 1
            assert card.title in panel.enemy_player.document.sections[0].cards[0].text
        panel.enemy_player.reading = state = dict(query="机制", expanded=[], scroll=36)
        selected = panel.enemy_key
        assert panel.refresh_reference()
        assert panel.enemy_key == selected
        assert panel.enemy_player.reading == state
        assert panel.tabs.currentIndex() == 1
        assert not panel.overview.activate("enemy:missing")
        assert panel.enemy_key == selected
    finally:
        panel.close()


def enemy_cards(document):
    return {
        card.actions[0].key.removeprefix("enemy:"): card
        for group in document.sections if group.key.startswith("tier-")
        for card in group.cards
    }


@pytest.mark.parametrize("stage", ["ro6_n_2_6", "ro6_n_5_3", "ro6_e_5_3_dlc1"])
def test_each_variant_keeps_historical_source_and_complete_enemy_text(app, stage):
    from pathlib import Path
    from types import ModuleType
    from tests.archived_imports import compile_previous

    source = Path(__file__).resolve().parents[1] / "research/enemy-overview-review-20261031/before-current-battle-view.py"
    prior = ModuleType("rouge._before_enemy_overview_review")
    prior.__package__ = "rouge"
    exec(compile_previous(source.read_bytes(), str(source), "exec"), prior.__dict__)
    old = prior.CurrentBattlePanel(stage)
    panel = CurrentBattlePanel(stage)
    try:
        assert panel.result == old.result
        panel.details_toggle.setChecked(True)
        projected = enemy_cards(panel.overview.document)
        assert projected == enemy_cards(panel.enemy_overview.document)
        assert set(projected) == {row["key"] for row in panel.result["enemies"]}
        for row in panel.result["enemies"]:
            key = row["key"]
            old.enemy_choices.select_value(key)
            panel.enemy_choices.select_value(key)
            assert old.enemy_key == panel.enemy_key == key
            assert old.enemy_player.toPlainText() == panel.enemy_player.document.sections[0].cards[0].text
            card = projected[key]
            assert card.title == row["name"]
            assert ("\n".join(row["abilities"]) or row["description"] or "") in card.text
            assert bool(card.image) == (not panel._enemy_icons[key].isNull())
            if row["portrait"] and card.image:
                assert card.image.endswith("?sha256=" + row["portrait"]["sha256"])
            assert "关卡与难度修正分项" not in card.text
    finally:
        old.close()
        panel.close()


def test_same_name_distinct_actions_and_missing_picture(app):
    panel = CurrentBattlePanel("ro6_n_2_6")
    try:
        source = deepcopy(panel.result)
        original = source["enemies"][0]
        extra = dict(original, key="another-ref", reference_index=1000, portrait=None)
        source["enemies"].append(extra)
        with patch.object(stages, "stage_reference", return_value=source), patch(
            "rouge.data_ref.enemy_portrait_supplement.portrait", return_value=None
        ):
            assert panel.refresh_reference()
            cards = enemy_cards(panel.overview.document)
            assert cards[extra["key"]].title == cards[original["key"]].title
            assert not cards[extra["key"]].image
            action = cards[extra["key"]].actions[0]
            assert "1001" in action.label
            assert panel.overview.activate(action.key)
            assert panel.enemy_key == extra["key"]
    finally:
        panel.close()


def test_filter_scope_known_zero_fold_and_loss(app):
    panel = CurrentBattlePanel("ro6_b_5")
    try:
        enemy = panel.result["enemies"][0]
        panel.enemy_forecasts = {enemy["key"]: {
            "environment_component": dict(maxHp=100, atk=12, **{"def": 0}, magicResistance=0),
            "conditions_label": "公开布局夹具",
        }}
        with patch.object(stages, "picture_for_enemy", side_effect=AssertionError("re-read image")):
            panel._sync_enemy_grid()
        for reader in (panel.overview, panel.enemy_overview):
            card = enemy_cards(reader.document)[enemy["key"]]
            for token in ("生命 100", "攻击 12", "防御 0", "法抗 0", "完整面板待确认"):
                assert token in card.text
        for tier, label in stages.TIERS.items():
            if panel.enemy_choices.select_branch(label):
                assert set(enemy_cards(panel.overview.document)) == {
                    e["key"] for e in panel.result["enemies"] if e["tier"] == tier
                }
                assert enemy_cards(panel.overview.document) == enemy_cards(panel.enemy_overview.document)
        panel.enemy_search.setText("不存在的名字")
        assert not enemy_cards(panel.overview.document)
        panel.enemy_search.clear()
        panel.enemy_forecasts = {}
        panel._sync_enemy_grid()
        assert all("关卡与难度修正分项" not in c.text for c in enemy_cards(panel.overview.document).values())
        panel.overview.reading.update(expanded=["stage"], scroll=27)
        panel.enemy_overview.reading.update(expanded=[], scroll=11)
        assert panel.refresh_reference()
        assert panel.overview.reading["expanded"] == ["stage"]
        assert panel.enemy_overview.reading["expanded"] == []
        assert (panel.overview.reading["scroll"], panel.enemy_overview.reading["scroll"]) == (27, 11)
        with patch.object(stages, "stage_reference", return_value=None):
            assert not panel.refresh_reference()
        assert panel.overview.document is panel.enemy_overview.document is None
        assert panel.refresh_reference()
        assert panel.enemy_key is None
        assert "map" in panel.overview.reading["expanded"]
        assert panel.overview.reading["scroll"] == 0
    finally:
        panel.close()


def test_real_map_image_enemy_button_fold_and_reflow(event, app):
    from tests.test_web_reference_host import js, wait
    host, _, stage = event
    panel = stage.panel
    page = host.web_host.local_page
    map_box = 'document.querySelector("#battle-map")'
    wait(app, lambda: js(app, page, map_box + "?.open"))
    js(app, page, "Array.from(document.querySelectorAll('#battle-map button')).find(b => b.textContent === '查看关卡原图').click()")
    image = "document.querySelector('dialog[open] img')"
    wait(app, lambda: js(app, page, image + "?.naturalWidth > 0"))
    assert js(app, page, image + ".src").endswith(panel.overview.document.sections[0].cards[0].image)
    js(app, page, "document.querySelector('dialog button').click()")
    js(app, page, map_box + ".open = false")
    wait(app, lambda: panel.overview.reading.get("local", {}).get("open", {}).get("battle-map") is False)
    assert panel.refresh_reference()
    assert js(app, page, map_box + ".open") is False
    js(app, page, map_box + ".open = true")
    target = panel.result["enemies"][0]
    selector = f'document.querySelector("#battle-enemy-{target["key"]} button")'
    for width in (920, 640, 920):
        host.resize(width, 640)
        app.processEvents()
        assert target["name"] in js(app, page, selector + ".textContent")
        assert js(app, page, "document.documentElement.scrollWidth <= window.innerWidth")
    js(app, page, selector + ".focus()")
    assert panel.enemy_key is None
    js(app, page, "document.activeElement.click()")
    assert js(app, page, selector + ".getAttribute('aria-expanded')") == "true"
    assert target["name"] in js(app, page, selector + ".closest('tr').nextElementSibling.textContent")
    assert panel.tabs.currentIndex() == 0
    assert host.web_host.bridge.route is panel.overview
