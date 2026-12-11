from unittest.mock import Mock, patch

from PySide6.QtWidgets import QApplication, QMessageBox

from rouge import app
from rouge.core import vision_protocol as protocol
from rouge.ui.player_session_controls import SessionControls


def test_session_controls_keep_workspace_lazy_and_archive(tmp_path, monkeypatch):
    gui = QApplication.instance() or QApplication([])
    for key, path in (("ROOT", tmp_path), ("RUN_STATE", tmp_path / "run.json"),
                      ("OPERATOR_STATE", tmp_path / "operators.json"), ("SETTINGS", tmp_path / "settings.json")):
        monkeypatch.setattr(app, key, path)
    target = dict(title="测试窗口", hwnd=123, pid=456, minimized=False)
    monkeypatch.setattr(app, "list_game_windows", lambda: [target])
    window = app.MainWindow(lazy=True)
    controls = SessionControls(window)
    try:
        old_id = window.run.state["id"]
        window.run.state["history"].append({"kind": "synthetic", "at": window.run.state["started_at"]})
        controls.scan()
        assert controls.windows.currentData() == target
        with patch.object(window.vision, 'bind') as bind:
            window.connect_game()
        bind.assert_called_once_with(target)
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Cancel):
            controls.confirm_new_run()
        assert window.run.state["id"] == old_id
        with patch.object(QMessageBox, "question", return_value=QMessageBox.StandardButton.Yes):
            controls.confirm_new_run()
        assert window.run.state["id"] != old_id
        from rouge.ui.player_history_store import RunHistoryStore

        records, issues = RunHistoryStore(tmp_path / "run-history").records()
        assert not issues
        assert [record["state"]["id"] for record in records] == [old_id]
        assert window.workspace is None
    finally:
        controls.close()
        window.close()
        gui.processEvents()


def test_hardware_switch_waits_for_worker_shutdown_and_falls_back(tmp_path, monkeypatch):
    gui = QApplication.instance() or QApplication([])
    for key, path in (("ROOT", tmp_path), ("RUN_STATE", tmp_path / "run.json"),
                      ("OPERATOR_STATE", tmp_path / "operators.json"), ("SETTINGS", tmp_path / "settings.json")):
        monkeypatch.setattr(app, key, path)
    monkeypatch.setattr(app, "list_game_windows", lambda: [])
    window = app.MainWindow(lazy=True)
    vision = window.vision
    try:
        vision.connection = Mock()
        vision.switch_backend("openvino-gpu")
        assert isinstance(vision.connection.outgoing.put.call_args.args[0], protocol.Shutdown)
        assert vision.backend_restart
        with patch.object(vision, 'start'):
            vision.disconnected("")
            gui.processEvents()
        assert not vision.backend_restart
        vision.connection = Mock()
        vision.accept(protocol.WorkerInitializationFailed("无兼容 GPU"))
        with patch.object(vision, 'start') as started:
            vision.disconnected("")
            gui.processEvents()
        started.assert_called_once()
        assert vision.backend == "openvino"
        assert "无兼容 GPU" in vision.backend_status
        assert window.vision_preferences.value("backend") == "openvino"
        assert window.workspace is None
    finally:
        window.close()
        gui.processEvents()
