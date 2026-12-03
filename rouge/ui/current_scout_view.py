"""Departure reading and branch-specific return item; never a recruitment action."""

from PySide6.QtWidgets import QDialog

from rouge.data_ref import current_scout as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentScoutPanel(DocumentedEventFlowPanel):
    def __init__(self, scene_id=None, choice_id=None, parent=None):
        super().__init__("scout", scene_id, parent, reference_model=model, defer_initial_refresh=True)
        self.refresh_reference(initial_scene=scene_id, initial=True)
        if choice_id:
            self.select_choice(choice_id)

    reward_title = "探索源头归来参考 · 怦然信标（不是已领取）"

    def reward_available(self, choice):
        return model.shows_return_item(self.result, self.scene_id, self.choice_id, choice=choice)


class CurrentScoutDialog(QDialog):
    def __init__(self, scene_id=None, choice_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self, "未涉足之树 · 派出、确认与归来", CurrentScoutPanel(scene_id, choice_id, self)
        )
