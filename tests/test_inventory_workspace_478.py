import sys

import pytest

if sys.platform != 'win32':
    pytest.skip('Windows player window', allow_module_level=True)

from PySide6.QtWidgets import QApplication
from rouge import app
from rouge.ui.web_host import ensure_rouge_scheme_registered
from rouge.ui.web_host.panel import WebPanel
from tests.acceptance.player_feature_478_inventory_acceptance import check


def test_inventory_workspace(tmp_path, monkeypatch):
    ensure_rouge_scheme_registered()
    gui = QApplication.instance() or QApplication([])
    monkeypatch.setattr(WebPanel, 'showEvent', lambda self, event: None)
    for key, name in (('ROOT', '.'), ('RUN_STATE', 'run.json'),
                      ('OPERATOR_STATE', 'operators.json'), ('SETTINGS', 'settings.json')):
        monkeypatch.setattr(app, key, tmp_path / name)
    monkeypatch.setattr(app, 'list_game_windows', lambda: [])
    window = app.MainWindow(lazy=True)
    def require(value, label):
        assert value, label
    try:
        check(window, gui, require)
    finally:
        window.close()


def test_parts_subtotal_uses_only_estimates_for_confirmed_members():
    from rouge.ui.player_parts import box_status

    state = {'resources': {'parts_count': {'value': 6}, 'valuation': {'value': 93}}}
    assert '具体成员未读，总估价待确认' in box_status(state)
    text = box_status(state, confirmed_member_estimates=(4, None, 4, 0))
    assert '已确认小计 8（3/4件估价已读）' in text
    assert '总估价待确认' in text and '93' not in text
    assert '总估价 12' in box_status(state, confirmed_member_estimates=(2,)*6)
