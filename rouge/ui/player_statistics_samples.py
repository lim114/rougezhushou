"""Inspect the local observations behind a statistic, with exact archive links."""


from rouge.core.formatting import observation_time
from rouge.engine.statistics_samples import MEASURES, sample_binding, sample_rows
from rouge.data_ref.run_settlement import SETTLEMENT_MEASURES
from PySide6.QtCore import Qt,Signal,QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QComboBox,QTableWidget,QTableWidgetItem,QAbstractItemView,QPushButton,QHeaderView

class StatisticsSamplesPage(QWidget):
    archiveRequested=Signal(object)
    def __init__(self,parent=None):
        super().__init__(parent);self.records=[];self.rows=[];self.relic_id=None;self.signature=None;self.source_available=False
        self.include_manual = False
        body=QVBoxLayout(self);self.metric_selector=QComboBox()
        for key,name in MEASURES.items():self.metric_selector.addItem(name,key)
        for key, name in SETTLEMENT_MEASURES.items():
            self.metric_selector.addItem(name + '（手动记录）', key)
        self.metric_selector.addItem('所选收藏品的归档时持有情况','relic');body.addWidget(self.metric_selector)
        self.notice=QLabel();self.notice.setWordWrap(True);body.addWidget(self.notice)
        self.table=QTableWidget(0,3);self.table.setHorizontalHeaderLabels(['对局开始时间','本项读到的内容','是否计入本项统计'])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch);body.addWidget(self.table,1)
        self.open_button=QPushButton('查看这局的本机归档');self.open_button.setEnabled(False);body.addWidget(self.open_button)
        self.metric_selector.currentIndexChanged.connect(self.render);self.table.itemSelectionChanged.connect(self.selection_changed);self.open_button.clicked.connect(self.request_archive)

    def install(self,records,relic_id,*,include_manual=False):
        self.include_manual = include_manual
        self.source_available=records is not None;self.records=[]if records is None else records;self.relic_id=relic_id;self.render()

    def render(self,*_):
        key=self.metric_selector.currentData();rows=sample_rows(self.records,key,self.relic_id,include_manual=self.include_manual);signature=repr((self.source_available,key,self.relic_id,rows))
        if signature==self.signature:return
        old=self.table.item(self.table.currentRow(),0);keep=old.data(Qt.ItemDataRole.UserRole)if old is not None else None
        self.signature=signature;self.rows=rows
        with QSignalBlocker(self.table):
            self.table.setRowCount(0)
            for index,row in enumerate(rows):
                self.table.insertRow(index);value=row['value']
                binding=sample_binding(row)
                identity=(binding['id'],binding['state_sha256'])if binding is not None else None
                label=('确认持有'if value else'完整清单中未持有')if key=='relic'and value is not None else str(value)if value is not None else'未知（未计入）'
                for col,text in enumerate((observation_time(row['started_at']),label,('计入：'if row['included']else'未计入：')+row['reason'])):
                    self.table.setItem(index,col,QTableWidgetItem(text))
                self.table.item(index,0).setData(Qt.ItemDataRole.UserRole,identity)
                if keep is not None and identity==keep:self.table.selectRow(index)
        included=sum(row['included']for row in rows)
        self.notice.setText('本机历史暂时不可用，本项统计未知；没有将未读记录当作0局。'if not self.source_available else'请先在上方选择一件收藏品。'if key=='relic'and self.relic_id is None else f'当前筛选下共{len(rows)}局，计入{included}局，另有{len(rows)-included}局未计入。0是有效数量；未知不会当作0。')
        self.selection_changed()

    def selection_changed(self):
        item=self.table.item(self.table.currentRow(),0)
        self.open_button.setEnabled(item is not None and item.data(Qt.ItemDataRole.UserRole)is not None)

    def request_archive(self):
        item=self.table.item(self.table.currentRow(),0)
        identity=item.data(Qt.ItemDataRole.UserRole)if item is not None else None
        if identity is not None:self.archiveRequested.emit({'id':identity[0],'state_sha256':identity[1]})
