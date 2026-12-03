"""Scoped documentary conditions and an owned offering catalogue, never rewards."""

from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QSpinBox, QWidget

from rouge.data_ref import current_exchange_reference as offers
from rouge.data_ref import current_reconstruction as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentReconstructionPanel(DocumentedEventFlowPanel):
    def __init__(self, target=None, parent=None):
        self.source_request = (target or {}).get("source_request")
        self.catalogue_dialog = None
        initial = (
            None
            if not self.source_request
            else "source-scene"
            if self.source_request["category"] == "scenes"
            else "source-choice"
        )
        super().__init__("reconstruction", initial, parent, reference_model=model, defer_initial_refresh=True)
        self.natural_controls = QWidget()
        row = QHBoxLayout(self.natural_controls)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel("仅本页自然物件数对照："))
        self.naturals = QSpinBox()
        self.naturals.setRange(-1, 999999)
        self.naturals.setSpecialValueText("尚未确认")
        self.naturals.setValue(-1)
        self.naturals.setAccessibleName("仅本页自然物数量")
        row.addWidget(self.naturals)
        row.addStretch(1)
        self.layout().insertWidget(1, self.natural_controls)
        self.naturals.valueChanged.connect(self.refresh_reference)
        self.refresh_reference(initial_scene=initial, initial=True)
        if initial == "source-choice":
            self.select_original()

    def _fresh_reference(self):
        count = self.naturals.value()
        return model.reference("reconstruction", None if count < 0 else count, self.source_request)

    def _close_battle(self):
        child = self.catalogue_dialog
        if child is not None:
            child.close()
            self.catalogue_dialog = None
        super()._close_battle()

    reward_title = "焚毁“文明” · 领取参考（不是已持有）"

    def update_conditions(self, choice):
        self.natural_controls.setVisible(bool(choice and choice["role"] == "restore"))

    def extra_cards(self, choice):
        allowed = model.catalogue_allowed(self.result, self.scene_id, self.choice_id, choice=choice)
        fresh = offers.packet() if allowed else None
        if fresh is not None:
            self.add_link("catalogue", "查阅当前收藏品能否交出（不是奖励池）", type(self).open_catalogue)
        if self.catalogue_dialog is not None:
            if fresh is None or not self.catalogue_dialog.panel.refresh_reference(source=fresh):
                self.catalogue_dialog.close()
                self.catalogue_dialog = None
        return ()

    def open_catalogue(self):
        if not self._recheck() or not model.catalogue_allowed(self.result, self.scene_id, self.choice_id):
            self._close_battle()
            return False
        from rouge.ui.current_exchange_view import CurrentExchangeDialog

        self._close_battle()
        fresh = offers.packet()
        if fresh is None:
            return False
        from rouge.ui.current_exchange_view import CurrentExchangePanel
        from rouge.ui.player_reference_window import ReferenceWindow, ToolPage

        host = self.window()
        if isinstance(host, ReferenceWindow):

            def catalogue(owner):
                panel = CurrentExchangePanel(initial_reference=fresh)
                page = ToolPage("收藏品交出目录", panel, owner)
                page.panel = panel
                return page

            return host.open_reference(self, "catalogue", lambda: self.link_context("catalogue"), catalogue)
        self.catalogue_dialog = CurrentExchangeDialog(parent=self, initial_reference=fresh)
        self.catalogue_dialog.show()
        return True


class CurrentReconstructionDialog(QDialog):
    def __init__(self, target=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self, "回滚文明 · 交出、领取与是否继续", CurrentReconstructionPanel(target, self)
        )
