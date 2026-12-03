"""Player reader for rest/travel prose, retaining exact requested source."""

from PySide6.QtWidgets import QDialog

from rouge.data_ref import current_rest_travel as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentRestTravelPanel(DocumentedEventFlowPanel):
    def __init__(self, event_id, target=None, parent=None):
        target = target or {}
        self.source_request = target.get("source_request")
        super().__init__(event_id, target.get("scene_id"), parent, reference_model=model)
        choice_id = target.get("choice_id")
        if choice_id:
            self.select_choice(choice_id)

    def _fresh_reference(self):
        return model.reference(self.event_id, self.source_request)

    def clear_reference(self):
        self.source_request = None
        super().clear_reference()


class CurrentRestTravelDialog(QDialog):
    def __init__(self, event_id, target=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self, event_id + " · 选项、奖励与后续", CurrentRestTravelPanel(event_id, target, self)
        )
