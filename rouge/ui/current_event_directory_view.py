"""Filter a source-bound event catalogue and open its exact conversation in the shared reader."""

import json

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
)

from rouge.data_ref import current_event_directory as model
from rouge.ui.current_node_readers_view import EVENT_ARGUMENT_READERS, READERS
from rouge.ui.event_routes import EVENTS
from rouge.ui.player_reference_window import ReferenceWindow
from rouge.ui.web_host.documents import (
    DocumentAction,
    DocumentCard,
    DocumentPage,
    DocumentSection,
)
from rouge.ui.web_host.panel import WebPanel

DIRECTORY_READERS = {**READERS, "flows321": EVENTS["documented_event_flow_view"]}


def make_event_dialog(target, parent=None, *, page_owner=None):
    fresh = model.reference(target["event"].get("id"))
    if fresh is None or fresh["selected"] is None:
        return None
    expected = model.event_target(fresh["selected"], target.get("entry_key"))
    if not model.same(target, expected):
        return None
    return _dialog_for_resolved_event(expected, parent, page_owner)


def _dialog_for_resolved_event(target, parent, page_owner):
    row = target["event"]
    reader = row["reader"]
    eid = row["event_id"]
    if reader not in DIRECTORY_READERS:
        return None
    provider = DIRECTORY_READERS[reader]
    positional = (eid,) if reader in EVENT_ARGUMENT_READERS or reader == "flows321" else ()
    if page_owner is None:
        dialog = provider.dialog(*positional, parent=parent)
        panel = dialog.panel
    else:
        from rouge.ui.documented_event_flow_view import event_page

        panel = provider.panel(*positional)
        dialog = event_page(page_owner, row["title"] + " · 事件资料", panel)
    if panel.result is None or panel.result["event"]["id"] != eid:
        dialog.close()
        return None
    if (
        not panel.select_scene(target["scene_id"], target["choice_id"])
        or panel.choice_id != target["choice_id"]
    ):
        dialog.close()
        return None
    if page_owner is None:
        dialog.finished.connect(panel.clear_reference)
    return dialog


class CurrentEventDirectoryPanel(WebPanel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.result = None
        self.event_dialog = None
        self.event_id = None
        self.entry_key = None
        layout = self.layout()
        notice = QLabel(model.NOTICE)
        notice.setWordWrap(True)
        layout.addWidget(notice)
        row = QHBoxLayout()
        self.query = QLineEdit()
        self.query.setPlaceholderText("搜索事件、选项或奖励原文")
        self.query.setAccessibleName("当前事件目录搜索")
        self.node_type = QComboBox()
        self.node_type.setAccessibleName("固定资料所列节点类别")
        self.node_type.addItem("全部资料分类", None)
        self.topic = QComboBox()
        self.topic.setAccessibleName("原文提到的条件或内容")
        self.topic.addItem("全部文字内容", None)
        for key, label in model.TOPICS:
            self.topic.addItem(label, key)
        row.addWidget(self.query, 2)
        row.addWidget(self.node_type, 1)
        row.addWidget(self.topic, 1)
        layout.addLayout(row)
        from PySide6.QtWidgets import QPushButton

        self.retry = QPushButton("重新核对事件目录")
        self.retry.clicked.connect(self.refresh_reference)
        layout.addWidget(self.retry)
        self.count = QLabel()
        self.count.setWordWrap(True)
        layout.addWidget(self.count)
        self.query.textChanged.connect(self._filters_changed)
        self.node_type.currentIndexChanged.connect(self._filters_changed)
        self.topic.currentIndexChanged.connect(self._filters_changed)
        self.refresh_reference()

    def _close_event(self):
        if self.event_dialog is not None:
            panel = self.event_dialog.panel
            panel.clear_reference()
            self.event_dialog.close()
        self.event_dialog = None

    def clear_reference(self):
        self._close_event()
        self.result = None
        self.event_id = None
        self.entry_key = None
        self.retry.show()
        self.count.setText("来源尚未核对；没有沿用旧目录。")
        self.publish(None)

    def refresh_reference(self, *_):
        try:
            fresh = model.reference(
                query=self.query.text(),
                node_type=self.node_type.currentData(),
                topic=self.topic.currentData(),
            )
        except model.QueryTooLong as error:
            self.clear_reference()
            self.count.setText(str(error))
            return False
        if fresh is None:
            self.clear_reference()
            return False
        keep = self.result is not None and model.same(
            self.result["source_identity"], fresh["source_identity"]
        )
        selected = self.event_id if keep else None
        entry = self.entry_key if keep else None
        if not keep and self.result is not None:
            self.clear_reference()
            return False
        self.retry.hide()
        self.result = fresh
        if self.node_type.count() == 1:
            blocked = self.node_type.blockSignals(True)
            for label in dict.fromkeys(t for r in fresh["data"]["rows"] for t in r["node_types"]):
                self.node_type.addItem(label, label)
            self.node_type.addItem("分类尚未明确", "unclassified")
            self.node_type.blockSignals(blocked)
        self.result["selected"] = next((r for r in fresh["rows"] if r["id"] == selected), None)
        self.event_id = selected if self.result["selected"] else None
        self.entry_key = entry if self.event_id else None
        self.count.setText(
            f"当前显示{len(fresh['rows'])}份事件资料；固定总目录{len(fresh['data']['rows'])}份，完整游戏事件池未知。"
        )
        self.render()
        if self.event_dialog is not None and self.event_dialog.isVisible():
            if not self.event_dialog.panel.refresh_reference():
                self._close_event()
        return True

    def _filters_changed(self, *_):
        self._close_event()
        self.event_id = self.entry_key = None
        self.refresh_reference()

    def render(self):
        row = self.result["selected"]
        events = tuple(
            DocumentAction(
                "event:" + r["id"],
                r["title"] + " · " + ("、".join(r["node_types"]) or "分类未明"),
                r["id"] == self.event_id,
            )
            for r in self.result["rows"]
        )
        sections = [DocumentSection("events", "事件", (DocumentCard("", actions=events),))]
        if row:
            entries = []
            for index, entry in enumerate(row["entries"]):
                label = entry["scene_label"] + " · " + entry["title"]
                if entry["presentation"] == "outcome_reference" or entry["actual_game_button"] is False:
                    label += "（结果参考）"
                entries.append(DocumentAction("entry:" + str(index), label, entry["key"] == self.entry_key))
            sections.append(
                DocumentSection("entries", "对话与选项", (DocumentCard("", actions=tuple(entries)),))
            )
        label = "打开这一段准确对话与选项" if self.entry_key else "打开这份事件的起始资料"
        sections.append(
            DocumentSection(
                "text",
                "事件与原文",
                (
                    DocumentCard(
                        "",
                        model.player_text(self.result, self.entry_key),
                        actions=(DocumentAction("open", label, enabled=row is not None),),
                    ),
                ),
            )
        )
        detail = json.dumps(row or {"notice": model.NOTICE}, ensure_ascii=False, indent=2)
        sections.append(
            DocumentSection("source", "来源与技术详情", (DocumentCard("", detail),), details=True)
        )
        return self.publish(
            DocumentPage("节点事件目录", tuple(sections), (DocumentAction("refresh", "重新核对事件目录"),))
        )

    def activate(self, key):
        if self.document is None or not self.document.allows(key):
            return False
        if key == "refresh":
            return self.refresh_reference()
        if key == "open":
            return self.open_event()
        self._close_event()
        kind, value = key.split(":", 1)
        if kind == "event":
            self.event_id = value
            self.entry_key = None
            self.result["selected"] = next(r for r in self.result["rows"] if r["id"] == value)
        else:
            self.entry_key = self.result["selected"]["entries"][int(value)]["key"]
        return self.render()

    def open_event(self):
        self._close_event()
        target = model.resolve(self.result, self.entry_key)
        if target is None:
            self.clear_reference()
            return False
        host = self.window()
        if isinstance(host, ReferenceWindow):
            return host.open_reference(
                self,
                ("event-directory", self.event_id),
                lambda: (self.result["source_identity"], self.event_id, self.entry_key)
                if self.result
                else None,
                lambda owner: _dialog_for_resolved_event(target, self, owner),
            )
        self.event_dialog = _dialog_for_resolved_event(target, self, None)
        if self.event_dialog is None:
            self.clear_reference()
            return False
        self.event_dialog.show()
        return True

    def closeEvent(self, event):
        self._close_event()
        super().closeEvent(event)


class CurrentEventDirectoryDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("节点事件目录 · 条件原文与准确流程")
        self.resize(1220, 900)
        layout = QVBoxLayout(self)
        self.panel = CurrentEventDirectoryPanel(self)
        layout.addWidget(self.panel)

    def closeEvent(self, event):
        self.panel.clear_reference()
        super().closeEvent(event)

    def reject(self):
        self.panel.clear_reference()
        super().reject()
