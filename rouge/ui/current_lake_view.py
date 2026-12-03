"""Lake-stage reader; separate result buttons never select a real random result."""

from rouge.data_ref import current_lake as model
from rouge.ui.chrome.player_window_frame import PlayerDialog
from rouge.ui.documented_event_flow_view import (
    ConfiguredBattleFlow,
    install_event_dialog,
)


class CurrentLakePanel(ConfiguredBattleFlow):
    def __init__(self, target=None, parent=None):
        self.requested_choice = target.get("choice_id") if target else None
        super().__init__(
            "lake",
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

    def clear_reference(self):
        self.requested_choice = None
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
        return ()

    def open_documented_outcome(self, sid):
        if not self._recheck():
            return False
        c = model.choice_reference(self.result, self.scene_id, self.choice_id)
        if c is None or sid not in {x["scene_id"] for x in c["documented_outcomes"]}:
            return False
        return self.select_scene(sid)


class CurrentLakeDialog(PlayerDialog):
    def __init__(self, target=None, parent=None):
        super().__init__(parent)
        install_event_dialog(self, "湖中仙女 · 阶段、投入与两种结果", CurrentLakePanel(target, self))
