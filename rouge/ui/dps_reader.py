"""DPS in the shared local reader; every command is a read-only preview."""
from weakref import ref

import msgspec

from rouge.data_ref.catalog import operator_profiles
from rouge.data_ref.knowledge_store import store
from rouge.ui.dps_calculation import DpsCalculation, DpsInputs, operator_choices, stage_choices
from rouge.ui.player_reference_window import ToolPage
from rouge.ui.view_catalog import PROFESSIONS
from rouge.ui.web_host.documents import DocumentPage
from rouge.ui.web_host.panel import WebPanel


_INPUTS = msgspec.json.Decoder(DpsInputs)


class DpsReader(WebPanel):
    def __init__(self, dock):
        super().__init__()
        self.dock = ref(dock)
        self.calculator = DpsCalculation(dock.owner.run, dock.owner.account_cache.view)
        self.operator = ""
        self.selection_request = 0
        self._snapshot = None
        self._confirmed = None

    def select_operator(self, identity):
        if identity not in operator_profiles():
            return False
        self.operator = identity
        self.selection_request += 1
        return True

    def refresh(self):
        source = store()
        if source.refresh_reference() is None:
            self._snapshot = None
            return self.publish(None)
        dock = self.dock()
        run = self.calculator.run
        state = run.state
        confirmed = dock.confirmed_battle()
        self._confirmed = confirmed
        snapshot = msgspec.json.encode([
            state["id"], state["operators"], state["config"], run.held_relic_ids(),
            run.inventory_status(), run.relic_history_context(), run.calculation_resources(),
            dock.owner.account_cache.records,
            (confirmed["id"], confirmed["source_identity"]) if confirmed else None,
            self.selection_request,
        ])
        snapshot = (source.identity, snapshot)
        if self._snapshot == snapshot:
            return True
        generation = self.document.payload["generation"] + 1 if self.document else 1
        page = DocumentPage(
            "干员伤害计算", (), interaction="dps",
            payload={
                "epoch": state["id"], "recruited": self.calculator.recruited(),
                "operators": operator_choices(), "professions": PROFESSIONS, "stages": stage_choices(),
                "current_stage": confirmed["id"] if confirmed else "",
                "current_name": confirmed["name"] if confirmed else "",
                "current_identity": confirmed["source_identity"] if confirmed else "",
                "selected_operator": self.operator, "selection_request": self.selection_request,
                "archive_notice": ("干员技能与培养采用已收录的更新前档案。关卡候选敌人采用所选关卡的"
                                   "固定资料；未核验的动态效果见报告。"),
                "generation": generation,
            },
        )
        # A data refresh can have the same selectors but different training or
        # counters. The reader still needs to drop its prior numeric result.
        self.publish(page)
        self._snapshot = snapshot
        return True

    def request(self, key, raw):
        previous = self.document
        if key != "calculate" or not self.refresh() or self.document is not previous:
            return None
        try:
            inputs = _INPUTS.decode(raw)
        except msgspec.DecodeError:
            return {"message": "输入值格式不正确，请核对范围。"}
        if inputs.operator and inputs.operator not in operator_profiles():
            return {"message": "所选干员资料不可用，请重新选择。"}
        if inputs.stage not in ("", "manual") and inputs.stage not in {row["id"] for row in stage_choices()}:
            return {"message": "所选关卡资料不可用，请重新选择。"}
        if inputs.rank_reference not in ("", "account", "common"):
            return {"message": "技能等级参考无效，请重新选择。"}
        try:
            return self.calculator.calculate(inputs, self._confirmed)
        except ValueError as error:
            return {"message": str(error)}


def open_dps(dock, operator=None):
    if dock.dps_popup is None:
        panel = DpsReader(dock)
        page = ToolPage("干员伤害计算", panel, dock, object_name="dpsReferenceWindow")
        page.panel = panel
        page.prepare = panel.refresh
        page.resize(900, 720)
        dock.dps_popup = page
        dock.resources_refreshed.connect(lambda: panel.refresh() if page.isVisible() else None)
    page = dock.dps_popup
    if operator is not None and not page.panel.select_operator(operator):
        return False
    return dock.present(page)
