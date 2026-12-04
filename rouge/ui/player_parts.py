"""Fixed part catalogue and an independently observed box count; never fake members."""
from rouge.data_ref import expansion_reference as source

def part_rows(query='',kind=None):
    packet=source.packet()
    if packet is None:return None
    from rouge.engine.exploration_planning import goods_valuation, reference_data
    verified=reference_data()["items"]
    scrap=packet['current']['modules']['scrap'];result=[];q=query.strip().casefold()
    for row in source.rows('scrap',changes_only=False,reference=packet):
        identity=row['id'];item=row['value']['item']or{};group=scrap['scrapItemToType'].get(identity);named=scrap['scrapTypeData'].get(group,{})
        usage=source._plain(item.get('usage'))
        if kind is not None and group!=kind:continue
        if q and q not in(row['name']+' '+usage).casefold():continue
        estimate=goods_valuation(identity)['initial_estimate_reference'] if group=='GOODS' and identity in verified else None
        result.append({'estimate':estimate,'id':identity,'name':row['name'],'kind':group,'kind_name':named.get('typeName')or'类别未确认','kind_description':source._plain(named.get('typeDesc')),'usage':usage,'icon':item.get('iconId'),'rarity':item.get('rarity'),'can_sacrifice':item.get('canSacrifice')})
    return result

def box_status(state, *, confirmed_member_estimates=()):
    """Each entry represents one confirmed member. None means its estimate is unread."""
    record=state.get('resources',{}).get('parts_count')
    value=record.get('value') if isinstance(record,dict) else None
    count=f'已读 {value}件' if type(value) is int and value>=0 else '本局零件数量未读'
    if not confirmed_member_estimates:
        return count+' · 具体成员未读，总估价待确认。剩余使用次数未读。以下为资料目录。'
    verified=[estimate for estimate in confirmed_member_estimates if estimate is not None]
    subtotal=(f'已确认小计 {sum(verified)}（{len(verified)}/{len(confirmed_member_estimates)}件估价已读）'
              if verified else '已确认成员的估价未读')
    if type(value) is int and len(verified)==value==len(confirmed_member_estimates):
        return count+f' · 总估价 {sum(verified)}'
    return count+' · '+subtotal+'，总估价待确认。'


from PySide6.QtCore import Qt,QSize,Signal
from rouge.ui.view_catalog import relic_icon
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QLabel,QLineEdit,QComboBox,QListWidget,QListWidgetItem,QPlainTextEdit,QPushButton,QTabBar
from rouge.ui.player_catalog_grid import CatalogGrid,add_catalog_controls

class PartsPanel(QWidget):
    exchangeRequested=Signal(str)
    def __init__(self,run,parent=None):
        super().__init__(parent);self.run=run;self.rows={};self.key=None;body=QVBoxLayout(self);self.summary=QLabel();self.summary.setWordWrap(True);body.addWidget(self.summary);self.notice=QLabel();self.notice.setWordWrap(True);body.addWidget(self.notice)
        bar=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('搜索零件名称或效果');bar.addWidget(self.search,1);self.refresh_button=QPushButton('更新资料');bar.addWidget(self.refresh_button)
        self.sort=QComboBox();self.sort.addItems(['按类型','按资料初始估价']);bar.addWidget(self.sort)
        self.kind=QComboBox();self.kind.addItem('全部零件类别',None)
        for key,label in [('MOVE','加工品'),('GOODS','自然物'),('PASSIVE','概念体')]:self.kind.addItem(label,key)
        self.kind.hide();body.addLayout(bar);self.branches=QTabBar();self.branches.setExpanding(False)
        for i in range(self.kind.count()):self.branches.addTab(self.kind.itemText(i))
        self.branches.currentChanged.connect(self.kind.setCurrentIndex);self.kind.currentIndexChanged.connect(self.branches.setCurrentIndex);body.addWidget(self.branches);self.entries=CatalogGrid(descriptions=True,card_columns=4);body.addWidget(self.entries,1)
        self.detail=QPlainTextEdit();self.detail.setReadOnly(True);body.addWidget(self.detail,1)
        self.exchange_lookup=lambda identity:False;self.exchange_button=QPushButton('查看此零件对应的换入候选');self.exchange_button.setVisible(False);self.exchange_button.clicked.connect(self.request_exchange)
        self.details_toggle,self.icon_scale,self.scope=add_catalog_controls(body,self.entries,self.detail,notice=self.notice,actions=(self.exchange_button,))
        self.sort.currentIndexChanged.connect(self.refresh);self.search.textChanged.connect(self.refresh);self.kind.currentIndexChanged.connect(self.refresh);self.entries.currentItemChanged.connect(self.selected);self.refresh_button.clicked.connect(self.refresh);self.refresh()
    def refresh(self,*_):
        self.summary.setText(box_status(self.run.state))
        self.notice.setText(box_status(self.run.state)+'资料基准：国服2026年10月16日；当前DLC完整覆盖未核验。')
        rows=part_rows(self.search.text(),self.kind.currentData())
        if rows is not None:
            if self.sort.currentIndex()==1:
                rows.sort(key=lambda row:(row['estimate'] is None,-(row['estimate'] or 0),row['kind'] or '',row['name']))
            else:
                rows.sort(key=lambda row:(row['kind'] or '',row['name']))
        key=repr(rows)
        if rows is None:self.notice.setText('零件资料暂不可用，旧目录与效果已清除；本局记录没有被重置。');self.summary.setText(self.notice.text())
        if key==self.key:return
        self.key=key;old=self.entries.currentItem();identity=old.data(Qt.ItemDataRole.UserRole)if old else None;offset=self.entries.verticalScrollBar().value();self.rows={r['id']:r for r in rows or[]};self.entries.blockSignals(True);self.entries.clear()
        for row in rows or[]:
            item=QListWidgetItem(relic_icon(row['icon']or''),row['name']);item.setData(Qt.ItemDataRole.UserRole,row['id']);item.setData(Qt.ItemDataRole.UserRole+2,row['usage'])
            if row['estimate'] is not None:
                item.setData(Qt.ItemDataRole.UserRole+3,f"资料初估 {row['estimate']}")
            self.entries.addItem(item)
            if row['id']==identity:self.entries.setCurrentItem(item)
        self.entries.verticalScrollBar().setValue(offset);self.entries.blockSignals(False);self.entries._selected(self.entries.currentItem());self.selected()
    def selected(self,*_):
        item=self.entries.currentItem();row=self.rows.get(item.data(Qt.ItemDataRole.UserRole))if item else None
        text=row['name']+' · '+row['kind_name']+'\n'+row['kind_description']+'\n\n效果资料\n'+row['usage']+'\n\n本局是否持有、装载、已经触发或剩余次数未确认；资料效果不是已生效证明。'if row else'选择一件零件阅读效果；未读具体成员时不展示假定库存。'
        if row is None:self.details_toggle.setChecked(False)
        if self.detail.toPlainText()!=text:self.detail.setPlainText(text)
        self.refresh_exchange()
    def refresh_exchange(self):
        item=self.entries.currentItem();identity=item.data(Qt.ItemDataRole.UserRole)if item else None;self.exchange_button.setVisible(bool(identity and self.exchange_lookup(identity)))
    def request_exchange(self):
        item=self.entries.currentItem();identity=item.data(Qt.ItemDataRole.UserRole)if item else None
        if identity and self.exchange_lookup(identity):self.exchangeRequested.emit(identity)
