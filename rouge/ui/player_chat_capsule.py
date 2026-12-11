"""The chat companion follows the toolbar without changing its mask or dimensions."""

import json
from copy import deepcopy
from threading import Event, Thread

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QTextEdit, QVBoxLayout

from rouge.cli import ReadOnlyTools, summarize_run
from rouge.data_ref.information_scope import analysis_system_prompt
from rouge.platform.chat import ProviderConfig, stream_chat, text_tool_prompt, text_tool_round_trip
from rouge.platform.credentials import read_key
from rouge.ui.player_toolbar import dock_icon
from rouge.ui.player_chat_settings import provider_path
from rouge.ui.ui_state import append_text


_TOOL = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint
_GAP = 7
_CAPSULE_STYLE = """
QFrame#chatCapsule { background: #ffffff; border-radius: 16px; }
QPushButton { background: transparent; color: #253944; border: 0; }
QPushButton#chatAvatar { background: #dae8e9; border-radius: 12px; font-weight: 600; }
QPushButton#chatSend { background: #253944; color: white; border-radius: 12px; font-size: 17px; }
QPushButton#chatSend:disabled { background: #647882; }
QLineEdit { background: transparent; color: #243842; border: 0; font-size: 13px; }
"""
_BUBBLE_STYLE = """
QFrame#chatBubble { background: #fcfdfd; border: 1px solid #d4e3e5; border-radius: 14px; }
QLabel, QTextEdit { background: transparent; color: #253944; border: 0; }
QLabel { font-size: 12px; font-weight: 600; color: #46616c; }
QTextEdit { font-size: 14px; }
QPushButton { background: #edf3f4; color: #304c58; border: 0; padding: 3px 7px; border-radius: 6px; }
QPushButton:hover { background: #dce7e8; }
QPushButton:checked { background: #255963; color: white; }
QPushButton:disabled { color: #71868d; }
"""
_TOOL_LABELS = {
    'knowledge_search': '知识库', 'relic_pools': '藏品池', 'event_choices': '事件选项',
    'stage_mechanisms': '关卡资料', 'enemy_mechanisms': '敌人机制', 'enemy_environment': '敌人环境',
    'operator_dps': '干员伤害', 'run_summary': '本局摘要',
}


def saved_provider(path=None):
    if path is None:
        path = provider_path()
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        return None
    key = read_key(data.get('profile', 'default'))
    if not data.get('model') or not key:
        return None
    return ProviderConfig(data['base_url'], data['model'], data.get('protocol', 'chat_completions')), key


class ChatCapsule(QDialog):
    chunk = Signal(str)
    progress = Signal(str)
    done = Signal(bool)
    reference = Signal(str, object)

    def __init__(self, bar, *, provider=saved_provider, exchange=None):
        super().__init__(bar, _TOOL)
        self.bar = bar
        self.provider = provider
        self.exchange = exchange
        self.expanded = True
        self.reply_open = False
        self.cancellation = None
        self.history = []
        self.last_reference = None
        self.setWindowTitle('聊天输入')
        self._companion_attributes(self)
        self.setStyleSheet(_CAPSULE_STYLE)
        frame = QFrame(self)
        frame.setObjectName('chatCapsule')
        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(frame)
        row = QHBoxLayout(frame)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(5)
        self.avatar = QPushButton()
        self.avatar.setObjectName('chatAvatar')
        self.avatar.setIcon(dock_icon('chat'))
        self.avatar.setIconSize(QSize(21, 21))
        self.avatar.setAccessibleName('展开或收起聊天')
        self.avatar.setFixedSize(24, 24)
        self.avatar.clicked.connect(self.toggle)
        row.addWidget(self.avatar)
        self.input = QLineEdit()
        self.input.setPlaceholderText('输入问题...')
        self.input.setToolTip('可查藏品、事件、关卡、敌人、干员伤害和本局摘要。')
        self.input.setAccessibleName('输入问题')
        self.input.returnPressed.connect(self.submit)
        row.addWidget(self.input, 1)
        self.send = QPushButton('↑')
        self.send.setObjectName('chatSend')
        self.send.setAccessibleName('发送问题')
        self.send.setToolTip('发送问题')
        self.send.setFixedSize(24, 24)
        self.send.clicked.connect(self.submit)
        row.addWidget(self.send)

        self.bubble = QDialog(self, _TOOL | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.bubble.setWindowTitle('回答')
        self._companion_attributes(self.bubble)
        self.bubble.setStyleSheet(_BUBBLE_STYLE)
        body = QVBoxLayout(self.bubble)
        body.setContentsMargins(0, 0, 0, 0)
        panel = QFrame(self.bubble)
        panel.setObjectName('chatBubble')
        body.addWidget(panel)
        content = QVBoxLayout(panel)
        content.setContentsMargins(10, 7, 10, 7)
        header = QHBoxLayout()
        self.status = QLabel()
        header.addWidget(self.status, 1)
        close = QPushButton('×')
        close.setAccessibleName('关闭回答')
        close.clicked.connect(self.hide_reply)
        header.addWidget(close)
        content.addLayout(header)
        self.answer = QTextEdit()
        self.answer.setReadOnly(True)
        self.answer.setMinimumHeight(0)
        content.addWidget(self.answer, 1)
        actions = QHBoxLayout()
        self.copy = QPushButton('复制')
        self.copy.setEnabled(False)
        self.copy.clicked.connect(self.copy_answer)
        actions.addWidget(self.copy)
        self.open_reference = QPushButton('查看资料')
        self.open_reference.hide()
        self.open_reference.clicked.connect(self.show_reference)
        actions.addWidget(self.open_reference)
        self.api = QPushButton('服务商 API')
        self.api.setCheckable(True)
        self.api.setToolTip('默认本地速查。开启后再发送，问题和公开工具结果将交给已配置服务商。')
        self.api.toggled.connect(lambda _: self.history.clear())
        actions.addWidget(self.api)
        actions.addStretch()
        settings = QPushButton('连接设置')
        settings.clicked.connect(bar.open_chat_settings)
        actions.addWidget(settings)
        content.addLayout(actions)
        self.chunk.connect(self._append)
        self.progress.connect(self.status.setText)
        self.done.connect(self._finish)
        self.reference.connect(self._set_reference)
        self.set_pinned(bar.pin.isChecked())

    @staticmethod
    def _companion_attributes(window):
        window.setProperty('playerVisibility', 'ephemeral')
        window.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)

    def set_pinned(self, value):
        for window in (self, self.bubble):
            window.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, value)
        self.place()

    def toggle(self):
        self.expanded = not self.expanded
        self.place()
        if self.expanded and self.input.isVisible():
            self.input.setFocus(Qt.FocusReason.MouseFocusReason)

    def hide_reply(self):
        self.reply_open = False
        self.bubble.hide()

    def hide_companions(self):
        self.bubble.hide()
        self.hide()

    def shutdown(self):
        if self.cancellation is not None:
            self.cancellation.set()
        self.hide_companions()

    def place(self):
        bar = self.bar
        if not bar.isVisible() or bar.hidden_windows is not None:
            self.hide_companions()
            return
        area = bar.screen().availableGeometry()
        binding = bar.game_binding
        snapshot = binding.snapshot if binding.enabled else None
        client = snapshot['logical_client'] if snapshot and snapshot['active'] else None
        end = bar.x() - _GAP
        left = area.left()
        if client and client.right() < end and client.top() <= bar.y() + bar.height() and client.bottom() >= bar.y():
            left = max(left, client.right() + 1)
        available = end - left
        show_input = self.expanded and available >= 150
        width = min(258, available) if show_input else 32
        rect = QRect(end - width, bar.y() + (bar.height() - 32) // 2, width, 32)
        if not area.contains(rect) or (client and client.intersects(rect)):
            self.hide_companions()
            return
        self.input.setVisible(show_input)
        self.send.setVisible(show_input)
        if self.width() != width or self.mask().isEmpty():
            self.setMask(QRegion(QRect(16, 0, width - 32, 32)) |
                         QRegion(QRect(0, 0, 32, 32), QRegion.RegionType.Ellipse) |
                         QRegion(QRect(width - 32, 0, 32, 32), QRegion.RegionType.Ellipse))
        if self.geometry() != rect:
            self.setGeometry(rect)
        if not self.isVisible():
            self.show()
        height = min(178, rect.y() - _GAP - area.top())
        bubble_width = min(340, area.right() - rect.x() + 1)
        bubble = QRect(rect.x(), rect.y() - _GAP - height, bubble_width, height)
        show_reply = self.expanded and self.reply_open and height >= 84 and area.contains(bubble)
        if show_reply and client and client.intersects(bubble):
            if client.bottom() < rect.y():
                height = rect.y() - _GAP - client.bottom() - 1
                bubble.setTop(rect.y() - _GAP - height)
                show_reply = height >= 84
            else:
                show_reply = False
        if show_reply:
            self.bubble.setGeometry(bubble)
            if not self.bubble.isVisible():
                self.bubble.show()
        else:
            self.bubble.hide()

    def submit(self):
        question = self.input.text().strip()
        if not question or self.cancellation is not None:
            return
        self.reply_open = True
        self.answer.clear()
        self.copy.setEnabled(False)
        self._set_reference('', {})
        self.place()
        compact = ''.join(question.split())
        if any(term in compact for term in ('推荐路线','路线推荐','帮我选路','代选路线','比较路线','路线排名','最优路线','路线排序','哪条路最好')):
            self.status.setText('探索资料')
            self.answer.setPlainText('可以查询节点、事件条件和历史频率，不提供路线推荐、比较或代选。')
            return
        if compact in ('本局摘要', '查看本局', '本局状态'):
            registry = ReadOnlyTools(self.bar.owner.run.state)
            name, arguments, result, text = registry.answer_local(question)
            self._append(text)
            self._set_reference(name, {'arguments': arguments, 'result': result})
            self.status.setText('本地速查 · 本局摘要')
            return
        if (compact.startswith(('本局', '查看本局'))
                or self.exchange is None and not self.api.isChecked()):
            self.submit_local(question)
            return
        if self.exchange is not None and self.bar.owner.desktop_snapshot:
            state=self.bar.owner.desktop_snapshot['states']['chat']
            if state['running'] or state['pending']:
                self.status.setText('等待确认送达或回读')
                self.answer.setPlainText('上次问题尚未确认，请先查看回复。')
                return
        try:
            connection = self.provider() if self.exchange is None else None
        except (OSError, ValueError, KeyError) as error:
            self.status.setText('无法读取连接设置')
            self.answer.setPlainText(str(error))
            return
        if connection is None and self.exchange is None:
            self.submit_local(question)
            return
        registry = ReadOnlyTools()
        tools = registry.schemas()
        self.cancellation = cancel = Event()
        self.send.setEnabled(False)
        self.api.setEnabled(False)
        self.status.setText('正在等待回答…')
        self.input.clear()
        self._question = question
        exchange = self.exchange
        location = None
        if exchange is not None:
            observed = summarize_run(self.bar.owner.run.state)
            location = {key: observed[key] for key in ('floor', 'last_confirmed_node', 'difficulty')}
        history = list(self.history) if exchange is None else []

        def dispatch(name, arguments):
            result = registry.dispatch(name, arguments)
            self.reference.emit(name, {'arguments': arguments, 'result': result})
            return result

        def tool_status(name):
            self.progress.emit('正在查询 · ' + _TOOL_LABELS[name])

        def work():
            success = False
            try:
                if exchange is not None:
                    prompt = text_tool_prompt(question, tools, location=location)
                    reply = text_tool_round_trip(prompt, exchange, tools=tools, dispatch=dispatch,
                                                 cancellation=cancel, on_tool=tool_status)
                    if reply is None:
                        if not cancel.is_set():
                            self.progress.emit('等待确认送达或回读')
                        return
                    self.chunk.emit(reply)
                else:
                    config, key = connection
                    messages = [{'role': 'system', 'content': analysis_system_prompt()}, *history,
                                {'role': 'user', 'content': question}]
                    for part in stream_chat(config, messages, key, cancel, tools=tools,
                                            dispatch=dispatch, on_tool=tool_status):
                        self.chunk.emit(part)
                success = not cancel.is_set()
            except (OSError, ValueError, RuntimeError) as error:
                self.progress.emit('回答未完成')
                self.chunk.emit(str(error))
            finally:
                self.done.emit(success)

        Thread(target=work, daemon=True).start()

    def submit_local(self, question):
        registry = ReadOnlyTools(deepcopy(self.bar.owner.run.state))
        self.cancellation = cancel = Event()
        self.send.setEnabled(False)
        self.api.setEnabled(False)
        self.status.setText('本地速查 · 正在查询')

        def work():
            try:
                name, arguments, result, text = registry.answer_local(question)
                if not cancel.is_set():
                    self.chunk.emit(text)
                    self.reference.emit(name, {'arguments': arguments, 'result': result})
                    self.progress.emit('本地速查 · ' + _TOOL_LABELS[name])
            except (OSError, ValueError) as error:
                if not cancel.is_set():
                    self.chunk.emit(str(error))
                    self.progress.emit('本地速查')
            finally:
                self.done.emit(False)  # Local questions do not extend provider history.

        Thread(target=work, daemon=True).start()

    def _append(self, text):
        append_text(self.answer, text)
        self.copy.setEnabled(True)

    def _finish(self, success):
        if success:
            self.status.setText('回答完成')
            if self.exchange is None and self.api.isChecked():
                self.history.extend([{'role': 'user', 'content': self._question},
                                 {'role': 'assistant', 'content': self.answer.toPlainText()}])
        self.cancellation = None
        self.send.setEnabled(True)
        self.api.setEnabled(True)

    def _set_reference(self, name, context):
        self.last_reference = (name, context)
        self.open_reference.setVisible(name in _TOOL_LABELS)

    def copy_answer(self):
        from PySide6.QtWidgets import QApplication

        QApplication.clipboard().setText(self.answer.toPlainText())

    def show_reference(self):
        name, context = self.last_reference
        arguments, result = context['arguments'], context['result']
        if name in ('stage_mechanisms', 'enemy_mechanisms', 'enemy_environment'):
            from rouge.data_ref.current_battle_reference import stage_reference

            page = self.bar.battle_directory
            stage_id = arguments['stage_id']
            key = None
            if 'enemy_id' in arguments:
                stage = stage_reference(stage_id)
                if stage is not None:
                    matches = [row['key'] for row in stage['enemies'] if
                               (row['id'], row['level']) == (arguments['enemy_id'], arguments['level'])]
                    if len(matches) == 1:
                        key = matches[0]
            if page.prepare() and page.panel.open_stage(stage_id, key):
                return
            self.bar.present(page)
        elif name == 'operator_dps':
            self.bar.open_operators(identity=arguments['scenario']['operator'])
        elif name == 'relic_pools':
            pools = result['pools']
            if len(pools) == 1:
                self.bar.open_archive_pool(result['version'], pools[0]['id'])
            else:
                from rouge.data_ref.catalog import catalog

                page = self.bar.archive_reader()
                if self.bar.present(page):
                    identity = arguments.get('item_id')
                    item = catalog()['relics'].get(identity, {})
                    page.panel.pool_search.setText(item.get('name', arguments['query']))
        elif name == 'event_choices':
            from rouge.ui.toolbar_readers import open_event

            page = self.bar.event_directory
            title = result['event']['title']
            if open_event(self.bar, (arguments['event_id'], title)) and self.bar.reference_window.pages.currentWidget() is page:
                page.panel.query.setText(title)
        elif name == 'run_summary':
            self.bar.open_replay()
        elif name == 'knowledge_search' and len(result['matches']) == 1 and result['matches'][0]['kind'] == 'operator':
            self.bar.open_operators(identity=result['matches'][0]['record_id'])
        else:
            self.bar.open_archive()
