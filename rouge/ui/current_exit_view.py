"""Exit-table reading conditions; difficulty never selects a hidden original variant."""

from PySide6.QtWidgets import QHBoxLayout, QLabel, QSpinBox

from rouge.data_ref import current_exit as model
from rouge.ui.chrome.player_window_frame import PlayerDialog
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentExitPanel(DocumentedEventFlowPanel):
    def __init__(self, target=None, parent=None):
        self.source_request = target["source_request"] if target else None
        super().__init__("exit", parent=parent, reference_model=model, defer_initial_refresh=True)
        row = QHBoxLayout()
        row.addWidget(QLabel("仅本页常规模式对照："))
        for name, label, maximum in (
            ("difficulty", "保密等级", 16),
            ("action_points", "结算前行动力", 99999),
            ("gold", "源石锭", 99999),
        ):
            row.addWidget(QLabel(label))
            box = QSpinBox()
            box.setRange(-1, maximum)
            box.setSpecialValueText("未知")
            box.setValue(-1)
            box.setAccessibleName("仅本页" + label + "对照")
            setattr(self, name, box)
            row.addWidget(box)
            box.valueChanged.connect(self.refresh_reference)
        self.add_condition_row(row)
        self.refresh_reference(initial_scene=None, initial=True)
        if target:
            targets = self.result["source_targets"] if self.result else []
            sid, cid = targets[0] if len(targets) == 1 else (None, None)
            self.select_scene(sid, cid)

    def _fresh_reference(self):
        ap, gold, difficulty = (box.value() for box in (self.action_points, self.gold, self.difficulty))
        return model.reference(
            "exit",
            None if ap < 0 else ap,
            None if gold < 0 else gold,
            None if difficulty < 0 else difficulty,
            self.source_request,
        )


class CurrentExitDialog(PlayerDialog):
    def __init__(self, target=None, parent=None):
        super().__init__(parent)
        install_event_dialog(self, "险路尽头 · 招募、换层与独立奖励", CurrentExitPanel(target, self))
