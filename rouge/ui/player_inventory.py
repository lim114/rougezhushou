"""Read-only picture inventory, with held facts distinct from source descriptions."""
from rouge.data_ref.knowledge_store import public_bytes, store
import json
import msgspec
from pathlib import Path
from PySide6.QtCore import Qt,QSize,Signal,QTimer,QEvent
from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QLineEdit,QCheckBox,QLabel,QListWidget,QListWidgetItem,QPlainTextEdit,QPushButton,QComboBox,QGridLayout,QSlider,QSplitter,QButtonGroup
from rouge.data_ref import expansion_reference as reference
from rouge.ui.player_resource_facts import relic_flags, inventory_reading

# Exact distributed snapshot whose descriptions are supplied separately by
# public_compendium. Custom or updated archives use the complete decoder.
_BUNDLED_SHA256 = '27ad7e690f5bfba21527698744989c7d8400a3b375cfddc47872c90fbc61c578'


class _ArchiveHeader(msgspec.Struct):
    default_version: str
    provenance: dict
    versions: dict[str, msgspec.Raw]


RARITIES={'NORMAL':'低稀有度 · N','RARE':'中稀有度 · R','SUPER_RARE':'高稀有度 · SR','NONE':'未分档'}

def source_nodes(public_data,version):
    result={}
    for pool in (public_data or{}).get('versions',{}).get(version,[]):
        bindings=pool.get('nodeBindings');bindings=bindings if isinstance(bindings,list)else[]
        names=list(dict.fromkeys(b['nodeName']for b in bindings if isinstance(b,dict)and isinstance(b.get('nodeName'),str)and b['nodeName'].strip()))
        for identity in pool['collectibles']:
            result.setdefault(identity,[])
            result[identity]=list(dict.fromkeys([*result[identity],*names]))
    return result

def inventory_rows(state,query='',held_only=True,*,rarity=None,exchange=None,kind=None,public_data=None,version=None,category=None,access=None,source_node=None,packet=...):
    packet=reference.packet() if packet is ... else packet
    result = _catalog_rows(public_data, version, packet)
    if result is None:
        return None
    return _filter_rows(result,relic_flags(state),query,held_only,rarity=rarity,exchange=exchange,kind=kind,category=category,access=access,source_node=source_node)


def _catalog_rows(public_data, version, packet):
    if packet is None:return None
    from rouge.data_ref.public_compendium import resolve,effect_text
    docs=resolve(public_data,version,packet) if public_data is not None else {}
    result=[];nodes=source_nodes(public_data,version)
    details=packet['current']['details']
    # This reader needs the current item fields, not copied baseline effects,
    # change labels or the other reference categories.
    for identity in details['relics']:
        item=details['items'].get(identity)or{}
        if item.get('type')not in ('RELIC','LEGACY'):continue
        doc=docs.get(identity);usage=effect_text(doc.get('effect') if doc else item.get('usage'))
        result.append({'id':identity,'name':reference._plain(item.get('name'))or'未命名效果条目','usage':usage,
            'icon':item.get('iconId'),'exchange':item.get('canSacrifice'),'rarity':item.get('rarity'),'kind':item.get('type'),'compendium':doc,'category':(doc or{}).get('category'),'source_nodes':nodes.get(identity,[])})
    return result


def _filter_rows(rows,flags,query='',held_only=True,*,rarity=None,exchange=None,kind=None,category=None,access=None,source_node=None,previews=()):
    result=[];q=query.strip().casefold()
    for row in rows:
        doc=row['compendium']
        if category is not None and row['category']!=category:continue
        held = flags.get(row['id']) is True
        preview = row['id'] in previews
        if held_only and not (held or preview):continue
        if q:
            search_text = row['name'] + ' ' + row['usage']
            if doc:
                search_text += ' ' + reference._plain(doc.get('unlockConditionText')) + ' ' + reference._plain(doc.get('obtainMethod'))
            if q not in search_text.casefold():continue
        if access=='unlock'and not(doc and(doc.get('unlockConditional')is True or reference._plain(doc.get('unlockConditionText')).strip())):continue
        if access=='special'and not(doc and(doc.get('specialAccess')is True or reference._plain(doc.get('obtainMethod')).strip())):continue
        if access=='uncovered'and doc is not None:continue
        if access not in(None,'unlock','special','uncovered'):continue
        if source_node is not None and source_node not in row['source_nodes']:continue
        if rarity is not None and row['rarity']!=rarity:continue
        if exchange is not None and row['exchange']is not exchange:continue
        if kind is not None and row['kind']!=kind:continue
        entry = {**row,'held':held}
        if preview:
            entry['preview'] = True
        result.append(entry)
    return result

class InventoryPanel(QWidget):
    openReference=Signal(str)
    openPoolReference=Signal(str,str)
    openExchangeReference=Signal(str,str)
    def __init__(self,run,public_cache=None, *, compact=False):
        super().__init__();self.run=run;self.rows={};self.public_cache=Path(public_cache)if public_cache is not None else None;self.source_stamp=None;self.source_signature=None;self.render_key=None;body=QVBoxLayout(self)
        self._source_index = None
        self._pending_archive = None
        self._catalog_data = None
        body.setContentsMargins(8,4,8,4);body.setSpacing(5)
        bar=QHBoxLayout();self.search=QLineEdit();self.search.setPlaceholderText('搜索名称、效果或取得条件')
        self.held=QCheckBox('仅本局已读');self.held.setToolTip('显示本局已读到的持有收藏品');self.held.setChecked(True);bar.addWidget(self.search,1);bar.addWidget(self.held);self.more=QPushButton('筛选');self.more.setCheckable(True);bar.addWidget(self.more)
        self.scope=QPushButton('资料说明');self.scope.setCheckable(True);bar.addWidget(self.scope);body.addLayout(bar)
        self.rarity = QComboBox(self)
        for key,label in ((None,'全部稀有度'), *RARITIES.items()):
            self.rarity.addItem(label, key)
        self.version = QComboBox(self)
        self.version.hide()
        self.filter_box = None
        if not compact:
            self._build_filters()
        self.more.toggled.connect(self._show_filters)
        self.summary=QLabel();self.summary.setWordWrap(True);body.addWidget(self.summary)
        self.current_names = QLabel()
        self.preview_ids = set()
        self.catalog_source = None
        self.catalog_packet_identity = None
        self.catalog_rows = None
        self.current_names.setWordWrap(True)
        self.current_names.hide()
        self.status=QLabel();self.status.setWordWrap(True);body.addWidget(self.status);self.status.hide();self.scope.toggled.connect(self.status.setVisible)
        from rouge.ui.player_catalog_grid import CatalogGrid
        self.entries=CatalogGrid(descriptions=True,card_columns=3);self.splitter=QSplitter(Qt.Orientation.Horizontal);self.splitter.addWidget(self.entries);body.addWidget(self.splitter,1)
        body.addWidget(self.current_names)
        self.reader=QWidget();reader=QVBoxLayout(self.reader);reader.setContentsMargins(8,0,0,0)
        self.hide_reader=QPushButton('收起说明');reader.addWidget(self.hide_reader)
        self._detail = None
        self.splitter.addWidget(self.reader);self.splitter.setSizes([650,310]);self.reader.hide();self.hide_reader.clicked.connect(self.reader.hide)
        footer=QFormLayout();footer.setContentsMargins(0,0,0,0);footer.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows);footer.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        rarity_box=QWidget();bottom=QHBoxLayout(rarity_box);bottom.setContentsMargins(0,0,0,0);bottom.addWidget(QLabel('稀有度'));self.rarity_buttons=QButtonGroup(self);self.rarity_buttons.setExclusive(True)
        for i,label in enumerate(('全部','N','R','SR','未分档')):
            button=QPushButton(label);button.setCheckable(True);button.setChecked(i==0);self.rarity_buttons.addButton(button,i);bottom.addWidget(button)
        self.rarity_buttons.idClicked.connect(self.rarity.setCurrentIndex);self.rarity.hide()
        self.rarity.currentIndexChanged.connect(lambda i:self.rarity_buttons.button(i).setChecked(True))
        self.usage_filter=QComboBox()
        for label,key in (('全部用途',None),('有交换关联','exchange'),('资料允许献祭','sacrifice')):
            self.usage_filter.addItem(label,key)
        self.usage_filter.currentIndexChanged.connect(self.refresh)
        bottom.addWidget(self.usage_filter)
        display_box=QWidget();display=QHBoxLayout(display_box);display.setContentsMargins(0,0,0,0);display.addWidget(QLabel('显示密度'));self.icon_scale=QSlider(Qt.Orientation.Horizontal);self.icon_scale.setRange(0,100);self.entries.set_density(0);self.icon_scale.setMaximumWidth(160);display.addWidget(self.icon_scale);display.addStretch();self.icon_scale.valueChanged.connect(self.entries.set_density)
        self.icon_scale.setToolTip('缩到左侧显示图文效果卡片，向右显示图标网格；选择条目可读完整说明。')
        self.merge_kettles=QCheckBox('合并重复热水壶');self.merge_kettles.setToolTip('只合并已确认件数的热水壶；不合并其它同图、同名或不同分档藏品。件数未确认时不会猜测。');display.addWidget(self.merge_kettles);self.merge_kettles.toggled.connect(self.refresh);footer.addRow(rarity_box,display_box);body.addLayout(footer);self.kettle_quantity=None
        actions=QHBoxLayout();self.source_button=QPushButton('查看并固定取得来源');actions.addWidget(self.source_button,1)
        self.reference_button=QPushButton('完整条目与相关查询');actions.addWidget(self.reference_button);reader.addLayout(actions)
        self.exchange_button=QPushButton('查看此提供物对应的换入候选');reader.addWidget(self.exchange_button);self.exchange_button.setVisible(False)
        from rouge.ui.player_exchange_view import request_inventory
        self.exchange_button.clicked.connect(lambda:request_inventory(self))
        self.source_button.clicked.connect(self.open_sources);self.reference_button.clicked.connect(self.open_selected);self.entries.currentItemChanged.connect(self.selected);self.entries.itemClicked.connect(lambda _:(self.reader.show(),self.splitter.setSizes([500,310])))
        self._hover_card = None
        self.hover_pending=None;self.hover_copy=0;self.hover_timer=QTimer(self);self.hover_timer.setSingleShot(True);self.hover_timer.setInterval(180);self.hover_timer.timeout.connect(self.show_hover)
        self.leave_timer=QTimer(self);self.leave_timer.setSingleShot(True);self.leave_timer.setInterval(220);self.leave_timer.timeout.connect(self.leave_hover)
        self.entries.setMouseTracking(True);self.entries.viewport().installEventFilter(self);self.entries.itemEntered.connect(self.queue_hover)
        self.search.textChanged.connect(self.refresh);self.held.toggled.connect(self.refresh)
        self.rarity.currentIndexChanged.connect(self.refresh)
        self.version.currentIndexChanged.connect(self.refresh)
        self.refresh()

    def _build_filters(self):
        self.filter_box = QWidget(self)
        filters = QGridLayout(self.filter_box)
        self.exchange=QComboBox();self.exchange.addItem('全部交换资格',None);self.exchange.addItem('资料允许交出',True);self.exchange.addItem('资料不允许交出',False)
        self.kind=QComboBox();self.kind.addItem('全部类别',None);self.kind.addItem('收藏品','RELIC');self.kind.addItem('开局助力','LEGACY')
        self.version.setToolTip('切换所属池与已核对的版本图鉴说明；未收录的条目保留固定国服说明，并逐项标明。不是本局生效证明。')
        for i,widget in enumerate((self.exchange,self.kind,self.version)):filters.addWidget(widget,i//2,i%2)
        self.category=QComboBox();self.category.addItem('全部游戏内类别',None);filters.addWidget(self.category,1,1)
        self.access=QComboBox();self.access.addItem('全部取得说明',None);self.access.addItem('资料标注解锁条件','unlock');self.access.addItem('资料标注特殊取得','special');self.access.addItem('所选图鉴未收录','uncovered')
        self.access.setToolTip('按来源标记和原文筛选，不判断本局是否已解锁或可以领取。');filters.addWidget(self.access,2,0)
        self.source_node=QComboBox();self.source_node.addItem('全部关联节点',None);self.source_node.setToolTip('所选资料明确关联的节点，不是当前地图的可取得保证；未列不表示无法取得。');filters.addWidget(self.source_node,2,1)
        self.version.show()
        self.layout().insertWidget(1, self.filter_box)
        self.filter_box.hide()
        for widget in (self.exchange, self.kind, self.category, self.access, self.source_node):
            widget.currentIndexChanged.connect(self.refresh)

    def _show_filters(self, checked):
        if self.filter_box is None:
            self._build_filters()
            self.refresh()
        self.filter_box.setVisible(checked)

    @property
    def detail(self):
        if self._detail is None:
            self._detail = QPlainTextEdit(self.reader)
            self._detail.setReadOnly(True)
            self.reader.layout().insertWidget(1, self._detail, 1)
        return self._detail

    @property
    def hover_card(self):
        if self._hover_card is None:
            from rouge.ui.player_item_hover import ItemHoverCard
            card = ItemHoverCard(self)
            card.poolRequested.connect(self.openPoolReference)
            card.entered.connect(self.leave_timer.stop)
            card.left.connect(self.leave_timer.start)
            self._hover_card = card
        return self._hover_card

    def dismiss_hover(self):
        if self._hover_card is not None:
            self._hover_card.dismiss()

    def hover_visible(self):
        return self._hover_card is not None and self._hover_card.isVisible()

    def showEvent(self,event):
        self.refresh()
        super().showEvent(event)

    @property
    def source_index(self):
        if self._pending_archive is not None:
            from rouge.ui.player_item_sources import ItemSourceIndex
            self._source_index = ItemSourceIndex(json.loads(self._pending_archive))
            self._pending_archive = None
            self._catalog_data = self._source_index.data
        return self._source_index

    def reload_sources(self):
        from rouge.data_ref import public_archive
        from rouge.ui.player_item_sources import ItemSourceIndex,VERSION_LABELS
        path=getattr(self,'source_path',self.public_cache if self.public_cache is not None else public_archive.DEFAULT)
        # An explicitly installed cache becoming unavailable is not replaced by an older pack.
        if self.source_stamp is None and not path.is_file():path=public_archive.DEFAULT
        elif self.public_cache is not None and self.public_cache.is_file():path=self.public_cache
        self.source_path=path
        try:
            if path == public_archive.DEFAULT:
                knowledge = store()
                knowledge.refresh_reference()
                stamp = (str(path), knowledge.identity)
            else:
                stat=path.stat();stamp=(str(path),stat.st_mtime_ns,stat.st_size)
        except OSError:stamp=('unavailable',str(path))
        if stamp==self.source_stamp:return
        self.source_stamp = stamp
        self.dismiss_hover()
        self._pending_archive = self._catalog_data = self._source_index = self.source_signature = None
        versions = ()
        default_version = None
        try:
            from hashlib import sha256
            raw = public_bytes(path)
            signature = sha256(raw).hexdigest()
            if self.filter_box is None and path == public_archive.DEFAULT and signature == _BUNDLED_SHA256:
                header = msgspec.json.decode(raw, type=_ArchiveHeader)
                self._catalog_data = {'provenance': header.provenance}
                versions, default_version = header.versions, header.default_version
                self._pending_archive = raw
            else:
                self._source_index = ItemSourceIndex(json.loads(raw))
                self._catalog_data = self._source_index.data
                versions = self._catalog_data['versions']
                default_version = self._catalog_data.get('default_version')
            self.source_signature = signature
        except(OSError,ValueError,TypeError,KeyError,AttributeError):
            self._catalog_data = None
        selected=self.version.currentData();self.version.blockSignals(True);self.version.clear()
        if versions:
            for version in versions:self.version.addItem(VERSION_LABELS.get(version,'来源范围 '+version),version)
            target=selected or default_version;index=self.version.findData(target)
            if index<0 and selected is not None:self.version.addItem('原资料范围已不可用',selected);index=self.version.count()-1
            self.version.setCurrentIndex(max(0,index))
        self.version.blockSignals(False)
    def refresh(self,*_):
        self.reload_sources()
        usage = self.usage_filter.currentData()
        if self.filter_box is not None or usage == 'exchange':
            index = self.source_index
            data = index.data if index is not None else None
        else:
            data = self._catalog_data
        version = self.version.currentData()
        # Opening a source card loads pools, but only the node filter needs
        # those associations in the catalogue. Keep the grid stable on hover.
        source = (self.source_signature, version, self.filter_box is not None)
        packet = reference.packet(if_changed_since=self.catalog_packet_identity if source == self.catalog_source else None)
        if packet is not reference.PACKET_UNCHANGED:
            self.catalog_rows = _catalog_rows(data, version, packet)
            self.catalog_source = source
            self.catalog_packet_identity = packet['source_identity'] if packet is not None else None
        available = self.catalog_rows
        filters = {}
        if self.filter_box is not None:
            self._sync_filters(available)
            filters = dict(exchange=self.exchange.currentData(), kind=self.kind.currentData(),
                           category=self.category.currentData(), access=self.access.currentData(),
                           source_node=self.source_node.currentData())
        current=self.entries.currentItem();selected=current.data(Qt.ItemDataRole.UserRole)if current else None
        flags = relic_flags(self.run.state)
        inventory, self.kettle_quantity = inventory_reading(self.run.state, held_flags=flags)
        new_ids = {rid for rid in self.preview_ids if flags.get(rid) is not True}
        rows=None if available is None else _filter_rows(available,flags,self.search.text(),self.held.isChecked(),rarity=self.rarity.currentData(),previews=new_ids, **filters)
        if rows is not None and usage=='exchange':
            from rouge.ui.player_exchange_view import related_exchanges
            rows=[row for row in rows if data and related_exchanges(data,self.version.currentData(),row['id'])]
        elif rows is not None and usage=='sacrifice':
            rows=[row for row in rows if row['exchange'] is True]
        self.rows={r['id']:r for r in rows or[]}
        self.merge_kettles.setVisible(self.held.isChecked())
        render_key=repr((rows,self.kettle_quantity,self.merge_kettles.isChecked(),self.held.isChecked(),usage))
        if render_key != self.render_key:
            self.render_rows(rows, selected)
            self.render_key = render_key
        else:
            from rouge.ui.player_exchange_view import update_inventory_button
            update_inventory_button(self)
        card = self._hover_card
        if card is not None:
            if card.identity not in self.rows:
                card.dismiss()
            elif card.isVisible():
                card.install(self.rows[card.identity], self.version.currentData(), self.source_index, self.source_signature)
        complete=inventory['complete'] and not new_ids
        scope = '本局记录' if self.held.isChecked() else '收藏品目录'
        self.summary.setText('暂无收藏品资料'if rows is None else f'{scope} · 显示{self.entries.count()}项 · '+('持有清单已核对完整'if complete else'持有清单待核对'))
        from rouge.data_ref.relic_quantities import KETTLE
        if self.held.isChecked() and KETTLE in self.rows and self.rows[KETTLE]['held']:
            self.summary.setText(self.summary.text()+(' · 热水壶'+str(self.kettle_quantity)+'件'if self.kettle_quantity is not None else' · 热水壶重复件数未确认'))
        self.status.setText('暂无收藏品资料'if rows is None else f'匹配{len(rows)}种收藏品。悬停查看所属池，点击查看效果与取得条件。目录按所选资料范围显示。')
        if rows is not None and data is None:
            self.summary.setText(self.summary.text()+' · 公开图鉴暂不可用，仅显示固定说明')
            self.status.setText('公开图鉴暂不可用；下方只显示固定国服说明，未沿用旧的图鉴或掉落资料。'+self.status.text())
        if filters.get('access') or filters.get('source_node'):self.status.setText(self.status.text()+' 当前按来源说明筛选，不判断本局解锁、可选或必掉；未收录不表示没有取得途径。')

    def _sync_filters(self, available):
        nodes=list(dict.fromkeys(n for row in available or[]for n in row['source_nodes']))
        if [self.source_node.itemData(i)for i in range(1,self.source_node.count())]!=nodes:
            prior=self.source_node.currentData();self.source_node.blockSignals(True);self.source_node.clear();self.source_node.addItem('全部关联节点',None)
            for name in nodes:self.source_node.addItem(name,name)
            index=self.source_node.findData(prior)
            if prior is not None and index<0:self.source_node.addItem('原节点在此范围无资料',prior);index=self.source_node.count()-1
            self.source_node.setCurrentIndex(max(0,index));self.source_node.blockSignals(False)
        categories=list(dict.fromkeys(r['category'] for r in available or[] if r.get('category')))
        options=[self.category.itemData(i) for i in range(1,self.category.count())]
        if options!=categories:
            prior=self.category.currentData();self.category.blockSignals(True);self.category.clear();self.category.addItem('全部游戏内类别',None)
            for label in categories:self.category.addItem(label,label)
            index=self.category.findData(prior)
            if prior is not None and index<0:self.category.addItem('原类别在此范围无资料',prior);index=self.category.count()-1
            self.category.setCurrentIndex(max(0,index));self.category.blockSignals(False)

    def render_rows(self,rows,selected):
        from rouge.ui.view_catalog import relic_icon,relic_icon_note
        from rouge.data_ref.relic_quantities import KETTLE
        current=self.entries.currentItem();selected_copy=current.data(Qt.ItemDataRole.UserRole+1)or 0 if current else 0
        offset=self.entries.verticalScrollBar().value()
        self.entries.blockSignals(True);self.entries.clear()
        held_only = self.held.isChecked()
        merged = self.merge_kettles.isChecked()
        for row in rows or []:
            is_held_kettle = held_only and row['held'] and row['id'] == KETTLE
            quantity = self.kettle_quantity if is_held_kettle else None
            copies = quantity if quantity is not None and not merged else 1
            label = row['name']
            if is_held_kettle and quantity is None:
                label += '\n件数未确认'
            elif quantity is not None and quantity > 1 and merged:
                label += ' ×' + str(quantity)
            icon_id = row['icon'] or ''
            icon = relic_icon(icon_id)
            note = relic_icon_note(icon_id)
            status = '本页预读，待核对' if row.get('preview') else ('本局已确认' if row['held'] else '资料条目')
            tooltip = row['name']+' · '+RARITIES.get(row['rarity'],'未分档')+' · '+status+'\n'+row['usage']
            if note:
                tooltip += '\n' + note
            selected_index = min(selected_copy, copies - 1) if row['id'] == selected else None
            for copy_index in range(copies):
                item = QListWidgetItem(icon, label)
                item.setToolTip(tooltip)
                item.setData(Qt.ItemDataRole.UserRole, row['id'])
                item.setData(Qt.ItemDataRole.UserRole+1, copy_index)
                item.setData(Qt.ItemDataRole.UserRole+2, row['usage'])
                badges = ['本页预读'] if row.get('preview') else []
                if self.usage_filter.currentData() is not None:
                    badges.append(self.usage_filter.currentText())
                if badges:
                    item.setData(Qt.ItemDataRole.UserRole+3,' · '.join(badges))
                self.entries.addItem(item)
                if copy_index == selected_index:
                    self.entries.setCurrentItem(item)
        if selected not in self.rows:self.entries.setCurrentRow(-1)
        self.entries.verticalScrollBar().setValue(offset);self.entries.blockSignals(False);self.entries._selected(self.entries.currentItem());self.selected()
    def selected(self,*_):
        item=self.entries.currentItem();row=self.rows.get(item.data(Qt.ItemDataRole.UserRole))if item else None
        self.reference_button.setEnabled(row is not None)
        self.source_button.setEnabled(row is not None)
        from rouge.ui.player_exchange_view import update_inventory_button
        update_inventory_button(self)
        if not row:
            if self._detail is not None:
                self._detail.clear()
            self.reader.hide()
            return
        if self.sender()is self.entries:self.reader.show();self.splitter.setSizes([500,310])
        exchange='资料允许交换'if row['exchange']is True else'资料不允许交换'if row['exchange']is False else'交换资格未确认'
        evidence = ' · 本页预读，待核对' if row.get('preview') else ''
        text=row['name']+' · '+RARITIES.get(row['rarity'],'未分档')+evidence+'\n\n效果说明\n'+(row['usage']or'暂无说明')+'\n\n'+exchange+'；实际能否交换仍需对应事件条件。'
        doc=row.get('compendium')
        if doc:
            text=row['name']+' · '+(row.get('category')or'未分类')+evidence+'\n\n效果说明\n'+(row['usage']or'来源未说明')
            text+='\n\n取得与解锁\n'+(reference._plain(doc.get('unlockConditionText'))or'来源未列解锁条件；不等于本局已解锁。')
            if doc.get('obtainMethod'):text+='\n'+reference._plain(doc['obtainMethod'])
            text+='\n\n'+exchange+'；实际能否交换仍需对应事件条件。'
            if doc.get('description'):text+='\n\n藏品简介\n'+reference._plain(doc['description'])
            text+='\n\n说明来源：路标档案馆 · 拓展一图鉴。列出的分档效果不代表本局当前档位；持有、解锁与生效均需另行确认。'
        else:text+='\n\n说明来源：固定国服2026年10月16日；所选图鉴未确认收录此条，不能视为该范围完整说明。'
        from rouge.ui.view_catalog import relic_icon_note
        note=relic_icon_note(row['icon']or'')
        if note:text+='\n\n图片说明\n'+note
        from rouge.data_ref.relic_quantities import KETTLE
        if row['id']==KETTLE and row['held']:text+='\n\n本局重复件数\n'+(str(self.kettle_quantity)+'件（已核对的持有清单确认）'if self.kettle_quantity is not None else'件数未确认；单个资料条目不代表只持有一件。')
        if self.detail.toPlainText()!=text:self.detail.setPlainText(text)
    def open_selected(self):
        item=self.entries.currentItem()
        if item and item.data(Qt.ItemDataRole.UserRole)in self.rows:self.openReference.emit(item.data(Qt.ItemDataRole.UserRole))
    def open_sources(self):
        self.refresh();item=self.entries.currentItem()
        if item is None:return False
        self.hover_card.dismiss();self.hover_pending=item.data(Qt.ItemDataRole.UserRole);self.hover_copy=item.data(Qt.ItemDataRole.UserRole+1)or 0
        self.show_hover();self.hover_card.pin.setChecked(True)
        return self.hover_card.isVisible()
    def queue_hover(self,item):
        self.leave_timer.stop();self.hover_pending=item.data(Qt.ItemDataRole.UserRole);self.hover_copy=item.data(Qt.ItemDataRole.UserRole+1)or 0;self.hover_timer.start()
    def show_hover(self):
        row=self.rows.get(self.hover_pending)
        if row is None or not self.isVisible():return
        if not self.hover_card.install(row,self.version.currentData(),self.source_index,self.source_signature):return
        self.hover_card.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,bool(self.window().windowFlags()&Qt.WindowType.WindowStaysOnTopHint));self.hover_card.show()
        for i in range(self.entries.count()):
            entry = self.entries.item(i)
            if entry.data(Qt.ItemDataRole.UserRole) == row['id']:
                anchor = entry
                if entry.data(Qt.ItemDataRole.UserRole+1) == self.hover_copy:
                    break
        rect = self.entries.visualItemRect(anchor)
        point=self.entries.viewport().mapToGlobal(rect.topRight());area=self.screen().availableGeometry()
        self.hover_card.move(max(area.left(),min(point.x()+10,area.right()-self.hover_card.width()+1)),max(area.top(),min(point.y(),area.bottom()-self.hover_card.height()+1)))
    def leave_hover(self):
        card = self._hover_card
        if card is not None and not card.pinned and not card.underMouse():
            card.hide()
    def eventFilter(self,obj,event):
        if event.type()==QEvent.Type.Leave:self.hover_timer.stop();self.leave_timer.start()
        return super().eventFilter(obj,event)
    def hideEvent(self,event):
        self.preview_ids.clear()
        self.current_names.hide()
        self.hover_timer.stop();self.leave_timer.stop()
        if self._hover_card is not None:
            self._hover_card.hide()
        super().hideEvent(event)
    def closeEvent(self,event):self.dismiss_hover();super().closeEvent(event)
