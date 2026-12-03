"""Resource-event flow with gold controls only on fixed-gold events."""

from PySide6.QtWidgets import QHBoxLayout, QLabel, QSpinBox

from rouge.data_ref import current_resource_events as model
from rouge.ui.chrome.player_window_frame import PlayerDialog
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentResourceEventsPanel(DocumentedEventFlowPanel):
    def __init__(self, event_id, scene_id=None, choice_id=None, parent=None):
        super().__init__(event_id, scene_id, parent, reference_model=model, defer_initial_refresh=True)
        if event_id in model.GOLD_EVENTS:
            row = QHBoxLayout()
            row.addWidget(QLabel("仅本页对照：源石锭"))
            self.gold = QSpinBox()
            self.gold.setRange(-1, 99999)
            self.gold.setSpecialValueText("未知")
            self.gold.setValue(-1)
            self.gold.setAccessibleName("仅本页源石锭支付对照")
            row.addWidget(self.gold)
            self.add_condition_row(row)
            self.gold.valueChanged.connect(self.refresh_reference)
        self.refresh_reference(initial_scene=scene_id, initial=True)
        if choice_id:
            self.select_choice(choice_id)

    def _fresh_reference(self):
        gold = self.gold.value() if self.event_id in model.GOLD_EVENTS else -1
        return model.reference(self.event_id, None if gold < 0 else gold)


class CurrentResourceEventsDialog(PlayerDialog):
    def __init__(self, event_id, scene_id=None, choice_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self,
            event_id + " · 选项、代价与奖励",
            CurrentResourceEventsPanel(event_id, scene_id, choice_id, self),
        )
