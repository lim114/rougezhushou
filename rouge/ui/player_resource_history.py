"""Changes between actual consecutive readings, without attributing a reward."""


from rouge.data_ref.resource_history import resource_name, resource_rows, resource_text
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QComboBox, QListWidget, QListWidgetItem, QPlainTextEdit

class ResourceHistoryPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []
        self.key = None
        self.run_id = None
        body = QVBoxLayout(self)
        self.notice = QLabel('资源变化来自已读数值；首次读到不是从0增加，不归因到相邻节点。')
        self.notice.setWordWrap(True)
        body.addWidget(self.notice)
        self.filter = QComboBox()
        body.addWidget(self.filter)
        self.entries = QListWidget()
        body.addWidget(self.entries, 1)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        body.addWidget(self.detail, 1)
        self.filter.currentIndexChanged.connect(self.show_rows)
        self.entries.currentItemChanged.connect(self.selected)

    def refresh(self, state):
        rows = resource_rows(state)
        run_id = state.get('id')
        key = repr((run_id, rows))
        if key == self.key:
            return
        changed_run = self.run_id != run_id
        self.run_id = run_id
        self.key, self.rows = key, rows
        if changed_run:
            self.entries.clear()
        old = self.filter.currentData()
        self.filter.blockSignals(True)
        self.filter.clear()
        self.filter.addItem('全部已读资源', None)
        for identity in dict.fromkeys(row['resource'] for row in rows):
            self.filter.addItem(resource_name(identity), identity)
        self.filter.setCurrentIndex(max(0, self.filter.findData(old)))
        self.filter.blockSignals(False)
        self.show_rows()

    def show_rows(self, *_):
        item = self.entries.currentItem()
        old = item.data(Qt.ItemDataRole.UserRole) if item else None
        offset = self.entries.verticalScrollBar().value()
        self.entries.blockSignals(True)
        self.entries.clear()
        selected_resource = self.filter.currentData()
        for row in self.rows:
            if selected_resource is not None and row['resource'] != selected_resource:
                continue
            value = f'{row["value"]:g}' if row['value'] is not None else '未核对'
            delta = f'（变化{row["delta"]:+g}）' if row['delta'] is not None else '（变化未知）'
            if 'capacity' in row:
                value += '/' + (str(row['capacity']) if row['capacity'] is not None else '未读')
                if row['capacity_delta'] is not None:
                    from rouge.data_ref.relic_counter_semantics import RESOURCE_CAPACITY_LABELS
                    delta += f' {RESOURCE_CAPACITY_LABELS[row["resource"]]}{row["capacity_delta"]:+g}'
            item = QListWidgetItem(row['time'] + ' · ' + row['name'] + ' ' + value + delta)
            item.setData(Qt.ItemDataRole.UserRole, row['index'])
            self.entries.addItem(item)
            if row['index'] == old:
                self.entries.setCurrentItem(item)
        self.entries.verticalScrollBar().setValue(offset)
        self.entries.blockSignals(False)
        self.selected()

    def selected(self, *_):
        item = self.entries.currentItem()
        row = None
        if item:
            identity = item.data(Qt.ItemDataRole.UserRole)
            row = next((row for row in self.rows if row['index'] == identity), None)
        text = resource_text(row) if row else '选择一条资源读取记录；没有读到的变化保持未知。'
        if self.detail.toPlainText() != text:
            self.detail.setPlainText(text)
