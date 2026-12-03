from PySide6.QtGui import QImage
from PySide6.QtWidgets import QComboBox, QDialog, QHBoxLayout, QLabel, QSpinBox

from rouge.data_ref import current_startup as model
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)
from rouge.ui.web_host.documents import DocumentCard


class CurrentStartupPanel(DocumentedEventFlowPanel):
    def __init__(self, target=None, parent=None):
        super().__init__("startup", model.SCENE, parent, reference_model=model, defer_initial_refresh=True)
        controls = QHBoxLayout()
        self.group = QComboBox()
        for text, value in [
            ("总览（资料目录，不是本次菜单）", "all"),
            ("常规支援候选", "regular"),
            ("继承的额外支援", "inherited"),
        ]:
            self.group.addItem(text, value)
        self.mode = QComboBox()
        for text, value in [("模式未知", None), ("常规行动", "NORMAL"), ("其它模式", "OTHER")]:
            self.mode.addItem(text, value)
        self.previous = QSpinBox()
        self.previous.setRange(-1, 999)
        self.previous.setSpecialValueText("未知")
        self.previous.setValue(-1)
        self.previous.setAccessibleName("上一局已通过区域数")
        self.mode.setAccessibleName("探索模式")
        self.group.setAccessibleName("支援资料分类")
        for widget in (self.group, self.mode, QLabel("上一局通过区域"), self.previous):
            controls.addWidget(widget)
        self.layout().insertLayout(1, controls)
        self.cost_row = QHBoxLayout()
        self.cost_label = QLabel("仅本页源石锭")
        self.gold = QSpinBox()
        self.gold.setRange(-1, 99999)
        self.gold.setSpecialValueText("未知")
        self.gold.setValue(-1)
        self.cost_row.addWidget(self.cost_label)
        self.cost_row.addWidget(self.gold)
        self.layout().insertLayout(2, self.cost_row)
        self.inheritance_row = QHBoxLayout()
        self.inheritance_label = QLabel("上一局明确继承的额外支援")
        self.inherited = QComboBox()
        self.inherited.addItem("未知（当前持有不作证明）", None)
        self.inherited.addItem("明确未继承", "none")
        self.inheritance_row.addWidget(self.inheritance_label)
        self.inheritance_row.addWidget(self.inherited)
        self.layout().insertLayout(3, self.inheritance_row)
        for widget in (self.group, self.mode, self.inherited):
            widget.currentIndexChanged.connect(self.refresh_reference)
        self.previous.valueChanged.connect(self.refresh_reference)
        self.gold.valueChanged.connect(self.refresh_reference)
        if not self.refresh_reference(initial_scene=model.SCENE, initial=True):
            return
        data = self.result["data"]
        for cid in data["inherited_ids"]:
            self.inherited.addItem(data["choices"][cid]["title"], cid)
        if target:
            cid = target.get("choice_id")
            category, key = ("scenes", target.get("scene_id")) if cid is None else ("choices", cid)
            if model.locate(category, key, source=self.result) == target and cid is not None:
                self.select_choice(cid)

    def _fresh_reference(self):
        previous, gold = self.previous.value(), self.gold.value()
        return model.reference(
            "startup",
            None if previous < 0 else previous,
            self.mode.currentData(),
            None if gold < 0 else gold,
            self.inherited.currentData(),
            self.group.currentData(),
        )

    def update_conditions(self, choice):
        for w in (self.cost_label, self.gold):
            w.setVisible(self.choice_id == "choice_ro6_startbuff_3")
        for w in (self.inheritance_label, self.inherited):
            w.setVisible(bool(choice and choice["kind"] == "inherited"))

    def extra_cards(self, choice):
        if not choice or choice["kind"] != "inherited":
            return ()
        item = self.result["data"]["originals"]["items"][choice["item_id"]]
        path = "relic-icons/" + item["iconId"] + ".png"
        title = item["name"] + " · 只查阅原说明，是否生效未知"
        if QImage(str(model.ROOT / "rouge/data" / path)).isNull():
            return (DocumentCard(title, "图片暂缺"),)
        return (DocumentCard(title, image=path),)


class CurrentStartupDialog(QDialog):
    def __init__(self, target=None, parent=None):
        super().__init__(parent)
        install_event_dialog(self, "行动奖励 · 常规候选与继承支援", CurrentStartupPanel(target, self))
