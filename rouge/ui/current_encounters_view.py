"""Whole encounter flows; required-tool control shown only where documented."""

from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel

from rouge.data_ref import current_encounters as model
from rouge.ui.chrome.player_window_frame import PlayerDialog
from rouge.ui.documented_event_flow_view import (
    ConfiguredBattleFlow,
    install_event_dialog,
)


class CurrentEncountersPanel(ConfiguredBattleFlow):
    def __init__(self, event_id, scene_id=None, choice_id=None, parent=None):
        super().__init__(event_id, scene_id, parent, reference_model=model, defer_initial_refresh=True)
        if event_id == "黑诞":
            row = QHBoxLayout()
            row.addWidget(QLabel("仅本页对照：是否持有笼控器"))
            self.controller = QComboBox()
            self.controller.setAccessibleName("本页笼控器持有对照")
            for text, value in (("尚未确认", None), ("持有", True), ("未持有", False)):
                self.controller.addItem(text, value)
            row.addWidget(self.controller, 1)
            self.add_condition_row(row)
            self.controller.currentIndexChanged.connect(self._condition_changed)
        self.refresh_reference(initial_scene=scene_id, initial=True)
        if choice_id:
            self.select_choice(choice_id)

    def _fresh_reference(self):
        return model.reference(
            self.event_id, self.controller.currentData() if self.event_id == "黑诞" else None
        )

    def _condition_changed(self, *_):
        self._close_battle()
        self.refresh_reference()


class CurrentEncountersDialog(PlayerDialog):
    def __init__(self, event_id, scene_id=None, choice_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self,
            event_id + " · 完整对话、条件与代价",
            CurrentEncountersPanel(event_id, scene_id, choice_id, self),
        )
