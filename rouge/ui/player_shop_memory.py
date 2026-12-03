"""Partial shop names observed in this run; never inventory or purchase claims."""
from rouge.core.formatting import observation_time
from rouge.storage.shop_memory import compare_shops, comparison_text, recorded_shops
from copy import deepcopy


from PySide6.QtCore import Qt
from rouge.ui.view_catalog import relic_icon,relic_icon_note
from PySide6.QtWidgets import QWidget,QVBoxLayout,QLabel,QComboBox,QListWidgetItem,QPlainTextEdit,QLineEdit,QPushButton
from rouge.ui.player_catalog_grid import CatalogGrid,add_catalog_controls
class ShopMemoryPanel(QWidget):
    def __init__(self,run,source_panel=None):
        super().__init__();self.run=run;self.source_panel=source_panel;self.signature=None;self.rows={};body=QVBoxLayout(self);self.summary=QLabel();self.summary.setWordWrap(True);body.addWidget(self.summary);self.notice=QLabel();self.notice.setWordWrap(True);body.addWidget(self.notice);self.snapshots=QComboBox();body.addWidget(self.snapshots)
        self.search=QLineEdit();self.search.setPlaceholderText('在这份已读清单中搜索商品');body.addWidget(self.search)
        self.comparison_toggle=QPushButton('展开前后清单对照');self.comparison_toggle.setCheckable(True);body.addWidget(self.comparison_toggle)
        self.comparison=QLabel();self.comparison.setWordWrap(True);body.addWidget(self.comparison);self.comparison.hide()
        self.comparison_toggle.toggled.connect(self.show_comparison)
        self.entries=CatalogGrid(descriptions=True);body.addWidget(self.entries,1);self.detail=QPlainTextEdit();self.detail.setReadOnly(True);body.addWidget(self.detail,1)
        self.source_button=QPushButton('查看所选商品的取得来源与历史统计');self.details_toggle,self.icon_scale,self.scope=add_catalog_controls(body,self.entries,self.detail,notice=self.notice,actions=(self.source_button,))
        from rouge.ui.player_item_hover import ItemHoverCard
        self.source_card=ItemHoverCard(self)
        if source_panel is not None:self.source_card.poolRequested.connect(source_panel.openPoolReference)
        self.source_button.clicked.connect(self.open_source);self.search.textChanged.connect(self.show_snapshot);self.snapshots.currentIndexChanged.connect(self.show_snapshot);self.entries.currentItemChanged.connect(self.selected);self.refresh()
    def refresh(self):
        rows=recorded_shops(self.run.state)
        if self.source_panel is not None:self.source_panel.reload_sources()
        source_key=(self.source_panel.source_signature,self.source_panel.version.currentData())if self.source_panel is not None else None
        signature=(self.run.state.get('id'),rows,self.run.save_issue,source_key)
        if signature==self.signature:return
        same=self.signature and self.signature[0]==signature[0];old=self.snapshots.currentData()if same else None;self.source_card.dismiss();self.signature=deepcopy(signature);self.rows=dict(rows);self.snapshots.blockSignals(True);self.snapshots.clear()
        if not same:self.search.blockSignals(True);self.search.clear();self.search.blockSignals(False);self.comparison_toggle.setChecked(False)
        for i,row in reversed(rows):self.snapshots.addItem(observation_time(row.get('at'))+' · '+str(len(row['items']))+'件已读名称',i)
        self.snapshots.setCurrentIndex(self.snapshots.findData(old)if old in self.rows else 0 if rows else-1);self.snapshots.blockSignals(False);self.show_snapshot()
        priced=any('price'in item for _,row in rows for item in row['items'])
        self.notice.setText(('记录暂未保存到本机。'if self.run.save_issue else'')+'商品'+('与标价'if priced else'')+'按所选读取记录展示。购买与在售状态：待确认。')
    def show_comparison(self,visible):
        self.comparison.setVisible(visible);self.comparison_toggle.setText('收起前后清单对照'if visible else'展开前后清单对照')
    def show_snapshot(self,*_):
        from rouge.data_ref.expansion_reference import packet
        public=packet();selected=self.snapshots.currentData();row=self.rows.get(selected)or{};old=self.entries.currentItem();keep=old.data(Qt.ItemDataRole.UserRole)if old else None;self.entries.blockSignals(True);self.entries.clear();self.source_card.dismiss()
        self.summary.setText(('记录尚未保存。'if self.run.save_issue else'')+('暂无商品资料'if public is None else f'已读商品{len(row.get("items",[]))}件'if row else'尚无本局商店记录'))
        comparison=compare_shops(list(self.rows.items()),selected);self.comparison.setText(comparison_text(comparison));query=self.search.text().strip().casefold()
        if public:
            for record in row.get('items',[]):
                if query and query not in record['name'].casefold():continue
                item=public['current']['details']['items'].get(record['id'])or{};icon=item.get('iconId')or''
                price='\n标价：'+str(record['price'])if 'price'in record else''
                from rouge.data_ref.expansion_reference import _plain
                entry=QListWidgetItem(relic_icon(icon),record['name']+price);entry.setToolTip(relic_icon_note(icon));entry.setData(Qt.ItemDataRole.UserRole,record['id']);entry.setData(Qt.ItemDataRole.UserRole+2,_plain(item.get('usage')));self.entries.addItem(entry)
                if keep==record['id']:self.entries.setCurrentItem(entry)
        self.entries.blockSignals(False);self.entries._selected(self.entries.currentItem());self.selected()
    def selected(self,*_):
        from rouge.data_ref.expansion_reference import packet,_plain
        public=packet();entry=self.entries.currentItem();identity=entry.data(Qt.ItemDataRole.UserRole)if entry else None;item=public['current']['details']['items'].get(identity)if public else None
        self.source_button.setEnabled(item is not None)
        snapshot=self.rows.get(self.snapshots.currentData())or{}
        record=next((r for r in snapshot.get('items',[])if r['id']==identity),{})
        price=str(record['price'])+'源石锭（当次读取）'if 'price'in record else'未读'
        text=item['name']+'\n\n标价：'+price+'\n\n资料效果\n'+_plain(item.get('usage'))+'\n\n这是当时读到的名称和标价，不证明持有、购买或当前仍在售。'if item else'选择已读商品查看效果。'
        note=entry.toolTip()if entry else''
        if note:text+='\n\n图片说明\n'+note
        if self.detail.toPlainText()!=text:self.detail.setPlainText(text)
        if not item:self.details_toggle.setChecked(False)
    def open_source(self):
        from rouge.data_ref.expansion_reference import packet
        self.refresh();entry=self.entries.currentItem();identity=entry.data(Qt.ItemDataRole.UserRole)if entry else None
        public=packet();item=public['current']['details']['items'].get(identity)if public else None
        if item is None:return
        source=self.source_panel
        self.source_card.dismiss()
        self.source_card.install({'id':identity,'name':item['name'],'icon':item.get('iconId')},source.version.currentData()if source else None,source.source_index if source else None,source.source_signature if source else None)
        self.source_card.show()
        area=self.screen().availableGeometry();point=self.mapToGlobal(self.rect().topLeft())
        self.source_card.move(max(area.left(),min(point.x(),area.right()-self.source_card.width()+1)),max(area.top(),min(point.y(),area.bottom()-self.source_card.height()+1)))
    def hideEvent(self,event):
        if not self.window().property('playerSuspended'):self.source_card.dismiss()
        super().hideEvent(event)
