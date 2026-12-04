"""A transient, non-activating row. Only the circular portraits accept input."""
from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtGui import QIcon, QPixmap, QRegion
from PySide6.QtWidgets import QDialog, QToolButton

from rouge.ui.player_toolbar import DIAMETER, GAP

OFFSET = 7


class EnemyAvatarStrip(QDialog):
    def __init__(self, bar):
        super().__init__(bar, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowDoesNotAcceptFocus)
        self.bar = bar
        self.setProperty('playerVisibility', 'ephemeral')
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setWindowTitle('本关候选敌人')
        self.buttons = []
        self.stage = None
        self.offset = 0
        self.layout_key = None
        self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, bar.pin.isChecked())

    def refresh(self):
        result = self.bar.confirmed_battle() if self.bar.enemy_enabled.isChecked() else None
        if result is not self.stage:
            self.hide()
            for button in self.buttons:
                button.hide()
                button.deleteLater()
            self.buttons.clear()
            self.layout_key = None
            self.stage = result
            self.offset = 0
            if result:
                from rouge.data_ref.current_battle_reference import TIERS, picture_for_enemy
                for enemy in result['enemies']:
                    button = QToolButton(self)
                    name = enemy['name'] or '未知'
                    label = name + ' · ' + TIERS.get(enemy['tier'], '档次待确认')
                    button.setAccessibleName(label)
                    button.setToolTip(label)
                    button.setFixedSize(DIAMETER, DIAMETER)
                    button.setMask(QRegion(button.rect(), QRegion.RegionType.Ellipse))
                    button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                    button.setStyleSheet('border:0;background:white;border-radius:16px')
                    pix = QPixmap()
                    raw = picture_for_enemy(enemy)
                    if raw and pix.loadFromData(raw):
                        button.setIcon(QIcon(pix))
                        button.setIconSize(QSize(DIAMETER, DIAMETER))
                    else:
                        button.setText(name[0])
                        button.setStyleSheet('color:#202932;background:white;border-radius:16px;font:bold 16px "Microsoft YaHei"')
                    button.clicked.connect(lambda checked=False, stage=result, key=enemy['key']:
                                           self.bar.open_current_battle(stage, key))
                    self.buttons.append(button)
        self.place()

    def place(self):
        bar = self.bar
        if not self.buttons or not bar.isVisible() or bar.hidden_windows is not None:
            self.hide()
            return
        area = bar.screen().availableGeometry()
        stride = DIAMETER + GAP
        count = min(len(self.buttons), (area.width() + GAP) // stride)
        binding = bar.game_binding
        game = binding.snapshot if binding.enabled else None
        client = game['logical_client'] if game and game['active'] else None
        height = bar.height() + OFFSET + DIAMETER
        while count:
            width = count * stride - GAP
            x = max(area.left(), min(bar.x() + bar.width() - width - 2, area.right() - width + 1))
            rect = QRect(x, bar.y() + bar.height() + OFFSET, width, DIAMETER)
            if area.contains(rect) and (client is None or not client.intersects(rect)):
                break
            if client is None:
                position = QPoint(bar.x(), min(bar.y(), area.bottom() - height + 1))
            else:
                from rouge.ui.player_game_binding import outside_position
                size = QSize(max(width + 2, bar.width()), height)
                shift = QPoint(size.width() - bar.width(), 0)
                origin = outside_position(client, area, size, bar.pos() - shift)
                position = origin + shift if origin is not None else None
            if position is not None and position != bar.pos():
                bar.move(position)
                return
            count -= 1
        else:
            self.hide()
            return
        self.offset = min(self.offset, len(self.buttons) - count)
        if self.geometry() != rect:
            self.setGeometry(rect)
        if self.layout_key == (count, self.offset):
            if not self.isVisible():
                self.show()
            return
        self.layout_key = count, self.offset
        mask = QRegion()
        for i, button in enumerate(self.buttons):
            visible = self.offset <= i < self.offset + count
            button.setVisible(visible)
            if visible:
                button.move((i - self.offset) * stride, 0)
                mask |= QRegion(button.geometry(), QRegion.RegionType.Ellipse)
        if self.mask() != mask:
            self.setMask(mask)
        self.show()

    def wheelEvent(self, event):
        self.offset = max(0, self.offset + (1 if event.angleDelta().y() < 0 else -1))
        self.place()
        event.accept()
