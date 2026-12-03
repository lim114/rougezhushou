"""Separate documented experience modes; no account or gameplay inputs."""
import json
from PySide6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QPushButton, QScrollArea
from rouge.data_ref import current_settlement_modes_reference as model
from rouge.ui.catalog_document import CatalogDocument


class CurrentSettlementModesPanel(QWidget):
    def __init__(self, stage_id, parent=None, *, load=True):
        super().__init__(parent)
        self.stage_id = stage_id
        self.result = None
        outer=QVBoxLayout(self);body=QWidget();layout=QVBoxLayout(body)
        self.body_scroll=QScrollArea();self.body_scroll.setWidgetResizable(True);self.body_scroll.setFrameShape(QScrollArea.Shape.NoFrame);self.body_scroll.setWidget(body);outer.addWidget(self.body_scroll)
        self.notice = QLabel('基础与满级生命游戏分别列出，仅用于对照。入口与区域需要确认；这里不假定科技已点满，也不把参考值当实际领奖。')
        self.notice.setWordWrap(True)
        layout.addWidget(self.notice)
        bar = QHBoxLayout()
        self.entry = QComboBox()
        self.entry.setAccessibleName('结算分项入口声明')
        self.region = QComboBox()
        self.region.setAccessibleName('结算分项区域声明')
        for value, label in model.ENTRIES:
            self.entry.addItem(label, value)
        for value, label in model.REGIONS:
            self.region.addItem(label, value)
        self.refresh_button = QPushButton('重新核对结算分项')
        bar.addWidget(self.entry)
        bar.addWidget(self.region)
        bar.addWidget(self.refresh_button)
        layout.addLayout(bar)
        self.reader = CatalogDocument(self, "结算模式"); layout.addWidget(self.reader, 1)
        self.entry.currentIndexChanged.connect(self.refresh_reference)
        self.region.currentIndexChanged.connect(self.refresh_reference)
        self.refresh_button.clicked.connect(self.refresh_reference)
        if load:
            self.refresh_reference()

    def clear_reference(self):
        self.result = None
        self.reader.clear_document(model.UNAVAILABLE)


    def refresh_reference(self, *_):
        fresh = model.stage_reference(self.stage_id, self.entry.currentData(), self.region.currentData())
        if fresh is None:
            self.clear_reference()
            return False
        same = self.result is not None and self.result['source_identity'] == fresh['source_identity'] and self.result['stage_id'] == fresh['stage_id']
        self.result = fresh
        self.reader.display(model.player_text(fresh), json.dumps(fresh, ensure_ascii=False, indent=2), preserve=same)

        return True
