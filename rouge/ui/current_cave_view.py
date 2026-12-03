"""Cave reader; document outcomes and exact-record alternatives stay separate."""

from PySide6.QtWidgets import QDialog

from rouge.data_ref import current_cave as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentCavePanel(DocumentedEventFlowPanel):
    def __init__(self, target=None, parent=None):
        self.requested_choice = target.get("choice_id") if target else None
        self.source_request = target.get("source_request") if target else None
        super().__init__(
            "cave",
            target.get("scene_id") if target else None,
            parent,
            reference_model=model,
            defer_initial_refresh=True,
        )
        self.refresh_reference(initial_scene=target.get("scene_id") if target else None, initial=True)
        if target and target["phase_needed"]:
            self.select_scene(None)
        elif self.requested_choice:
            self.select_choice(self.requested_choice)

    def _fresh_reference(self):
        return model.reference(self.event_id, self.source_request)

    def clear_reference(self):
        self.requested_choice = None
        self.source_request = None
        super().clear_reference()

    def extra_cards(self, choice):
        if choice is None:
            return ()
        for outcome in choice["documented_outcomes"]:
            sid = outcome["scene_id"]
            label = model.scene_label(self.result, sid).removeprefix("随机结果：").removeprefix("文献结果：")
            self.add_link(
                "outcome:" + sid,
                "查看文献结果：" + label,
                lambda panel, sid=sid: panel.open_documented_outcome(sid),
            )

        for row in choice["reference_followups"]:
            sid = row["scene_id"]
            label = "查看文献后续：" if row["basis"] == "documented_followup" else "原记录也列："
            self.add_link(
                "follow:" + sid,
                label + model.scene_label(self.result, sid).removeprefix("文献后续："),
                lambda panel, sid=sid: panel.open_reference_followup(sid),
            )
        return ()

    def open_documented_outcome(self, sid):
        if not self._recheck():
            return False
        c = model.choice_reference(self.result, self.scene_id, self.choice_id)
        if c is None or sid not in {x["scene_id"] for x in c["documented_outcomes"]}:
            return False
        return self.select_scene(sid)

    def open_reference_followup(self, sid):
        if not self._recheck():
            return False
        c = model.choice_reference(self.result, self.scene_id, self.choice_id)
        if c is None or sid not in {x["scene_id"] for x in c["reference_followups"]}:
            return False
        return self.select_scene(sid)

    def battle_link(self, choice, allowed):
        if choice and choice["battle_hint_without_exact_stage"]:
            self.add_link(
                "battle", "关卡对应尚未核验，暂不能打开固定地图", type(self).open_battle, enabled=False
            )
        self._close_battle()

    def open_battle(self):
        if not self._recheck():
            return False
        self._close_battle()
        return False


class CurrentCaveDialog(QDialog):
    def __init__(self, target=None, parent=None):
        super().__init__(parent)
        install_event_dialog(self, "洞中宝 · 四类结果与不同后续", CurrentCavePanel(target, self))
