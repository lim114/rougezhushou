"""Original shop image with local source lookup for its read names."""

import time

from PySide6.QtCore import QRect, Qt
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from rouge.data_ref.expansion_reference import packet
from rouge.ui.player_item_hover import ItemHoverCard


class ShopImageCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.image = QImage()
        self.setMinimumSize(320, 180)
        self.setAccessibleName('商店原画面')

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#141719'))
        if self.image.isNull():
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, '商店原图暂不可读取')
            return
        size = self.image.size()
        size.scale(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(0, 0, size.width(), size.height())
        target.moveCenter(self.rect().center())
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(target, self.image)


class ShopImagePage(QWidget):
    def __init__(self, page_owner):
        super().__init__()
        self.page_owner = page_owner
        self.record = None
        body = QVBoxLayout(self)
        body.setContentsMargins(5, 0, 5, 5)
        header = QHBoxLayout()
        self.title = QLabel()
        header.addWidget(self.title, 1)
        self.items = QComboBox()
        self.items.setAccessibleName('原图中已读到的商品')
        header.addWidget(self.items)
        self.reference = QPushButton('查看公开池')
        self.reference.setAutoDefault(False)
        self.reference.clicked.connect(self.open_source)
        self.reference.setVisible(page_owner is not None)
        header.addWidget(self.reference)
        body.addLayout(header)
        self.canvas = ShopImageCanvas()
        body.addWidget(self.canvas, 1)
        self.source_card = None

    def show_record(self, record):
        if record == self.record:
            return
        self.record = record
        if self.source_card is not None:
            self.source_card.dismiss()
        self.items.clear()
        self.canvas.image = QImage(str(record.path)) if record else QImage()
        self.canvas.update()
        if record is None:
            return
        title = record.kind or '商店'
        stamp = time.strftime('%H:%M:%S', time.localtime(record.captured_at))
        self.title.setText(f'{title} · {stamp}')
        self.reference.setEnabled(bool(record.items))
        self.items.setEnabled(bool(record.items))
        if not record.items:
            self.items.addItem('商品名称未读')
        for row in record.items:
            self.items.addItem(row['name'], row['id'])

    def open_source(self):
        public = packet()
        identity = self.items.currentData()
        item = public['current']['details']['items'].get(identity) if public else None
        if item is None:
            self.title.setToolTip('暂无该商品的公开池资料')
            return
        source = self.page_owner.inventory_reader
        source.reload_sources()
        if self.source_card is None:
            self.source_card = ItemHoverCard(self)
            self.source_card.poolRequested.connect(self.page_owner.open_archive_pool)
        card = self.source_card
        card.dismiss()
        row = {'id': identity, 'name': item['name'], 'icon': item.get('iconId')}
        card.install(row, source.version.currentData(), source.source_index, source.source_signature)
        area = self.screen().availableGeometry()
        target = self.mapToGlobal(self.rect().topLeft())
        card.move(max(area.left(), min(target.x(), area.right() - card.width() + 1)),
                  max(area.top(), min(target.y(), area.bottom() - card.height() + 1)))
        card.show()

    def hideEvent(self, event):
        if self.source_card is not None:
            self.source_card.dismiss()
        super().hideEvent(event)
