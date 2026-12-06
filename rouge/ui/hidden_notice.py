"""Transient battle notice. The game keeps focus until the player requests details."""

import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QBitmap, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QToolButton,
    QVBoxLayout,
)

from rouge.data_ref import current_battle_reference as battles
from rouge.data_ref.knowledge_store import store
from rouge.engine.hidden_enemies import match_hidden


class HiddenNotice(QDialog):
    def __init__(self, bar):
        super().__init__(
            bar,
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowDoesNotAcceptFocus
            | Qt.WindowType.WindowStaysOnTopHint,
        )
        self.bar = bar
        self.setProperty("playerVisibility", "ephemeral")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle("隐藏敌人")
        self.setStyleSheet("""
            QFrame#notice {background:rgba(23,31,42,242);border-radius:16px;}
            QLabel,QPushButton,QToolButton {background:transparent;color:#f5f7fb;border:0;}
            QPushButton:hover,QToolButton:hover {background:#41526a;border-radius:8px;}
            QLabel#title {font:bold 16px 'Microsoft YaHei';color:#ffda8c;}
            QLabel#basis {color:#c4d1df;}
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        panel = QFrame()
        panel.setObjectName("notice")
        layout.addWidget(panel)
        body = QVBoxLayout(panel)
        body.setContentsMargins(18, 12, 18, 16)
        head = QHBoxLayout()
        self.title = QLabel()
        self.title.setObjectName("title")
        head.addWidget(self.title, 1)
        close = QPushButton("×")
        close.setAccessibleName("关闭隐藏敌人提示")
        close.setFixedSize(28, 28)
        close.setStyleSheet("font-size:21px")
        close.clicked.connect(self.hide)
        head.addWidget(close)
        body.addLayout(head)
        self.basis = QLabel()
        self.basis.setObjectName("basis")
        body.addWidget(self.basis)
        self.faces = QHBoxLayout()
        body.addLayout(self.faces)
        self.expiry = QTimer(self, singleShot=True, interval=10000)
        self.expiry.timeout.connect(self.hide)
        self.checked = self.shown = None

    def refresh(self):
        binding = self.bar.game_binding
        snap = binding.snapshot
        if (
            not binding.enabled
            or not snap
            or not snap["active"]
            or self.bar.hidden_windows is not None
        ):
            self.hide()
            return
        obs = self.bar.owner.observation or {}
        detail = obs.get("battle_detail")
        state = self.bar.owner.run.state
        if (
            not detail
            or tuple(detail["source"][:3]) != (state["id"], *snap["key"])
            or not state["started_at"] <= detail["entered"] <= obs["captured_at"]
            or not 0 <= time.time() - obs["captured_at"] <= 2
        ):
            self.hide()
            return
        db = store()
        if db.refresh_reference() is None:
            self.hide()
            return
        counter = obs["battle_counter"]
        key = (
            tuple(detail["source"]),
            detail["entered"],
            detail["sid"],
            counter["total"],
            db.identity,
        )
        if self.checked != key:
            self.hide()
            stage = battles.stage_reference(detail["sid"])
            result = (
                match_hidden(stage, counter["killed"], counter["total"])
                if stage and stage["name"] == detail["title"]
                else None
            )
            self.checked = key
            if result and self.shown != key:
                self.populate(stage, result)
                self.shown = key
                self.expiry.start()
        if self.shown != key or not self.expiry.isActive():
            return
        bounds = snap["logical_client"].intersected(snap["screen"].availableGeometry())
        rect = self.rect()
        rect.moveBottomRight(bounds.adjusted(14, 14, -18, -18).bottomRight())
        for obstacle in sorted((self.bar, self.bar.enemy_strip), key=lambda w: -w.y()):
            if obstacle.isVisible() and rect.intersects(obstacle.frameGeometry()):
                rect.moveBottom(obstacle.y() - 8)
        if bounds.contains(rect):
            self.move(rect.topLeft())
            self.show()
        else:
            self.hide()

    def hideEvent(self, event):
        self.expiry.stop()
        super().hideEvent(event)

    def populate(self, stage, result):
        while self.faces.count():
            self.faces.takeAt(0).widget().deleteLater()
        self.title.setText(
            "发现隐藏敌人" if result["unique"] else "有额外敌人 · 身份待确认"
        )
        base = str(result["base"])
        if result["base_min"] != result["base"]:
            base = f"{result['base_min']}–{base}"
        hint = "点击头像查看机制"
        increase = result["total"] - result["base"]
        if increase >= 2:
            rows = [
                " + ".join(part for part in (
                    "1 名稀有敌人" if rare else "",
                    f"{hound} 只额外猎犬" if hound else "",
                    "1 只箱召恶笼草（计数待确认）" if cageweed else "",
                ) if part)
                for rare, hound, cageweed in result["combinations"]
            ]
            hint = f"实读超出常规上限 {increase} 人，可能的组成：\n" + "；\n".join(rows) + "\n" + hint
        if any(enemy["name"] == "恶笼草" for enemy in result["enemies"]):
            hint = "宝箱可召出恶笼草，是否计入总数待确认。\n" + hint
        if any(enemy["name"] == "猎犬proto" for enemy in result["enemies"]):
            hint = "黑流地脉的额外猎犬也可能符合该总数。\n" + hint
        self.basis.setText(
            f"{stage['name']}　常规 {base} 人 · 实读总数 {result['total']} 人\n{hint}"
        )
        for enemy in result["enemies"]:
            button = QToolButton()
            button.setText(enemy["name"] + ("？" if enemy["name"] == "恶笼草" else ""))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setMinimumWidth(68)
            raw = battles.picture_for_enemy(enemy)
            pix = QPixmap()
            if raw and pix.loadFromData(raw):
                pix = pix.scaled(
                    80,
                    80,
                    Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                    Qt.TransformationMode.SmoothTransformation,
                )
                pix = pix.copy(
                    (pix.width() - 80) // 2, (pix.height() - 80) // 2, 80, 80
                )
                mask = QBitmap(80, 80)
                mask.fill(Qt.GlobalColor.color0)
                painter = QPainter(mask)
                painter.setBrush(Qt.GlobalColor.color1)
                painter.drawEllipse(1, 1, 78, 78)
                painter.end()
                pix.setMask(mask)
                button.setIcon(QIcon(pix))
                button.setIconSize(QSize(40, 40))
            button.clicked.connect(
                lambda checked=False, key=enemy["key"]: self.open_enemy(
                    stage["id"], key
                )
            )
            self.faces.addWidget(button)
        self.layout().activate()
        self.adjustSize()

    def open_enemy(self, sid, enemy):
        self.refresh()
        if self.isVisible():
            page = self.bar.battle_directory
            if page.prepare() and page.panel.open_stage(sid, enemy):
                self.hide()
