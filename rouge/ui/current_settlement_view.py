"""Plain Chinese current base-reward references with explicit entrance context."""
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QComboBox,QPushButton
from rouge.data_ref import current_settlement_reference as model
from rouge.ui.boss_hunt_view import _technical_json
from rouge.ui.catalog_document import CatalogDocument

class CurrentSettlementPanel(QWidget):
    def __init__(self,stage_id,parent=None):
        super().__init__(parent);self.stage_id=stage_id;self.result=None;layout=QVBoxLayout(self)
        notice=QLabel('这里只核对通关基础分项。入口和区域是用于对照的声明，不是自动读取或实际领奖；完整奖励仍未知。');notice.setWordWrap(True);layout.addWidget(notice)
        bar=QHBoxLayout();self.entry=QComboBox();self.entry.setAccessibleName('基础奖励的实际入口声明');self.region=QComboBox();self.region.setAccessibleName('基础奖励的区域声明')
        for value,label in model.ENTRIES:self.entry.addItem(label,value)
        for value,label in model.REGIONS:self.region.addItem(label,value)
        self.refresh_button=QPushButton('重新核对基础奖励');bar.addWidget(self.entry);bar.addWidget(self.region);bar.addWidget(self.refresh_button);layout.addLayout(bar)
        self.reader = CatalogDocument(self, "结算"); layout.addWidget(self.reader,1)
        self.entry.currentIndexChanged.connect(self.refresh_reference);self.region.currentIndexChanged.connect(self.refresh_reference);self.refresh_button.clicked.connect(self.refresh_reference);self.refresh_reference()
    def refresh_reference(self,*_):
        fresh=model.stage_reference(self.stage_id,self.entry.currentData(),self.region.currentData())
        if fresh is None:
            self.result=None;self.reader.clear_document(model.UNAVAILABLE)
            return False
        keep=self.result is not None and self.result['source_identity']==fresh['source_identity']and self.result['stage_id']==fresh['stage_id'];self.result=fresh
        self.reader.display(model.player_text(fresh), _technical_json(fresh), preserve=keep)

        return True
