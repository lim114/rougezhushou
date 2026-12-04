import sys
from types import SimpleNamespace
from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from PySide6.QtCore import QRect, Qt
from PySide6.QtWidgets import QApplication, QPushButton, QWidget

from rouge.vision.battle_counter import bind_battle, read_counter
from rouge.ui.hidden_notice import HiddenNotice
from rouge.ui.web_host import ensure_rouge_scheme_registered

ensure_rouge_scheme_registered()


def band():
    image = np.zeros((1200, 2048, 3), np.uint8)
    cv2.circle(image, (840, 42), 30, (0, 128, 255), 2)
    image[21:63, 1074:1118] = (255, 173, 0)
    image[22:62, 1084:1108] = 255
    cv2.putText(image, "6/16", (903, 52), 0, 0.85, (255, 255, 255), 2)
    return image


@pytest.mark.parametrize(
    "text,confidence",
    [("17/16", 0.99), ("0/0", 1.0), ("1/16", 0.89), ("6/?", 0.99), ("6/16 7/16", 1.0)],
)
def test_unread(text, confidence):
    assert read_counter(band(), lambda *a, **k: ([[text, confidence]], None)) is None


def test_requires_two_anchors_and_unique_counter():
    engine = Mock(return_value=([["0/16", 0.98]], None))
    image = band()
    assert read_counter(image, engine)["killed"] == 0
    assert read_counter(cv2.resize(image, (1536, 900)), engine)["total"] == 16
    image[:, 1060:] = 0
    assert read_counter(image, engine) is None
    assert read_counter(np.zeros_like(image), engine) is None
    assert engine.call_count == 2
    assert (
        read_counter(band(), lambda *a, **k: ([["1/16", 1], ["2/16", 1]], None)) is None
    )


def test_same_run_and_window_only():
    frame = dict(run_id="one", target=dict(hwnd=8, pid=4))
    obs = dict(
        page="node_detail",
        stage=dict(name="猎犬病原"),
        captured_at=11,
        _sampling=dict(epoch=1, generation=2),
    )
    assert bind_battle(None, obs, frame) is None
    detail = bind_battle(None, dict(obs, battle_stage_id="ro6_n_1_1"), frame)
    battle = dict(obs, page="battle")
    bind_battle(detail, battle, frame)
    assert battle["battle_detail"]["sid"] == "ro6_n_1_1"
    assert bind_battle(detail, dict(obs, page="exploration"), frame) is None
    assert bind_battle(detail, obs, frame) is None
    assert bind_battle(detail, battle, dict(frame, run_id="next")) is None
    assert bind_battle(detail, battle, dict(frame, target=dict(hwnd=9, pid=4))) is None


def test_notice_lifetime_focus_and_dedup(tmp_path, monkeypatch):
    gui = QApplication.instance() or QApplication([])
    bar = QWidget()
    bar.enemy_strip = QWidget(bar)
    bar.hidden_windows = None
    rect = gui.primaryScreen().availableGeometry()
    bar.game_binding = SimpleNamespace(
        enabled=True,
        snapshot=dict(
            active=True,
            key=(8, 4),
            logical_client=QRect(rect),
            screen=gui.primaryScreen(),
        ),
    )
    detail = dict(
        source=["one", 8, 4, 1, 2], entered=11, sid="ro6_n_1_1", title="猎犬病原"
    )
    obs = dict(
        page="battle",
        battle_detail=detail,
        captured_at=20,
        battle_counter=dict(killed=0, total=16),
    )
    bar.owner = SimpleNamespace(
        observation=obs, run=SimpleNamespace(state=dict(id="one", started_at=10))
    )
    monkeypatch.setattr(
        "rouge.ui.hidden_notice.time", SimpleNamespace(time=lambda: 20.5)
    )
    card = HiddenNotice(bar)
    bar.show()
    gui.processEvents()
    if sys.platform == "win32" and gui.platformName() == "windows":
        import win32gui

        before = win32gui.GetForegroundWindow()
    card.refresh()
    gui.processEvents()
    assert card.isVisible() and card.faces.count() == 5
    assert "是否计入总数待确认" in card.basis.text()
    assert "待确认" in card.title.text()
    assert card.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert card.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    if sys.platform == "win32" and gui.platformName() == "windows":
        assert before == win32gui.GetForegroundWindow()
    assert card.grab().save(str(tmp_path / "notice.png"))
    card.findChild(QPushButton).click()
    obs["battle_counter"]["killed"] = 3
    card.refresh()
    assert not card.isVisible()
    detail["entered"] += 1
    card.refresh()
    assert card.isVisible()
    obs["captured_at"] = 18
    card.refresh()
    assert not card.isVisible()
    obs["captured_at"] = 20
    detail["entered"] += 1
    card.refresh()
    assert card.isVisible()
    bar.owner.run.state["id"] = "next"
    card.refresh()
    assert not card.isVisible()
    bar.close()


def test_portrait_opens_exact_enemy_in_shared_window(monkeypatch):
    from rouge.ui.player_compact import CompactAssistant

    gui = QApplication.instance() or QApplication([])
    owner = QWidget()
    owner.run = SimpleNamespace(state=dict(id="one", started_at=10))
    owner.player_notes = owner.public_archive = owner.public_statistics = None
    owner.closing = False
    owner.map_overlay_reference = owner.session_recorder = None
    owner.observation = dict(
        page="battle",
        captured_at=20,
        battle_counter=dict(killed=2, total=19),
        battle_detail=dict(
            source=["one", 8, 4, 1, 2], entered=11, sid="ro6_n_1_4", title="灌水贤者"
        ),
    )
    monkeypatch.setattr(
        "rouge.ui.hidden_notice.time", SimpleNamespace(time=lambda: 20.5)
    )
    bar = CompactAssistant(owner)
    bar.game_binding.timer.stop()
    bar.show()
    screen = gui.primaryScreen()
    bar.game_binding.snapshot = dict(
        active=True,
        key=(8, 4),
        logical_client=screen.availableGeometry(),
        screen=screen,
        physical_client=(0, 0, 1280, 720),
    )
    card = bar.hidden_notice
    card.refresh()
    assert card.isVisible() and "16–18" in card.basis.text()
    assert not card.frameGeometry().intersects(bar.frameGeometry())
    host = bar.reference_window
    card.faces.itemAt(0).widget().click()
    gui.processEvents()
    panel = host.pages.currentWidget().panel
    assert panel.stage_id == "ro6_n_1_4"
    assert panel.enemy_key is not None
    assert host.isVisible() and not card.isVisible()
    owner.closing = True
    host.close()
    bar.close()
    owner.deleteLater()
