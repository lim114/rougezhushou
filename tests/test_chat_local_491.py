from unittest.mock import Mock
from time import monotonic, sleep

from tests.test_chat_capsule_479 import app, dock


def test_local_reply_and_reference_do_not_use_provider_or_workspace(dock, monkeypatch):
    gui, owner, bar = dock
    owner.workspace = None
    capsule = bar.chat_capsule
    provider = Mock(side_effect=AssertionError('local query called provider'))
    monkeypatch.setattr(capsule, 'provider', provider)
    opened = Mock()
    monkeypatch.setattr(bar, 'open_replay', opened)
    capsule.input.setText('本局摘要')
    capsule.submit()
    deadline = monotonic() + 5
    while capsule.cancellation is not None and monotonic() < deadline:
        gui.processEvents()
        sleep(.01)
    assert capsule.cancellation is None
    assert capsule.status.text() == '本地速查 · 本局摘要'
    assert '保密等级 3' in capsule.answer.toPlainText()
    assert capsule.open_reference.isEnabled()
    capsule.open_reference.click()
    opened.assert_called_once_with()
    provider.assert_not_called()
    assert owner.workspace is None
    assert capsule.history == []
