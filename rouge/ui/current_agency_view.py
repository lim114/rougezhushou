"""Agency-specific profession comparison; random recruitment never inherits it."""

from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QWidget

from rouge.data_ref import current_agency as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
    verified_image,
)
from rouge.ui.web_host.documents import DocumentCard


class CurrentAgencyPanel(DocumentedEventFlowPanel):
    def __init__(self, scene_id=None, choice_id=None, parent=None):
        super().__init__("agency", scene_id, parent, reference_model=model, defer_initial_refresh=True)
        self.offer_controls = QWidget()
        row = QHBoxLayout(self.offer_controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("仅本页职业组对照："))
        self.offer = QComboBox()
        self.offer.setAccessibleName("仅本页可靠中介职业组对照")
        self.offer.addItem("尚未确认", None)
        for label in model.OFFER_LABELS:
            self.offer.addItem(label, label)
        row.addWidget(self.offer)
        row.addStretch(1)
        self.layout().insertWidget(1, self.offer_controls)
        self.offer.currentIndexChanged.connect(self.refresh_reference)
        self.refresh_reference(initial_scene=scene_id, initial=True)
        if choice_id:
            self.select_choice(choice_id)

    def _fresh_reference(self):
        return model.reference("agency", self.offer.currentData())

    def update_conditions(self, choice):
        self.offer_controls.setVisible(bool(choice and choice["role"] == "promoted"))

    def extra_cards(self, choice):
        if not choice or choice["role"] != "promoted":
            return ()
        pair = choice["profession_pair"]
        cards = [DocumentCard("或".join(pair) + " · 只招募一名")]
        for name in pair:
            raw = model.icon_bytes(name)
            path = self.result["data"]["profession_icons"][name]["file"] if raw is not None else ""
            cards.append(verified_image(name, raw, path))
        return cards


class CurrentAgencyDialog(QDialog):
    def __init__(self, scene_id=None, choice_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self, "临时中介所 · 职业、直升与临时招募", CurrentAgencyPanel(scene_id, choice_id, self)
        )
