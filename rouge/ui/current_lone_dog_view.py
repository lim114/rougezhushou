"""Read only lone-dog choices; no game movement or map marking."""

from PySide6.QtWidgets import QDialog

from rouge.data_ref import current_lone_dog as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentLoneDogPanel(DocumentedEventFlowPanel):
    def __init__(self, scene_id=None, choice_id=None, parent=None):
        super().__init__("dog", scene_id, parent, reference_model=model)
        if choice_id:
            self.select_choice(choice_id)


class CurrentLoneDogDialog(QDialog):
    def __init__(self, scene_id=None, choice_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self, "独活 · 同行者与前往、标记的区别", CurrentLoneDogPanel(scene_id, choice_id, self)
        )
