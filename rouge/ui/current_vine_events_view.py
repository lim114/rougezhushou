"""Resource-event flow with gold controls only on fixed-gold events."""
from rouge.ui.chrome.reference_style import readable
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout,QHBoxLayout,QLabel,QSpinBox,QComboBox
from rouge.ui.documented_event_flow_view import DocumentedEventFlowPanel
from rouge.data_ref import current_vine_events as model

class CurrentVineEventsPanel(DocumentedEventFlowPanel):
    def __init__(self,event_id,scene_id=None,choice_id=None,parent=None):
        super().__init__(event_id,scene_id,parent,reference_model=model, defer_initial_refresh=True)
        if event_id in model.GOLD_EVENTS:
            row=QHBoxLayout();row.addWidget(QLabel('仅本页对照：源石锭'));self.gold=QSpinBox();self.gold.setRange(-1,99999);self.gold.setSpecialValueText('未知');self.gold.setValue(-1);self.gold.setAccessibleName('仅本页源石锭支付对照');row.addWidget(self.gold);self.add_condition_row(row);self.gold.valueChanged.connect(self.refresh_reference)
        if event_id=='呼吸的红苔':
            row=QHBoxLayout();row.addWidget(QLabel('仅本页对照：笼控器'));self.controller=QComboBox();self.controller.setAccessibleName('仅本页笼控器持有对照')
            for label,value in(('尚未确认',None),('持有',True),('未持有',False)):self.controller.addItem(label,value)
            row.addWidget(self.controller);row.addWidget(QLabel('种子'));self.seeds=QSpinBox();self.seeds.setRange(-1,99999);self.seeds.setSpecialValueText('未知');self.seeds.setValue(-1);self.seeds.setAccessibleName('仅本页种子数量对照');row.addWidget(self.seeds);self.add_condition_row(row);self.controller.currentIndexChanged.connect(self.refresh_reference);self.seeds.valueChanged.connect(self.refresh_reference)
        self.refresh_reference(initial_scene=scene_id, initial=True)
        if choice_id:
            for i in range(self.choices.count()):
                if self.choices.item(i).data(Qt.ItemDataRole.UserRole)==choice_id:self.choices.setCurrentRow(i);break
    def _fresh_reference(self):
        gold=self.gold.value() if self.event_id in model.GOLD_EVENTS else -1
        controller=self.controller.currentData() if self.event_id=='呼吸的红苔' else None
        seeds=self.seeds.value() if self.event_id=='呼吸的红苔' else -1
        return model.reference(self.event_id, None if gold<0 else gold, controller, None if seeds<0 else seeds)

from rouge.ui.chrome.player_window_frame import PlayerDialog


class CurrentVineEventsDialog(PlayerDialog):
    def __init__(self,event_id,scene_id=None,choice_id=None,parent=None):
        super().__init__(parent);self.setWindowTitle(event_id+' · 选项、代价与奖励');self.resize(760,600);layout=QVBoxLayout(self);self.panel=CurrentVineEventsPanel(event_id,scene_id,choice_id,self);layout.addWidget(self.panel)
        readable(self)
    def closeEvent(self,event):self.panel._close_battle();super().closeEvent(event)
