"""Isolated client geometry, OCR output and source routing for game hover."""
import time
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import Mock, patch

import numpy as np
import pytest
from PySide6.QtCore import QPoint, QPointF, QRect, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import QApplication, QLabel, QWidget

from rouge.core.vision_protocol import InspectHover
from rouge.ui.player_game_hover import GameHover
from rouge.ui.player_item_sources import ItemSourceIndex
from rouge.vision.player_shop_hover import ShopNameReader
from rouge.vision.worker import VisionWorker
from tests.test_player_feature_417 import shop_fixture
from tests.test_player_item_sources_394 import fixture


@pytest.mark.parametrize("second_read", ['repeat', 'different', 'ambiguous'])
def test_second_sample_must_be_new_and_bind_the_same_unique_item(second_read):
    events = []
    worker = VisionWorker(events.append)
    worker.post = lambda task, *args: task(*args)
    now = time.time()
    target = {'hwnd': 101, 'pid': 202}
    frame = {'image': np.zeros((600, 800, 3), np.uint8), 'captured_at': now - .1,
             'client_rect': [0, 0, 800, 600], 'target': target}
    second = {**frame, 'captured_at': now if second_read != 'repeat' else frame['captured_at']}
    worker.read_frame = Mock(side_effect=[frame, second])
    item = {'id': 'original', 'confirmed': True, 'source': 'shop_exact_name_and_current_grid'}
    fresh = {**item, 'id': 'another'} if second_read == 'different' else {**item, 'confirmed': False}
    worker.text_reader = SimpleNamespace(identify=Mock(side_effect=[item, fresh]))
    request = {'key': (101, 202), 'target': target, 'difficulty': None,
               'physical_client': (0, 0, 800, 600)}
    worker.inspect(InspectHover(1, 0, 245, 170, request))
    assert worker.read_frame.call_count == 2
    assert len(events) == 1 and events[0].payload['item'] is None


@pytest.mark.parametrize("width,height,dpi,fullscreen,delayed_review", [
    (1920, 1080, 1, False, False),
    (1600, 900, 1.25, False, False),
    (1280, 720, 1.5, False, True),
    (1920, 1080, 1.25, True, False),
])
def test_hover_client_scaled_fresh_review_and_reference_routes(width, height, dpi, fullscreen, delayed_review):
    app = QApplication.instance() or QApplication([])
    companion = QWidget()
    companion.hidden_windows = None
    companion.open_archive_pool = Mock()
    companion.open_map = Mock(return_value=True)
    companion.map_popup = SimpleNamespace(panel=SimpleNamespace(set_type_filter=Mock()))
    target = {'hwnd': 101, 'pid': 202}
    x, y = (0, 0) if fullscreen else (120, 60)
    client = QRect(round(x / dpi), round(y / dpi), round(width / dpi), round(height / dpi))
    scale = width / 800
    source_point = (x + round(245 * scale), y + round(170 * scale))
    snapshot = {
        'target': target, 'active': True, 'cursor_on_game': True, 'key': (101, 202),
        'physical_client': (x, y, width, height), 'logical_client': client,
        'cursor': source_point, 'screen': SimpleNamespace(availableGeometry=lambda: client),
    }
    companion.game_binding = SimpleNamespace(snapshot=snapshot, target=lambda: target,
                                             api=SimpleNamespace(read=lambda _: snapshot))
    data = fixture()
    pool = data['versions']['base'][0]
    pool['nodeBindings'] = [{'nodeType': 'BATTLE_NORMAL', 'nodeName': '作战'}]
    for number in range(12):
        other = deepcopy(pool)
        other['id'] = f'more-{number}'
        data['versions']['base'].append(other)
    inventory = SimpleNamespace(reload_sources=Mock(), version=SimpleNamespace(currentData=lambda: 'base'),
                                source_index=ItemSourceIndex(data), source_signature='fixture')
    owner = SimpleNamespace(closing=False, inventory_panel=inventory,
                            run=SimpleNamespace(recognition_context=lambda: {'run_id': 'isolated'}))
    hover = GameHover(companion, owner)
    hover.timer.stop()
    reads = []

    def deliver(event):
        if delayed_review and len(reads) == 4:
            assert event.payload['item']['id'] == 'a'
            event.payload['request']['captured_at'] -= 3
        hover.received.emit(event.payload)

    worker = VisionWorker(deliver)
    worker.post = lambda task, *args: task(*args)
    owner.vision = SimpleNamespace(inspect=lambda req: worker.inspect(InspectHover(req['serial'], 0, *req['cursor'], req)))
    image = np.zeros((height, width, 3), np.uint8)
    ocr_rows = [([[px * scale, py * scale] for px, py in box], val, score)
                for box, val, score in shop_fixture()]
    worker.text_reader = ShopNameReader(lambda *args, **kwargs: (ocr_rows, None))

    def frame(_):
        reads.append(time.time())
        return {'image': image, 'client_rect': [0, 0, width, height],
                'captured_at': reads[-1], 'target': target}

    worker.read_frame = frame
    reference = {'current': {'details': {'items': {'a': {'name': '第一法则'}}}}}
    try:
        with patch('rouge.data_ref.expansion_reference.packet', return_value=reference), \
             patch('rouge.storage.shop_memory.remember'), \
             patch('rouge.ui.player_game_hover.time.monotonic', side_effect=lambda: clock[0]):
            clock = [100.]
            hover.tick()
            clock[0] = 104.99
            hover.tick()
            assert not reads
            clock[0] = 105.
            if app.platformName() == 'windows':
                from win32gui import GetForegroundWindow
                foreground = GetForegroundWindow()
            hover.tick()
            app.processEvents()
            if app.platformName() == 'windows':
                assert GetForegroundWindow() == foreground
            card = hover.card
            assert len(reads) == 2 and reads[0] < reads[1]
            assert card.isVisible() and client.contains(card.geometry())
            assert card.windowFlags() & Qt.WindowType.WindowDoesNotAcceptFocus
            assert card.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
            assert {'藏品池', '可获取节点'} <= {label.text() for label in card.findChildren(QLabel)}
            pill = card.cards.buttons[0]
            node = next(button for button in card.cards.buttons if button.property('mapKind'))
            assert pill.property('sourcePill') and node.caption.text() == '作战'
            assert node.accessibleName().startswith('作战\n')
            assert not node.picture.pixmap().isNull()
            with patch.object(card, 'underMouse', return_value=True):
                snapshot['cursor_on_game'] = False
                clock[0] = 106.
                hover.tick()
                assert card.isVisible() and len(reads) == 3
                scroll = card.cards.verticalScrollBar()
                assert scroll.maximum() > 0
                wheel = QWheelEvent(QPointF(40, 100), QPointF(40, 100), QPoint(), QPoint(0, -120),
                                    Qt.MouseButton.NoButton, Qt.KeyboardModifier.NoModifier,
                                    Qt.ScrollPhase.NoScrollPhase, False)
                app.sendEvent(card.cards.viewport(), wheel)
                assert scroll.value() > 0
                if not delayed_review:
                    ocr_rows.clear()
                    image.fill(9)
                clock[0] = 107.
                hover.tick()
                assert not card.isVisible()
                if delayed_review:
                    assert hover.last_report['reason'] == '复核画面已过期'
            assert card.install({'id': 'a', 'name': '第一法则'}, 'base', inventory.source_index, 'fixture')
            card.show()
            next(button for button in card.cards.buttons if button.property('mapKind')).click()
            assert not card.isVisible()
            companion.map_popup.panel.set_type_filter.assert_called_once_with('作战')
            assert card.install({'id': 'a', 'name': '第一法则'}, 'base', inventory.source_index, 'fixture')
            card.show()
            card.cards.buttons[0].click()
            assert not card.isVisible()
            companion.open_archive_pool.assert_called_once_with('base', pool['id'])
    finally:
        hover.close()
        companion.close()
