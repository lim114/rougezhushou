import json
from time import monotonic, sleep
from types import SimpleNamespace

import httpx
import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from rouge.data_ref.knowledge_store import KnowledgeStore
from rouge.platform.chat import ProviderConfig
from rouge.ui.player_compact import CompactAssistant
from tests.event_document_checks import dispose
from tests.test_web_reference_host import app as app


@pytest.fixture
def dock(app):
    gui = app
    owner = QWidget()
    owner.run = SimpleNamespace(state={'config': {'difficulty': {'value': 3}}})
    owner.player_notes = owner.public_archive = owner.public_statistics = None
    owner.closing = False
    owner.map_overlay_reference = None
    owner.session_recorder = None
    owner.desktop_snapshot = None
    bar = CompactAssistant(owner)
    bar.game_binding.timer.stop()
    bar.show()
    area = bar.screen().availableGeometry()
    bar.move(area.center())
    gui.processEvents()
    try:
        yield gui, owner, bar
    finally:
        owner.closing = True
        bar.close()
        dispose(owner)


def wait_for_answer(capsule):
    deadline = monotonic() + 5
    while capsule.cancellation is not None and monotonic() < deadline:
        QApplication.processEvents()
        sleep(.01)  # Yield Python execution to the chat worker.
    assert capsule.cancellation is None
    assert capsule.status.text() == '回答完成'


def test_capsule_uses_independent_geometry_and_resumes_draft_after_hotkey(dock):
    _, _, bar = dock
    capsule = bar.chat_capsule
    assert bar.height() == 36 and len(bar.tool_buttons) == 7
    assert not bar.mask().contains(QPoint(38, 16))
    assert capsule.isWindow() and capsule.isVisible()
    assert capsule.geometry().center().y() == bar.geometry().center().y()
    assert capsule.geometry().right() + 8 == bar.geometry().left()
    assert capsule.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
    assert not capsule.mask().contains(QPoint(0, 0))
    capsule.input.setText('保留草稿')
    QTest.mouseClick(capsule.avatar, Qt.MouseButton.LeftButton)
    assert not capsule.input.isVisible()
    QTest.mouseClick(capsule.avatar, Qt.MouseButton.LeftButton)
    assert capsule.input.isVisible() and capsule.input.text() == '保留草稿'
    bar.toggle_visibility()
    assert not capsule.isVisible()
    bar.toggle_visibility()
    assert capsule.isVisible() and capsule.input.text() == '保留草稿'
    bar.set_pinned(False)
    assert not capsule.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    assert not capsule.bubble.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    bar.game_binding.snapshot = {'active': True, 'logical_client': QRect(capsule.geometry())}
    capsule.place()
    assert not capsule.isVisible()


def test_native_reply_windows_use_only_simulated_chat(dock, monkeypatch, tmp_path):
    _, _, bar = dock
    capsule = bar.chat_capsule
    replies = iter(['<tool_call>{"name":"knowledge_search","arguments":{"query":"银灰"}}</tool_call>',
                    '公开知识库收录了银灰和凛御银灰。'])
    sent = []
    matches = [{'title': '银灰'}, {'title': '凛御银灰'}]
    monkeypatch.setattr(KnowledgeStore, 'search', lambda _store, query, limit: matches if query == '银灰' else [])

    def exchange(request):
        sent.append(request)
        return next(replies)

    capsule.exchange = exchange
    capsule.input.setText('查银灰')
    capsule.input.returnPressed.emit()
    wait_for_answer(capsule)
    assert json.loads(sent[1].removeprefix('<tool_result>').removesuffix('</tool_result>'))['matches'] == matches
    assert capsule.bubble.isVisible()
    assert capsule.bubble.geometry().bottom() + 8 == capsule.geometry().top()
    assert capsule.bubble.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
    assert capsule.answer.toPlainText() == '公开知识库收录了银灰和凛御银灰。'
    clipboard = SimpleNamespace(setText=sent.append)
    monkeypatch.setattr(QApplication, 'clipboard', lambda: clipboard)
    QTest.mouseClick(capsule.copy, Qt.MouseButton.LeftButton)
    assert sent[-1] == capsule.answer.toPlainText()

    # Save only these fixture windows, without capturing other desktop surfaces.
    bounds = capsule.geometry().united(bar.geometry()).united(capsule.bubble.geometry())
    canvas = QImage(bounds.size(), QImage.Format.Format_ARGB32)
    canvas.fill(Qt.GlobalColor.transparent)
    with QPainter(canvas) as painter:
        for window in (bar, capsule, capsule.bubble):
            painter.drawPixmap(window.pos() - bounds.topLeft(), window.grab())
    assert canvas.save(str(tmp_path / 'chat-companions.png'))

    capsule.exchange = None
    capsule.provider = lambda: (ProviderConfig('https://fixture.invalid/v1', 'fake'), 'test-key')
    requests = []

    def response(request):
        requests.append(json.loads(request.content))
        if len(requests) == 1:
            event = {'tool_calls': [{'index': 0, 'id': 'lookup',
                                    'function': {'name': 'knowledge_search', 'arguments': '{"query":"银灰"}'}}]}
        else:
            event = {'content': '服务商模拟回答'}
        return httpx.Response(200, text=f'data: {json.dumps({"choices": [{"delta": event}]})}\n\ndata: [DONE]\n\n')

    original_client = httpx.Client
    monkeypatch.setattr(httpx, 'Client',
                        lambda **options: original_client(transport=httpx.MockTransport(response), **options))
    capsule.input.setText('再查一次')
    capsule.submit()
    deadline = monotonic() + 5
    while capsule.cancellation is not None and monotonic() < deadline:
        QApplication.processEvents()
        sleep(.01)
    assert capsule.cancellation is None
    assert not requests and capsule.input.text() == '再查一次'
    capsule.api.click()
    QTest.mouseClick(capsule.send, Qt.MouseButton.LeftButton)
    wait_for_answer(capsule)
    assert capsule.answer.toPlainText() == '服务商模拟回答'
    assert requests[1]['messages'][-1]['tool_call_id'] == 'lookup'
    assert json.loads(requests[1]['messages'][-1]['content'])['matches'] == matches
    bar.toggle_visibility()
    assert not capsule.bubble.isVisible()
    bar.toggle_visibility()
    assert capsule.bubble.isVisible()

def test_local_summary_and_route_refusal_do_not_open_connection(dock):
    _, owner, bar = dock
    owner.run.state['relic_count'] = 0
    capsule = bar.chat_capsule
    capsule.provider = lambda: pytest.fail('本地请求不应建立连接')
    capsule.input.setText('本局摘要')
    capsule.submit()
    assert '收藏品数量 0' in capsule.answer.toPlainText()
    assert '队伍人数 —' in capsule.answer.toPlainText()
    capsule.input.setText('帮我推荐路线')
    capsule.submit()
    assert '不提供路线推荐' in capsule.answer.toPlainText()
