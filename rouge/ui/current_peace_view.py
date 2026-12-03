"""Only the move branch exposes the temporary completion comparison."""

from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QWidget

from rouge.data_ref import current_peace as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentPeacePanel(DocumentedEventFlowPanel):
    def __init__(self, scene_id=None, choice_id=None, parent=None):
        super().__init__("peace", scene_id, parent, reference_model=model, defer_initial_refresh=True)
        self.completion_controls = QWidget()
        row = QHBoxLayout(self.completion_controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("仅本页条件对照：本层居民据点作战"))
        self.completed = QComboBox()
        self.completed.setAccessibleName("仅本页本层完成情况对照")
        for label, value in [("尚未确认", None), ("假设已完成", True), ("假设未完成", False)]:
            self.completed.addItem(label, value)
        row.addWidget(self.completed)
        row.addStretch(1)
        self.layout().insertWidget(1, self.completion_controls)
        self.completed.currentIndexChanged.connect(self.refresh_reference)
        self.refresh_reference(initial_scene=scene_id, initial=True)
        if choice_id:
            self.select_choice(choice_id)

    def _fresh_reference(self):
        return model.reference("peace", self.completed.currentData())

    reward_title = "厄运火杆 · 收藏品说明（不代表已持有或获胜）"

    def update_conditions(self, choice):
        self.completion_controls.setVisible(bool(choice and choice["role"] == "move"))


class CurrentPeaceDialog(QDialog):
    def __init__(self, scene_id=None, choice_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self, "和平守卫者 · 悬赏、前往与标记", CurrentPeacePanel(scene_id, choice_id, self)
        )
