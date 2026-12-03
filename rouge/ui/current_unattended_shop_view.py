"""Unattended-shop reader; same-text followups remain individually inspectable."""

from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QSpinBox

from rouge.data_ref import current_unattended_shop as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentUnattendedShopPanel(DocumentedEventFlowPanel):
    def __init__(self, target=None, parent=None):
        self.requested_original_id = target.get("original_choice_id") if target else None
        super().__init__(
            "shop",
            target.get("scene_id") if target else None,
            parent,
            reference_model=model,
            defer_initial_refresh=True,
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("仅本页对照：源石锭"))
        self.gold = QSpinBox()
        self.gold.setRange(-1, 99999)
        self.gold.setSpecialValueText("未知")
        self.gold.setValue(-1)
        row.addWidget(self.gold)
        row.addWidget(QLabel("四叶草化石"))
        self.fossil = QComboBox()
        for label, value in (("尚未确认", None), ("持有", True), ("未持有", False)):
            self.fossil.addItem(label, value)
        row.addWidget(self.fossil)
        self.layout().insertLayout(1, row)
        self.gold.valueChanged.connect(self.refresh_reference)
        self.fossil.currentIndexChanged.connect(self.refresh_reference)
        self.gold.setAccessibleName("本页开桶源石锭对照")
        self.fossil.setAccessibleName("本页四叶草化石持有对照")
        self.refresh_reference(initial_scene=target.get("scene_id") if target else None, initial=True)
        if target and target.get("choice_id"):
            self.select_choice(target["choice_id"])

    def _fresh_reference(self):
        gold = self.gold.value()
        return model.reference(
            "shop", None if gold < 0 else gold, self.fossil.currentData(), self.requested_original_id
        )

    def clear_reference(self):
        self.requested_original_id = None
        super().clear_reference()

    def extra_cards(self, choice):
        if choice and len(choice["next_scene_ids"]) > 1:
            for sid in choice["next_scene_ids"]:
                self.add_link(
                    "follow:" + sid,
                    "查看" + model.scene_label(self.result, sid),
                    lambda panel, sid=sid: panel.open_documented_followup(sid),
                    enabled=choice["listed_condition_match"] is not False,
                )
        return ()

    def open_documented_followup(self, sid):
        if not self._recheck() or not model.followup_allowed(self.result, self.scene_id, self.choice_id, sid):
            return False
        return self.select_scene(sid)


class CurrentUnattendedShopDialog(QDialog):
    def __init__(self, target=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self, "无人商店 · 持有条件、换档与报酬", CurrentUnattendedShopPanel(target, self)
        )
