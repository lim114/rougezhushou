"""Statistics of qualified archived observations, never of unobserved outcomes."""


from rouge.ui.player_statistics_samples import StatisticsSamplesPage
from rouge.engine.personal_statistics import statistics, statistics_text
from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QCheckBox, QComboBox, QTextBrowser, QPushButton,QScrollArea,QFrame

class PersonalStatisticsPage(QWidget):
    archiveRequested=Signal(object)
    def __init__(self, store, parent=None):
        super().__init__(parent)
        self.store = store
        self.records = []
        self.result = None
        self.source_available = False
        layout=QVBoxLayout(self);layout.setContentsMargins(0,0,0,0)
        self.scroll=QScrollArea();self.scroll.setWidgetResizable(True);self.scroll.setFrameShape(QFrame.Shape.NoFrame);layout.addWidget(self.scroll)
        content=QWidget();body=QVBoxLayout(content);self.scroll.setWidget(content)
        self.notice = QLabel('个人统计只使用本机历史归档；尚未归档的当前对局不混入样本。')
        self.notice.setWordWrap(True)
        body.addWidget(self.notice)
        self.relic = QComboBox()
        self.relic.addItem('不查看单件持有率', None)
        from rouge.data_ref.catalog import catalog
        for identity, row in catalog()['relics'].items():
            self.relic.addItem(row['name'], identity)
        body.addWidget(self.relic)
        self.include_manual = QCheckBox('纳入手动记录的结算值')
        body.addWidget(self.include_manual)
        self.detail = QTextBrowser();self.detail.setOpenLinks(False)
        self.details_open=False;self.detail_key=None;self.detail.anchorClicked.connect(self.toggle_details)
        body.addWidget(self.detail, 1)
        from rouge.ui.player_cohort_ui import attach_filters
        attach_filters(self,body)
        self.reload = QPushButton('重新读取本机历史')
        body.addWidget(self.reload)
        from rouge.ui.player_statistics_card import CardControls
        self.card_controls=CardControls(self,body)
        self.samples=StatisticsSamplesPage();self.samples.archiveRequested.connect(self.archiveRequested);self.card_controls.pages.addTab(self.samples,'逐局记录')
        self.reload.clicked.connect(self.refresh)
        self.relic.currentIndexChanged.connect(self.render)
        self.include_manual.toggled.connect(self.render)
        self.refresh()

    def toggle_details(self,_):
        self.details_open=not self.details_open;self.render()

    def refresh(self):
        try:
            records, issues = self.store.records()
        except (OSError,ValueError) as error:
            from rouge.ui.player_file_messages import file_issue
            self.records = []
            self.source_available = False
            self.notice.setText('本机历史暂时不可用：' + file_issue(error) + ' 旧统计已清除，原件未改动。')
            self.notice.setToolTip(str(error))
            from rouge.ui.player_cohort_ui import refresh_filters
            refresh_filters(self)
            self.render()
            return
        self.records = records
        from rouge.ui.player_cohort_ui import refresh_filters
        refresh_filters(self)
        self.source_available = True
        self.notice.setToolTip('')
        self.notice.setText(f'读取到{len(records)}局本机历史；另有{len(issues)}份记录无法核对，未计入。当前未归档对局不混入。')
        self.render()

    def render(self, *_):
        relic_id = self.relic.currentData()
        if not self.source_available:
            self.result = None
            self.card_controls.sync(None)
            self.detail_key=None
            self.detail.setPlainText('本机历史暂未读到，统计未知；没有用0局或旧结果替代。')
            self.samples.install(None,relic_id)
            return
        from rouge.ui.player_cohort_ui import selected_records
        from rouge.ui.player_statistics_cohorts import InvalidCohortFilter
        try:
            selected=selected_records(self)
        except InvalidCohortFilter as error:
            self.result=None
            self.card_controls.sync(None)
            self.detail_key=None
            self.detail.setPlainText(str(error))
            self.samples.install(None,relic_id)
            return
        include_manual = self.include_manual.isChecked()
        self.result = statistics(selected, relic_id, include_manual=include_manual)
        self.samples.install(selected, relic_id, include_manual=include_manual)
        from html import escape
        from rouge.ui.player_cohort_ui import filter_text
        scope_text = filter_text(self)
        scope_text += ' · 含手动记录' if include_manual else ' · 仅画面实读'
        self.card_controls.sync(selected, scope_text, relic_id)
        rows=[]
        for row in self.result['measures'].values():
            value=f'{row["mean"]:.2f}'if row['mean']is not None else'未知'
            rows.append((row['name'].removeprefix('归档前最近读到的'),value,str(row['sample_count'])+'局',str(row['missing_count'])+'局'))
        relic=self.result['relic']
        if relic is not None:
            value=f'{relic["fraction"]:.1%}'if relic['fraction']is not None else'未知'
            rows.append((relic['name']+'持有率',value,str(relic['sample_count'])+'局',str(relic['excluded_incomplete_count'])+'局'))
        cells=''.join('<tr>'+''.join('<td>'+escape(value)+'</td>'for value in row)+'</tr>'for row in rows)
        text=('<h3>本机归档 · '+str(self.result['archive_count'])+'局样本</h3><p>'+escape(scope_text)+'</p>'
              '<table cellpadding="5" cellspacing="0" border="1"><tr><th>项目</th><th>平均 / 比例</th><th>计入</th><th>未计入</th></tr>'+cells+'</table>'
              '<p>未读不当作0；只用本机归档。总估价取归档前最近读值；结算分与实托邦可纳入手动记录。<br>持有率只看完整清单，不是掉落概率。版本、个人选择与读取缺失可能影响结果。</p>'
              '<a href="statistics-details" style="color:'+self.detail.palette().text().color().name()+'">'+('收起完整统计口径'if self.details_open else'展开完整统计口径')+'</a>')
        if self.details_open:
            from rouge.ui.player_statistics_cohorts import COHORT_NOTE
            text+='<pre style="white-space:pre-wrap">'+escape(scope_text+'\n'+COHORT_NOTE+'\n\n'+statistics_text(self.result))+'</pre>'
        if self.detail_key!=text:
            offset=self.detail.verticalScrollBar().value();self.detail.setHtml(text);self.detail.verticalScrollBar().setValue(offset);self.detail_key=text
