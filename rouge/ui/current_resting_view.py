"""Scoped future-result reading with an owned exact-original conflict comparison."""

from PySide6.QtWidgets import QDialog

from rouge.data_ref import current_resting as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentRestingPanel(DocumentedEventFlowPanel):
    def __init__(self, target=None, parent=None, *, allow_original_popup=True):
        self.source_request = (target or {}).get("source_request")
        self.allow_original_popup = allow_original_popup
        self.original_dialog = None
        initial = (
            None
            if not self.source_request
            else "source-scene"
            if self.source_request["category"] == "scenes"
            else "source-choice"
        )
        super().__init__("resting", initial, parent, reference_model=model, defer_initial_refresh=True)
        self.refresh_reference(initial_scene=initial, initial=True)
        if initial == "source-choice":
            self.select_original()

    def _fresh_reference(self):
        return model.reference("resting", self.source_request)

    def _close_battle(self):
        child = self.original_dialog
        if child is not None:
            child.close()
            self.original_dialog = None
        super()._close_battle()

    reward_title = "源私钥 · 同名物品资料（不代表已领取）"

    def next_label(self, choice):
        if choice["explicit_next_conflict"]:
            return "查看原项明确的病床后续" if choice["source_only"] else "查看文献记载的离开（与原项不同）"
        return super().next_label(choice)

    def extra_cards(self, choice):
        available = self.allow_original_popup and model.conflicting_original_target(
            self.result, self.scene_id, self.choice_id, choice=choice
        )
        if available:
            self.add_link("original", "对照99源石锭原项：它明确指向病床对话", type(self).open_original)
        if self.original_dialog is not None and (
            not available or not self.original_dialog.panel.refresh_reference()
        ):
            self.original_dialog.close()
            self.original_dialog = None
        return ()

    def open_original(self):
        if not self.allow_original_popup or not self._recheck():
            return False
        target = model.conflicting_original_target(
            self.result, self.scene_id, self.choice_id, source=self.result
        )
        if target is None:
            return False
        from rouge.ui.documented_event_flow_view import event_page
        from rouge.ui.player_reference_window import ReferenceWindow

        host = self.window()
        if isinstance(host, ReferenceWindow):
            return host.open_reference(
                self,
                "original",
                lambda: self.link_context("original"),
                lambda owner: event_page(
                    owner, "安眠一隅 · 原项", CurrentRestingPanel(target, allow_original_popup=False)
                ),
            )
        self._close_battle()
        self.original_dialog = CurrentRestingDialog(target, self, allow_original_popup=False)
        self.original_dialog.show()
        return True


class CurrentRestingDialog(QDialog):
    def __init__(self, target=None, parent=None, *, allow_original_popup=True):
        super().__init__(parent)
        install_event_dialog(
            self,
            "安眠一隅 · 分支、领取与来源差异",
            CurrentRestingPanel(target, self, allow_original_popup=allow_original_popup),
        )
