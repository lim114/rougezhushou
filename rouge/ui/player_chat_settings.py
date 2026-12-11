"""Lightweight provider settings shared by the toolbar and chat capsule."""

import json

import pywintypes
from PySide6.QtCore import QIODevice, QSaveFile
from PySide6.QtWidgets import QComboBox, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from rouge.core.resources import PROJECT
from rouge.platform.chat import ProviderConfig, validate_provider
from rouge.platform.credentials import save_key
from rouge.ui.control_cards import card


def provider_path():
    current = PROJECT / 'local-settings.json'
    previous = PROJECT / '.local/settings.json'
    return previous if not current.exists() and previous.is_file() else current


class ChatSettings(QWidget):
    def __init__(self, path):
        super().__init__()
        self.setObjectName('connectionSettings')
        self.path = path
        layout = QVBoxLayout(self)
        intro = QLabel('配置供内联问答使用。保存时不会连接服务商。')
        intro.setWordWrap(True)
        connection = card(layout, '服务商连接')
        connection.addWidget(intro)
        form = QFormLayout()
        self.profile = QLineEdit('default')
        self.address = QLineEdit('https://api.deepseek.com')
        self.protocol = QComboBox()
        self.protocol.addItem('Chat Completions', 'chat_completions')
        self.protocol.addItem('Responses', 'responses')
        self.model = QLineEdit()
        self.key = QLineEdit()
        self.key.setEchoMode(QLineEdit.EchoMode.Password)
        self.key.setPlaceholderText('留空保留同名凭据')
        for title, field in (
            ('配置名称', self.profile), ('API 基础地址', self.address),
            ('协议', self.protocol), ('模型', self.model), ('API Key', self.key),
        ):
            form.addRow(title, field)
        connection.addLayout(form)
        save = QPushButton('保存连接')
        save.clicked.connect(self.save)
        connection.addWidget(save)
        self.status = QLabel('密钥保存在 Windows 凭据管理器。')
        self.status.setWordWrap(True)
        connection.addWidget(self.status)
        layout.addStretch()
        try:
            data = json.loads(path.read_text(encoding='utf8'))
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            self.status.setText('连接配置无法读取。请核对后填写。')
            return
        self.profile.setText(data.get('profile', 'default'))
        self.address.setText(data.get('base_url', 'https://api.deepseek.com'))
        self.model.setText(data.get('model', ''))
        self.protocol.setCurrentIndex(max(0, self.protocol.findData(data.get('protocol', 'chat_completions'))))

    def save(self):
        profile = self.profile.text().strip()
        config = ProviderConfig(self.address.text().strip(), self.model.text().strip(), self.protocol.currentData())
        try:
            if not profile:
                raise ValueError('请填写配置名称。')
            validate_provider(config)
            key = self.key.text()
            if key:
                save_key(profile, key)
            data = {'profile': profile, 'base_url': config.base_url, 'model': config.model,
                    'protocol': config.protocol}
            raw = (json.dumps(data, ensure_ascii=False, indent=2) + '\n').encode('utf8')
            file = QSaveFile(str(self.path))
            if not file.open(QIODevice.OpenModeFlag.WriteOnly) or file.write(raw) != len(raw) or not file.commit():
                raise OSError(file.errorString())
        except (OSError, pywintypes.error, ValueError) as error:
            self.status.setText('保存失败。' + str(error))
            return False
        self.key.clear()
        self.status.setText('连接已保存。密钥由 Windows 凭据管理器保管。')
        return True
