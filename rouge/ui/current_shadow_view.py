"""Read dance outcomes without turning random references into game commands."""

from PySide6.QtWidgets import QDialog

from rouge.data_ref import current_shadow as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentShadowPanel(DocumentedEventFlowPanel):
    def __init__(self, target=None, parent=None):
        target = target or {}
        self.source_request = target.get("source_request")
        initial = (
            ("source-scene" if self.source_request["category"] == "scenes" else "source-choice")
            if self.source_request
            else target.get("scene_id")
        )
        super().__init__("shadow", initial, parent, reference_model=model, defer_initial_refresh=True)
        self.refresh_reference(initial_scene=initial, initial=True)
        if self.source_request and self.source_request["category"] == "choices":
            self.select_original()
        elif target.get("choice_id"):
            self.select_choice(target["choice_id"])

    def _fresh_reference(self):
        return model.reference("shadow", self.source_request)

    reward_title = "犬植浆 · 当前固定资料（不是已领取）"


class CurrentShadowDialog(QDialog):
    def __init__(self, target=None, parent=None):
        super().__init__(parent)
        install_event_dialog(self, "被歌颂的影子 · 逐圈代价、结果与离开", CurrentShadowPanel(target, self))
