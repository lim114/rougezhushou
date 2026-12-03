"""Sand-event reader with optional, explicitly local condition comparison."""

from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QHBoxLayout,
    QScrollArea,
    QSpinBox,
    QWidget,
)

from rouge.data_ref import current_sand_reference as model
from rouge.ui.chrome.player_window_frame import PlayerDialog
from rouge.ui.documented_event_flow_view import (
    DocumentedEventFlowPanel,
    install_event_dialog,
)


class CurrentSandPanel(DocumentedEventFlowPanel):
    def __init__(self, event_id="informer", scene_id=None, choice_id=None, parent=None):
        self.related_dialog = None
        self.controls = {}
        super().__init__(event_id, scene_id, parent, reference_model=model, defer_initial_refresh=True)
        group = QWidget()
        form = QFormLayout(group)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        definitions = [
            ("scope", "查看范围", [("当前条件", "current"), ("历史资料", "history")]),
            ("floor", "层数", [("未知", None)] + [(str(n), n) for n in range(1, 7)]),
            (
                "node_type",
                "节点",
                [("未知", "unknown"), ("不期而遇", "不期而遇"), ("命运所指", "命运所指"), ("其它", "other")],
            ),
            ("cleared_reboot", "强制重启是否已通关", None),
            ("has_alpha", "持有沙盘α", None),
            ("has_beta", "持有沙盘β", None),
            ("target_marked", "窥视箱中已标记", None),
        ]
        for key, label, values in definitions:
            control = QComboBox()
            control.setAccessibleName("本页对照：" + label)
            for text, value in values or [("未确认", None), ("是", True), ("否", False)]:
                control.addItem(text, value)
            self.controls[key] = control
            form.addRow(label, control)
            control.currentIndexChanged.connect(self._context_changed)
        self.gold = QSpinBox()
        self.gold.setRange(-1, 99999)
        self.gold.setSpecialValueText("未知")
        self.gold.setValue(-1)
        self.gold.setAccessibleName("本页对照：源石锭")
        form.addRow("源石锭", self.gold)
        self.gold.valueChanged.connect(self._context_changed)
        self.condition_scroll = QScrollArea()
        self.condition_scroll.setWidgetResizable(True)
        self.condition_scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        self.condition_scroll.setMaximumHeight(150)
        self.condition_scroll.setWidget(group)
        row = QHBoxLayout()
        row.addWidget(self.condition_scroll)
        self.add_condition_row(row)
        self.refresh_reference(initial_scene=scene_id, initial=True)
        if choice_id:
            self.select_choice(choice_id)

    def _fresh_reference(self):
        values = {k: v.currentData() for k, v in self.controls.items()}
        gold = self.gold.value()
        values["gold"] = None if gold < 0 else gold
        return model.reference(self.event_id, values)

    def _close_related(self):
        if self.related_dialog is not None:
            self.related_dialog.close()

    def _context_changed(self, *_):
        self._close_related()
        self.refresh_reference()

    def open_related(self):
        if not self._recheck():
            return False
        from rouge.data_ref.box_event_reference import locate

        target = locate("scenes", "scene_ro6_end2_enter")
        self._close_related()
        if target is None:
            return False
        from rouge.ui.box_event_view import BoxEventDialog, BoxEventPanel
        from rouge.ui.documented_event_flow_view import event_page
        from rouge.ui.player_reference_window import ReferenceWindow

        host = self.window()
        if isinstance(host, ReferenceWindow):
            return host.open_reference(
                self,
                "related",
                lambda: (self.link_context("related"), self.result["context"]) if self.result else None,
                lambda owner: event_page(owner, "窥视箱中", BoxEventPanel(target["scene_id"])),
            )
        self.related_dialog = BoxEventDialog(target["scene_id"], None, self)
        self.related_dialog.show()
        return True

    def close_dependents(self):
        self._close_related()
        super().close_dependents()

    def extra_cards(self, choice):
        self.add_link("related", "查看窥视箱中：条件与相关作战", type(self).open_related)
        if self.related_dialog is not None and self.related_dialog.isVisible():
            self.related_dialog.panel.refresh_reference()
        return ()


class CurrentSandDialog(PlayerDialog):
    def __init__(self, event_id="informer", scene_id=None, choice_id=None, parent=None):
        super().__init__(parent)
        install_event_dialog(
            self,
            "线人 · 沙盘与奖励" if event_id == "informer" else "好奇心与死 · 标记、奖励与条件",
            CurrentSandPanel(event_id, scene_id, choice_id, self),
        )
