"""Ordinary startup can record observations without constructing the full workspace."""
import sys
import time
from unittest.mock import patch

import pytest

if sys.platform != "win32":
    pytest.skip("Windows desktop", allow_module_level=True)

from PySide6.QtWidgets import QApplication
from rouge import app


@pytest.fixture
def desktop(tmp_path, monkeypatch):
    qt = QApplication.instance() or QApplication([])
    for key, name in (("ROOT", "."), ("RUN_STATE", "run.json"),
                      ("OPERATOR_STATE", "operators.json"), ("SETTINGS", "settings.json")):
        monkeypatch.setattr(app, key, tmp_path / name)
    monkeypatch.setattr(app, "list_game_windows", lambda: [])
    return qt


def test_sample_before_opening_workspace(desktop):
    window = app.MainWindow(lazy=True)
    try:
        assert window.centralWidget() is window.workspace is None
        assert window._inventory is window._notes is None
        assert window.vision.connection is None
        observed = dict(captured_at=time.time(), page="exploration", nodes=[])
        window.sample_received((None, observed))
        assert window.observation == observed
        assert window.workspace is None
        window.ensure_workspace()
        original = window.workspace
        window.ensure_workspace()
        assert window.workspace is original is window.centralWidget()
        assert "exploration" in window.observed_text.toPlainText()
        assert not window.auto.isChecked()
    finally:
        window.close()


def test_unsaved_note_still_blocks_exit_without_workspace(desktop):
    window = app.MainWindow(lazy=True)
    editor = window.player_notes
    editor.autosave.setChecked(False)
    editor.dirty = True
    with patch.object(window, "show_compact"), patch.object(window, "compact_window") as dock:
        assert not window.close()
        dock.open_saved_note.assert_called_once_with(editor.content)
        assert not window.closing and window.workspace is None
    editor.dirty = False
    assert window.close()


def test_diagnostic_constructs_and_records_layout(desktop):
    from rouge.ui.diagnostic_workspace import DiagnosticWorkspace
    with patch("rouge.ui.diagnostic_workspace.record_layout") as record:
        window = app.MainWindow(lazy=True, diagnostic_layout=True)
        try:
            assert isinstance(window.centralWidget(), DiagnosticWorkspace)
            window.show()
            assert [c.args[1] for c in record.call_args_list] == ["constructed", "show"]
        finally:
            window.close()


def test_light_pages_share_a_late_window(desktop):
    window = app.MainWindow(lazy=True)
    try:
        window.show_compact()
        dock = window.compact_window
        desktop.processEvents()
        assert dock._reference_window is None
        assert not dock.settings_scroll.isVisible()
        assert not dock.overview_content.isVisible()
        for page, content in (("overview_popup", dock.overview_content),
                              ("settings_popup", dock.settings_scroll)):
            assert dock.present(getattr(dock, page))
            desktop.processEvents()
            assert content.isVisible() and content.window() is dock.reference_window
            assert dock.reference_window.web_host is None
        assert window.workspace is None
    finally:
        window.close()


def test_replay_and_inventory_before_full_workspace(desktop):
    window = app.MainWindow(lazy=True)
    try:
        window.show_compact()
        dock = window.compact_window
        assert dock.open_replay()
        assert dock.open_inventory()
        assert dock.inventory_popup.panel is dock.inventory_reader
        assert window._inventory is None and window.workspace is None
        assert dock.open_operators()
        workspace = window.workspace
        assert workspace is not None
        assert dock.open_chat()
        assert window.workspace is workspace
        assert workspace.currentWidget() is window.chat_page
    finally:
        window.close()
