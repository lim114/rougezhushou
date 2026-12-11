import json

from PySide6.QtWidgets import QApplication

from rouge.ui import player_chat_capsule, player_chat_settings


def test_connection_roundtrip_uses_only_the_local_file_and_windows_credentials(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    assert app is not None
    path = tmp_path / 'connection.json'
    vault = {}
    monkeypatch.setattr(player_chat_settings, 'save_key', vault.__setitem__)
    monkeypatch.setattr(player_chat_capsule, 'read_key', vault.__getitem__)
    form = player_chat_settings.ChatSettings(path)
    form.profile.setText('isolated-profile')
    form.address.setText('https://example.invalid/v1')
    form.protocol.setCurrentIndex(form.protocol.findData('responses'))
    form.model.setText('isolated-model')
    form.key.setText('synthetic-credential')
    assert form.save()
    config, key = player_chat_capsule.saved_provider(path)
    assert (config.model, config.protocol, key) == ('isolated-model', 'responses', 'synthetic-credential')
    assert set(json.loads(path.read_bytes())) == {'profile', 'base_url', 'model', 'protocol'}
    assert 'synthetic-credential' not in path.read_text(encoding='utf8')
    assert not form.key.text()

    reopened = player_chat_settings.ChatSettings(path)
    assert reopened.profile.text() == 'isolated-profile'
    assert reopened.model.text() == 'isolated-model'
    saved = path.read_bytes()
    reopened.address.setText('https://example.invalid/?account=secret')
    assert not reopened.save()
    assert path.read_bytes() == saved
