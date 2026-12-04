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


def test_replay_and_inventory_before_full_workspace(desktop, monkeypatch):
    window = app.MainWindow(lazy=True)
    try:
        window.show_compact()
        dock = window.compact_window
        assert dock.open_replay()
        assert dock.open_inventory()
        assert dock.inventory_popup.panel is dock.inventory_reader
        assert window._inventory is None and window.workspace is None
        from rouge.ui.web_host.host import WebReferenceHost
        warmed = WebReferenceHost.shared(dock)
        assert window.workspace is None
        dock.tool_buttons[5].click()
        assert dock.reference_window.web_host is warmed
        assert dock.reference_window.pages.currentWidget() is dock.dps_popup
        assert dock.dps_popup.panel.document.interaction == "dps"
        assert window.workspace is None
        result = dock.dps_popup.panel.request("calculate", '{"operator":"silverash","skill":1}')
        assert result["result"]["skill"]["cycle_seconds"] == 29
        from rouge.data_ref.knowledge_store import store
        reader = dock.dps_popup.panel
        with monkeypatch.context() as change:
            change.setattr(type(store()), "refresh_reference", lambda self, *args, **kwargs: None)
            assert reader.request("calculate", '{"operator":"silverash"}') is None
            assert reader.document is None
        assert reader.refresh() and reader.document.interaction == "dps"
        assert window.workspace is None
        assert dock.open_chat()
        assert window.workspace.currentWidget() is window.chat_page
        workspace = window.workspace
        assert dock.open_full()
        assert window.workspace is workspace
        assert workspace.currentWidget() is window.chat_page
    finally:
        window.close()


def test_team_opens_same_dps_reader_on_selected_operator(desktop):
    window = app.MainWindow(lazy=True)
    try:
        window.run.state["operators"]["silverash"] = {
            "scope": "run", "present": True, "fields": {"elite": 2, "level": 80},
        }
        window.show_compact()
        dock = window.compact_window
        assert dock.open_team()
        team = dock.team_popup.panel
        team.lists[None].setCurrentRow(0)
        team.calculate.click()
        page = dock.reference_window.pages.currentWidget()
        assert page is dock.dps_popup
        assert page.panel.document.payload["selected_operator"] == "silverash"
        assert page.panel.request("calculate", '{"operator":"silverash"}')["level"] == 80
        assert window.workspace is None
    finally:
        window.close()


def test_offline_chat_state_before_workspace(desktop, monkeypatch):
    import json
    from PySide6.QtTest import QTest

    class FakeDesktopBackend:
        def __init__(self, folder, notify):
            self.notify = notify
            self.requests = []

        def publish(self, *, running=False, pending=False, output=''):
            self.notify(dict(threads=[dict(kind='chatgpt',id='fixture',title='隔离会话')],
                             states=dict(chat=dict(threadId='fixture',title='隔离会话',running=running,
                                                   pending=pending,progress='测试',output=output))))

        def exchange(self, text):
            self.requests.append(text)
            if len(self.requests)==1:
                self.publish(running=True)
                reply='<tool_call>{"name":"knowledge_search","arguments":{"query":"银灰"}}</tool_call>'
            else:
                reply='已查到公开资料'
            self.publish(output=reply)
            return reply

        def close(self):
            pass

    monkeypatch.setattr(app,'DesktopBackend',FakeDesktopBackend)
    window=app.MainWindow(lazy=True)
    try:
        window.show_compact()
        capsule=window.compact_window.chat_capsule
        capsule.exchange=window.desktop.exchange
        for flags in (dict(pending=True),dict(running=True)):
            window.desktop.publish(**flags)
            desktop.processEvents()
            capsule.input.setText('查询银灰')
            capsule.submit()
            assert not window.desktop.requests
        window.desktop.publish()
        desktop.processEvents()
        capsule.submit()
        deadline=time.monotonic()+8
        while capsule.cancellation is not None and time.monotonic()<deadline:
            QTest.qWait(10)
        assert len(window.desktop.requests)==2
        result=window.desktop.requests[1]
        assert json.loads(result.removeprefix('<tool_result>').removesuffix('</tool_result>'))['matches']
        assert capsule.answer.toPlainText()=='已查到公开资料'
        assert window.workspace is None
        window.ensure_workspace()
        assert window.desktop_threads.currentData()=='fixture'
        assert '已查到公开资料' in window.transcript.toPlainText()
    finally:
        window.close()
