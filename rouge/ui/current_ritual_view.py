"""Owned ritual, source-event and static-battle readers."""

from rouge.data_ref import current_ritual_reference as model
from rouge.ui.chrome.navigation import navigation
from rouge.ui.chrome.player_window_frame import PlayerDialog
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentRitualPanel(DocumentedEventFlowPanel):
    def __init__(self, event_id="ritual", scene_id=None, choice_id=None, parent=None):
        self.material_dialog = None
        super().__init__(event_id, scene_id, parent, reference_model=model, defer_initial_refresh=True)
        self.refresh_reference(initial_scene=scene_id, initial=True)
        if choice_id:
            self.select_choice(choice_id)

    def _close_material(self):
        if self.material_dialog is not None:
            self.material_dialog.close()

    def remove_material_link(self):
        from msgspec.structs import replace

        self.links.pop("material", None)
        scene, result, source = self.document.sections
        first, *other = result.cards
        first = replace(first, actions=tuple(action for action in first.actions if action.key != "material"))
        self.publish(replace(self.document, sections=(scene, replace(result, cards=(first, *other)), source)))

    def open_material(self):
        if not self._recheck():
            return False
        source = model.acquisition_reference(self.result, self.scene_id, self.choice_id)
        if source is None:
            self._close_material()
            return False
        opened = navigation.open("open_material_source", self, source)
        if opened is not None:
            return opened
        if source["kind"] == "event":
            target = model.locate("choices", source["source_choice_id"])
            if target is None:
                self.clear_reference()
                return False
            new = CurrentRitualDialog(target["event_id"], target["scene_id"], target["choice_id"], self)
        elif source["kind"] == "exchange":
            from rouge.data_ref.current_exchange_reference import target_entry
            from rouge.ui.current_exchange_view import CurrentExchangeDialog

            target = target_entry("choices", source["source_choice_id"])
            if target is None:
                self._close_material()
                self.remove_material_link()
                return False
            new = CurrentExchangeDialog(target, self)
        elif source["kind"] == "battle":
            new = navigation.open("CurrentBattleDialog", source["stage_id"], self)
        else:
            raise ValueError("未支持的材料来源类型：" + str(source["kind"]))
        self._close_material()
        self.material_dialog = new
        new.show()
        return True

    def open_related(self):
        if not self._recheck() or self.event_id != "ritual":
            return False
        opened = navigation.open("open_stage", self, self.result["data"]["related_boss_stage_id"])
        if opened is not None:
            return opened
        self._close_battle()
        self.battle_dialog = navigation.open(
            "CurrentBattleDialog", self.result["data"]["related_boss_stage_id"], self
        )
        self.battle_dialog.show()
        return True

    def close_dependents(self):
        self._close_material()
        super().close_dependents()

    def extra_cards(self, choice):
        source = model.acquisition_reference(self.result, self.scene_id, self.choice_id, choice=choice)
        if source and source["kind"] == "exchange":
            from rouge.data_ref.current_exchange_reference import target_entry

            if target_entry("choices", source["source_choice_id"]) is None:
                source = None
        if source:
            self.add_link("material", "查看这件材料的来源", type(self).open_material)
            if self.material_dialog is not None and self.material_dialog.isVisible():
                self.material_dialog.panel.refresh_reference()
        else:
            self._close_material()
        if self.event_id == "ritual":
            self.add_link("related", "查看相关首领：畸症（未套用削弱）", type(self).open_related)
        return ()


class CurrentRitualDialog(PlayerDialog):
    def __init__(self, event_id="ritual", scene_id=None, choice_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self,
            "调谐仪式 · 选项、削弱与材料来源" if event_id == "ritual" else "泪之聚落 · 选项与获得",
            CurrentRitualPanel(event_id, scene_id, choice_id, self),
        )
