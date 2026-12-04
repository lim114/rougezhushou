"""Whole-floor player map: game artwork, recorded floors and local node dossiers."""
from rouge.data_ref.map_seeds import placements
from rouge.data_ref.map_conditions import map_conditions
from rouge.data_ref.run_settings import difficulty_value
from rouge.storage.floor_resources import snapshot_entries, snapshot_text, snapshots
from rouge.ui.widgets.map_visuals import floor_background, node_sprite, node_style, zone_info
from functools import partial
from copy import deepcopy
import json
from PySide6.QtCore import Qt,QRectF,QPointF,QPoint,Signal,QTimer,QSize,QThreadPool
from PySide6.QtGui import QColor,QPainter,QPen,QImage,QPainterPath,QIcon,QPixmap
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QLabel,QTabBar,
    QPushButton,QScrollArea,QSplitter,QTreeWidget,QTreeWidgetItem,QPlainTextEdit,QComboBox,QToolButton,QLineEdit,QFormLayout,QMessageBox,QStackedLayout)
from rouge.data_ref.node_catalog import NodeQueryError
from rouge.ui.map_view import MapView


# Three decoded images cover the current, previous and upcoming artwork.


class PreviewMapView(MapView):
    nodeHovered=Signal(str,QPoint)
    def __init__(self):
        super().__init__();self.seed_marks={};self.background=QImage();self.filter_kind=None;self.overlay={};self.hover_id=None;self.frequencies=None;self.setMinimumSize(0,0)
        self._layout_key=None
        self._art_floor = None
        self._art_worker = QThreadPool(self)
        self._art_worker.setMaxThreadCount(1)
    def sprite_for(self,kind):
        return node_sprite(kind)
    def set_type_filter(self,kind):
        from rouge.ui.player_map_reference import overlay_rows
        self.filter_kind=kind;self.overlay=overlay_rows(self.graph,kind,self.frequencies)if kind else{};self.update()
    def set_map(self,graph,image=None,*,historical=False):
        _,floor=zone_info(graph)
        self.background = floor_background(floor)
        if floor != self._art_floor:
            self._art_floor = floor
            if floor and floor < 6:
                # Decode only the decoration. The observed graph still selects the floor.
                self._art_worker.tryStart(partial(floor_background, floor + 1))
        self._layout_key=None
        super().set_map(graph,None,historical=historical);self.set_type_filter(self.filter_kind)
    def _positions(self):
        canvas=QRectF(self.contentsRect()).adjusted(min(38,self.width()*.08),min(64,self.height()*.18),-min(38,self.width()*.08),-min(72,self.height()*.2));points={}
        if self.graph:
            rows=self.graph['grid']['rows'];cols=self.graph['grid']['cols']
            step=min(canvas.width()/max(1,cols-1),canvas.height()/max(1,rows-1),125)
            left=canvas.center().x()-(cols-1)*step/2;top=canvas.center().y()-(rows-1)*step/2
            points={n['id']:QPointF(left+n['col']*step,top+n['row']*step)for n in self.graph['nodes']}
        return QRectF(self.contentsRect()),points
    def icon_size(self,points):
        xs=sorted({round(p.x(),2)for p in points.values()})
        return min(60,max(28,min((b-a for a,b in zip(xs,xs[1:])),default=85)*.66))
    def _node_layout(self):
        key=(self.size(),self.contentsRect())
        if key!=self._layout_key:
            _,points=self._positions()
            self._layout_data=(points,self.icon_size(points),max(46,min(112,self._badge_width(points))))
            self._layout_key=key
        return self._layout_data
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        outline=QPainterPath();outline.addRoundedRect(QRectF(self.rect()),12,12);p.setClipPath(outline)
        p.fillRect(self.rect(),QColor('#0e1717'))
        if not self.background.isNull():p.drawImage(QRectF(self.rect()),self.background);p.fillRect(self.rect(),QColor(0,0,0,85))
        if not self.graph:
            p.setPen(QColor('#eff4f4'));p.drawText(self.rect(),Qt.AlignmentFlag.AlignCenter,'尚无本局地图记录\n后台读到地图后会自动显示');return
        points,size,width=self._node_layout()
        for a,b in self.graph.get('edges',[]):
            if a not in points or b not in points:continue
            path=QPainterPath(points[a]);mid=(points[a]+points[b])/2
            path.cubicTo(QPointF(mid.x(),points[a].y()),QPointF(mid.x(),points[b].y()),points[b])
            p.setPen(QPen(QColor(135,143,136,90),7,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap));p.drawPath(path)
            p.setPen(QPen(QColor(183,189,179,135),1.5));p.drawPath(path)
        font=self.font();font.setPointSize(9);p.setFont(font)
        current=self.graph.get('current_node');last=self.graph.get('last_confirmed_current_node')or current
        for node in self.graph['nodes']:
            point=points[node['id']];kind,note,evidence=node_style(node);overlay=self.overlay.get(node['id'],{})
            match = overlay.get('match')
            image_kind=self.filter_kind if match=='candidate'else kind;icon=self.sprite_for(image_kind)
            p.setOpacity(.22 if match=='excluded'else .7 if match=='candidate'else .64 if evidence=='template'else 1)
            if not icon.isNull():
                rect=QRectF(point.x()-size/2,point.y()-size/2,size,size)
                factor=min(rect.width()/icon.width(),rect.height()/icon.height());w,h=icon.width()*factor,icon.height()*factor
                p.drawImage(QRectF(point.x()-w/2,point.y()-h/2,w,h),icon)
            else:
                p.setPen(QPen(QColor('#acb9b3'),1.7));p.setBrush(QColor('#0c1415'));p.drawEllipse(point,6,6)
                if kind!='林间空地':p.setPen(QColor('#ffffff'));p.drawText(QRectF(point.x()-14,point.y()-12,28,24),Qt.AlignmentFlag.AlignCenter,'?')
            p.setOpacity(1)
            if match in('observed','template','candidate','history'):
                p.setPen(QPen(QColor('#ffd087')if match=='history'else QColor('#8cebd2'),1.7,Qt.PenStyle.DashLine if match=='candidate'else Qt.PenStyle.SolidLine));p.setBrush(Qt.BrushStyle.NoBrush);p.drawEllipse(point,size/2+7,size/2+7)
            if node['id']==self.selected:
                p.setPen(QPen(QColor('#ffffff'),2));p.setBrush(Qt.BrushStyle.NoBrush);p.drawEllipse(point,size/2+4,size/2+4)
            if node['id']==current and not self.historical or node['id']==last and(self.historical or not current):
                p.setPen(QPen(QColor('#ffcf79')if self.historical or not current else QColor('#a1ffd2'),2,Qt.PenStyle.DashLine if self.historical or not current else Qt.PenStyle.SolidLine))
                p.setBrush(Qt.BrushStyle.NoBrush);p.drawEllipse(point,size/2+9,size/2+9)
                p.drawText(QRectF(point.x()-55,point.y()-size/2-30,110,20),Qt.AlignmentFlag.AlignCenter,'最近位置'if self.historical or not current else'当前位置')
            label=kind or'类型未确认'
            if evidence=='template':label+='·模板'
            if match=='candidate':label='候选·'+self.filter_kind
            fixed=self.seed_marks.get(node['id'])
            if fixed:label='种子·'+fixed[0]
            badge=QRectF(point.x()-width/2,point.y()+size/2+2,width,20)
            p.fillRect(badge,QColor(0,0,0,145));p.setPen(QColor('#ffdb9f')if evidence=='history'else QColor('#f4f5f0'))
            p.drawText(badge,Qt.AlignmentFlag.AlignCenter,p.fontMetrics().elidedText(label,Qt.TextElideMode.ElideRight,int(width)-4))
            if not fixed and match=='candidate':
                row=overlay.get('frequency');label=f"历史 {row['frequency']:.1%}"if row else'历史比例未知'
                badge.translate(0,20);p.fillRect(badge,QColor(13,42,35,220));p.setPen(QColor('#bef6e3'));p.drawText(badge,Qt.AlignmentFlag.AlignCenter,label)
    def _hit(self,point):
        points,size,_=self._node_layout()
        hits=[((p-point).manhattanLength(),key)for key,p in points.items()if QRectF(p.x()-size/2-5,p.y()-size/2-7,size+10,size+35).contains(point)]
        return min(hits)[1]if hits else None
    def mouseMoveEvent(self,event):
        node_id=self._hit(event.position());self.setCursor(Qt.CursorShape.PointingHandCursor if node_id else Qt.CursorShape.ArrowCursor)
        if node_id!=self.hover_id:self.hover_id=node_id;self.nodeHovered.emit(node_id or'',event.globalPosition().toPoint())
    def leaveEvent(self,event):
        self.hover_id=None;self.nodeHovered.emit('',QPoint());super().leaveEvent(event)

class MapPanel(QWidget):
    statisticsRequested=Signal(object,object)
    def __init__(self,owner,*,statistics_source=None,page_owner=None):
        super().__init__();self.owner=owner;self.page_owner=page_owner;self.statistics_source=statistics_source;self.epoch=None;self.graphs={};self.floor_selections={};self.entry_readings={};self.selected_zone=None;self.rows={};self.selected_reference=None;self.reading_key=None;self.reference_popup=None;self.reference_binding=None
        from rouge.ui.flow_layout import FlowLayout
        from rouge.ui.player_shop_images import ShopImagePage
        self.shop_store=getattr(owner.run, 'shop_images', None)
        self.shop_records=()
        self.pages=QStackedLayout(self)
        self.floor_page=QWidget();self.pages.addWidget(self.floor_page)
        self.shop_page=ShopImagePage(page_owner);self.pages.addWidget(self.shop_page)
        self.previous_page=QPushButton('<');self.next_page=QPushButton('>')
        for button,label,step in ((self.previous_page,'上一张地图或商店原图',-1),
                                  (self.next_page,'下一张地图或商店原图',1)):
            button.setFixedSize(28,28);button.setAutoDefault(False)
            button.setAccessibleName(label);button.setToolTip(label)
            button.setStyleSheet('QPushButton{border-radius:14px;}')
            button.clicked.connect(partial(self.flip_page,step))
        body=QVBoxLayout(self.floor_page);body.setContentsMargins(5,0,5,5);body.setSpacing(5)
        head=QHBoxLayout();self.floors=QTabBar();self.floors.setExpanding(False);self.floors.setAccessibleName('本局已记录楼层');head.addWidget(self.floors,1)
        self.floors.setObjectName('mapFloorTabs');self.floors.setDrawBase(False);self.floors.setStyleSheet('#mapFloorTabs::tab{background:#e6e6e9;color:#64686b;border:0;border-radius:12px;padding:5px 12px;margin:2px;}#mapFloorTabs::tab:selected{background:#30323a;color:#f7f7f8;}')
        self.zoom=QComboBox();self.zoom.addItems(['适应窗口','放大125%','放大150%','放大200%'])
        self.details_toggle=QPushButton('节点资料');self.details_toggle.setCheckable(True);body.addLayout(head)
        self.finder_toggle=QPushButton('地图工具');self.finder_toggle.setCheckable(True);head.addWidget(self.finder_toggle)
        self.statistics_button=QPushButton('历史统计');self.statistics_button.setVisible(statistics_source is not None);head.addWidget(self.statistics_button);self.statistics_button.clicked.connect(lambda:self.statisticsRequested.emit(self.view.graph,self.view.selected))
        self.finder=QWidget();finder=QVBoxLayout(self.finder);finder.setContentsMargins(0,0,0,0);body.addWidget(self.finder);self.finder.hide();self.finder_toggle.toggled.connect(self.finder.setVisible)
        seed_row=QHBoxLayout()
        self.seed=QLineEdit();self.seed.setPlaceholderText('公开地图种子');self.seed.setClearButtonEnabled(True)
        self.seed_status=QLabel();self.seed_status.setWordWrap(True)
        seed_row.addWidget(self.seed);seed_row.addWidget(self.seed_status,1);finder.addLayout(seed_row)
        self.latest_position=QPushButton('回到最近已读位置');self.latest_position.clicked.connect(self.focus_latest_position)
        controls=QWidget();tools=FlowLayout(controls);self.scope_toggle=QPushButton('地图说明');self.scope_toggle.setCheckable(True)
        for control in(self.zoom,self.details_toggle,self.latest_position,self.scope_toggle):tools.addWidget(control)
        finder.addWidget(controls)
        find=QFormLayout();find.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows);find.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.node_query=QLineEdit();self.node_query.setMaxLength(100);self.node_query.setPlaceholderText('查找类型、位置或已读名称');self.node_query.setStyleSheet('QLineEdit{color:#28332e;background:white;border:1px solid #d2d9d5;border-radius:7px;padding:5px;}');self.node_results=QComboBox();self.node_results.setMinimumContentsLength(10);self.node_results.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon);self.find_node=QPushButton('定位节点');found=QWidget();found_row=QHBoxLayout(found);found_row.setContentsMargins(0,0,0,0);found_row.addWidget(self.node_results,1);found_row.addWidget(self.find_node);find.addRow(self.node_query,found);finder.addLayout(find);self.find_node.clicked.connect(self.locate_found_node)
        self.information=QWidget();information=QVBoxLayout(self.information);information.setContentsMargins(0,0,0,0);self.status=QLabel();self.status.setWordWrap(True);information.addWidget(self.status);self.information.hide();self.scope_toggle.toggled.connect(self.information.setVisible)
        read_row=QFormLayout();read_row.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows);self.read_scope=QComboBox()
        for label,key in(('查找全部记录',None),('只查已读或历史类型','read'),('只查模板固定类型','fixed'),('只查尚待确认类型','unknown')):self.read_scope.addItem(label,key)
        self.coverage_notice=QLabel();self.coverage_notice.setWordWrap(True);read_row.addRow(self.read_scope,self.coverage_notice);finder.addLayout(read_row)
        from rouge.ui.player_resource_strip import ResourceStrip
        self.resources=ResourceStrip(owner.run.state);body.addWidget(self.resources)
        self.floor_resources=QLabel();self.floor_resources.setWordWrap(True);information.addWidget(self.floor_resources);self.context_notice=QLabel();self.context_notice.setWordWrap(True);body.addWidget(self.context_notice)
        row=QHBoxLayout();self.filter_notice=QLabel();self.filter_notice.setWordWrap(True);row.addWidget(self.filter_notice,1);self.clear_filter=QPushButton('显示所有类型');self.clear_filter.clicked.connect(lambda:self.set_type_filter(None));row.addWidget(self.clear_filter);body.addLayout(row);self.clear_filter.hide();self.filter_notice.hide()
        self.split=QSplitter();self.scroll=QScrollArea();self.scroll.setFrameShape(QScrollArea.Shape.NoFrame);self.scroll.setWidgetResizable(True);self.view=PreviewMapView();self.scroll.setWidget(self.view);self.split.addWidget(self.scroll)
        self.palette=QWidget();self.palette.setObjectName('mapNodePalette');self.palette.setStyleSheet('#mapNodePalette{background:#e5e9e6;border:0;border-radius:12px;} QToolButton{border:0;background:transparent;border-radius:18px;} QToolButton:checked{background:#658979;}')
        palette_layout=FlowLayout(self.palette);palette_layout.setContentsMargins(6,3,6,3);self.type_buttons={}
        for kind in ('秘境行商','诡意行商','误入奇境','狭路相逢','不期而遇'):
            button=QToolButton();button.setFixedSize(44,44);button.setIcon(QIcon(QPixmap.fromImage(self.view.sprite_for(kind))))
            button.setIconSize(QSize(36,36));button.setCheckable(True);button.setToolTip(kind+'：在助手地图查看对应位置和历史节点比例');button.setAccessibleName('地图类型筛选：'+kind);button.clicked.connect(lambda checked=False,k=kind:self.set_type_filter(k if checked else None));palette_layout.addWidget(button);self.type_buttons[kind]=button
        finder.addWidget(self.palette)
        self.drawer=QWidget();right=QVBoxLayout(self.drawer);right.setContentsMargins(6,0,0,0);self.title=QLabel('请选择地图节点');self.title.setWordWrap(True);right.addWidget(self.title)
        self.entry_search=QLineEdit();self.entry_search.setMaxLength(100);self.entry_search.setPlaceholderText('筛选所选节点的事件或作战名称');self.entry_search.setStyleSheet('QLineEdit{color:#28332e;background:white;border:1px solid #d2d9d5;border-radius:7px;padding:5px;}');right.addWidget(self.entry_search)
        self.entry_count=QLabel();self.entry_count.setWordWrap(True);right.addWidget(self.entry_count)
        self.entries=QTreeWidget();self.entries.setHeaderHidden(True);right.addWidget(self.entries,2)
        self.detail=QPlainTextEdit();self.detail.setReadOnly(True);right.addWidget(self.detail,2)
        self.open_button=QPushButton('打开完整资料');self.open_button.setEnabled(False);right.addWidget(self.open_button)
        self.split.addWidget(self.drawer);self.split.setSizes([700,300]);self.drawer.hide();body.addWidget(self.split,1)
        legend=QLabel('实色：画面所见　半透明：模板固定　?：待读取　比例：历史统计。点节点查看本局记录。');legend.setWordWrap(True);information.addWidget(legend);body.insertWidget(2,self.information)
        self.pinned_floor = None
        self.floors.tabBarClicked.connect(self.choose_floor)
        self.floors.currentChanged.connect(self.choose_floor)
        self.floors.currentChanged.connect(self.show_floor);self.zoom.currentIndexChanged.connect(self.change_zoom);self.view.nodeSelected.connect(self.select_interactive)
        self.details_toggle.toggled.connect(self.drawer.setVisible);self.entries.currentItemChanged.connect(self.read_entry);self.open_button.clicked.connect(self.open_entry)
        self.entry_search.textChanged.connect(lambda _text:self.selected(self.view.selected))
        from rouge.ui.player_map_hover import NodeHoverCard
        self.hover_card=NodeHoverCard(self);self.hover_card.entryRequested.connect(self.open_hover_entry);self.hover_pending=None
        self.hover_timer=QTimer(self);self.hover_timer.setSingleShot(True);self.hover_timer.setInterval(180);self.hover_timer.timeout.connect(self.show_hover)
        self.leave_timer=QTimer(self);self.leave_timer.setSingleShot(True);self.leave_timer.setInterval(220);self.leave_timer.timeout.connect(self.leave_hover)
        self.view.nodeHovered.connect(self.queue_hover);self.hover_card.entered.connect(self.leave_timer.stop);self.hover_card.left.connect(self.leave_timer.start)
        if self.statistics_source is not None:self.statistics_source.changed.connect(self.refresh_statistics)
        companion=owner.compact_window
        if companion is not None:
            companion.game_overlay.kindChanged.connect(self.set_type_filter)
            self.set_type_filter(companion.game_overlay.kind)
            self.seed.setText(companion.game_overlay.seed)
        self.seed.textChanged.connect(self.update_seed)
        self.refresh()
        apply_search=partial(self.update_node_finder,rebuild=False)
        self.node_query.textChanged.connect(apply_search)
        self.read_scope.currentIndexChanged.connect(apply_search)
    def update_seed(self):
        code=self.seed.text().strip()
        marks=placements(code,self.view.graph)
        self.view.seed_marks=marks
        self.view.update()
        sources='、'.join(dict.fromkeys(source for _,source in marks.values()))
        self.seed_status.setText(('种子固定 · '+sources if marks else '暂无该种子核实记录') if code else '')
        bar=self.owner.compact_window
        if bar is not None and bar.game_overlay.seed!=code:
            bar.game_overlay.seed=code
            bar.game_overlay.seed_run=self.owner.run.state['id']
            bar.game_overlay.tick()

    def refresh_statistics(self):
        if self.isVisible():self.refresh()
    def set_type_filter(self,kind):
        for name,button in self.type_buttons.items():button.setChecked(name==kind)
        self.view.set_type_filter(kind)
        self.filter_notice.setText(('正在查看：'+kind)if kind else'')
        self.filter_notice.setVisible(bool(kind))
        self.clear_filter.setVisible(bool(kind))
        companion=self.owner.compact_window
        if companion is not None:companion.game_overlay.set_kind(kind)
    def queue_hover(self,node_id,point):
        self.hover_timer.stop();self.leave_timer.stop()
        if not node_id:self.hover_pending=None;self.leave_timer.start();return
        self.hover_pending=(node_id,point);self.hover_timer.start()
    def leave_hover(self):
        if not self.hover_card.pinned and not self.hover_card.underMouse():self.hover_card.hide()
    def show_hover(self):
        if not self.hover_pending or not self.view.graph:return
        node_id,point=self.hover_pending;graph=self.view.graph;binding=(self.epoch,graph.get('zone_id'),graph.get('template_id'),node_id)
        if not self.hover_card.install(binding,graph,node_id,self.owner.run.state.get('config',{}),self.view):return
        area=self.screen().availableGeometry();self.hover_card.resize(self.hover_card.sizeHint().boundedTo(area.size()))
        self.hover_card.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,bool(self.window().windowFlags()&Qt.WindowType.WindowStaysOnTopHint));self.hover_card.show()
        self.hover_card.move(max(area.left(),min(point.x()+22,area.right()-self.hover_card.width())),max(area.top(),min(point.y()+12,area.bottom()-self.hover_card.height())))
    def open_hover_entry(self,node_id,kind,identity):
        from rouge.ui.player_map_reference import node_dossier
        try:dossier=node_dossier(self.view.graph,node_id,self.owner.run.state.get('config',{}))or{}
        except (NodeQueryError, OSError, UnicodeError, json.JSONDecodeError):return False
        names=('rows','history_observed_event_rows')if kind=='event'else('battle_rows','history_observed_battle_rows')if kind=='battle'else()
        if not any(row.get('id')==identity for name in names for row in dossier.get(name,[])):return False
        self.hover_card.dismiss();self.view.select_node(node_id)
        self.entry_search.clear()
        for i in range(self.entries.topLevelItemCount()):
            group=self.entries.topLevelItem(i)
            for j in range(group.childCount()):
                item=group.child(j);key=item.data(0,Qt.ItemDataRole.UserRole)
                if key and key[1:]==(kind,identity):group.setExpanded(True);self.entries.setCurrentItem(item);return True
        return False
    def hideEvent(self,event):
        suspended=self.window().property('playerSuspended')
        self.hover_timer.stop()
        if not suspended:self.hover_card.dismiss()
        switching=self.page_owner is not None and self.page_owner.reference_window.switching
        if not suspended and not switching:self.close_reference()
        super().hideEvent(event)
    def refresh(self):
        epoch=self.owner.run.state['id'];old_key=self.selected_zone
        if self.statistics_source is not None:self.view.frequencies=self.statistics_source.index
        if epoch!=self.epoch:
            if self.epoch is not None:self.seed.clear()
            self.pinned_floor = None
            self.close_reference()
            self.floor_selections.clear();self.entry_readings.clear();self.reading_key=None;blocked=self.entry_search.blockSignals(True);self.entry_search.clear();self.entry_search.blockSignals(blocked);old_key=None;self.epoch=epoch;self.selected_zone=None;self.view.set_map(None)
        graphs=dict(self.owner.run.state.get('maps',{}));original=self.owner.map_view
        if original.graph and original.graph.get('template_id')==(graphs.get(original.graph.get('zone_id'))or{}).get('template_id'):
            graphs[original.graph['zone_id']]=original.graph
        self.graphs=deepcopy(graphs)
        self.latest_position.setEnabled(self.latest_position_key()is not None)
        finder=self.update_node_finder();self.floors.blockSignals(True)
        while self.floors.count():self.floors.removeTab(0)
        floor_indices={}
        for key,graph,name,floor in finder.zones:
            i=self.floors.addTab('第'+'一二三四五六'[floor-1]+'层'if floor else name);self.floors.setTabData(i,key);self.floors.setTabToolTip(i,name)
            floor_indices[key]=i
        current=floor_indices.get((original.graph or{}).get('zone_id'),0 if floor_indices else -1)
        if self.pinned_floor not in floor_indices:self.pinned_floor = None
        preferred = self.pinned_floor or (old_key if not original.graph or original.historical else None)
        self.floors.setCurrentIndex(floor_indices.get(preferred,current));self.floors.blockSignals(False);self.show_floor()
        self.refresh_shop_images()

    def refresh_shop_images(self):
        self.shop_records=self.shop_store.records() if self.shop_store is not None else ()
        if self.shop_page.record not in self.shop_records:
            self.shop_page.show_record(None)
            self.pages.setCurrentWidget(self.floor_page)
        self.update_page_buttons()

    def page_position(self):
        if self.shop_page.record is not None:
            return max(1,self.floors.count())+self.shop_records.index(self.shop_page.record)
        return max(0,self.floors.currentIndex())

    def update_page_buttons(self):
        position=self.page_position()
        self.previous_page.setEnabled(position>0)
        self.next_page.setEnabled(position+1<max(1,self.floors.count())+len(self.shop_records))

    def flip_page(self, step):
        floors=max(1,self.floors.count())
        destination=self.page_position()+step
        if not 0<=destination<floors+len(self.shop_records):return
        if destination<floors:
            self.shop_page.show_record(None)
            self.floors.setCurrentIndex(destination)
            self.pages.setCurrentWidget(self.floor_page)
        else:
            self.hover_timer.stop();self.leave_timer.stop();self.hover_pending=None;self.hover_card.dismiss()
            self.shop_page.show_record(self.shop_records[destination-floors])
            self.pages.setCurrentWidget(self.shop_page)
        self.update_page_buttons()

    def choose_floor(self, index):
        zone = self.floors.tabData(index)
        current = (self.owner.map_view.graph or {}).get('zone_id')
        self.pinned_floor = zone if zone != current else None
        self.update_page_buttons()
    def update_node_finder(self,*_,rebuild=True):
        from rouge.ui.player_map_find import NodeFinder
        previous=self.node_results.currentData();self.node_results.blockSignals(True);self.node_results.clear()
        if rebuild:
            self.node_finder=NodeFinder(self.graphs)
            c=self.node_finder.counts;self.coverage_notice.setText(f"本局已保存{len(self.graphs)}个区域：已读或历史类型{c['read']}处，模板固定{c['fixed']}处，尚待确认{c['unknown']}处。只筛查找列表，不改变地图候选。")
        finder=self.node_finder
        for row in finder.find(self.node_query.text(),self.read_scope.currentData()):self.node_results.addItem(row['label'],row['key'])
        i=self.node_results.findData(previous)
        if i>=0:self.node_results.setCurrentIndex(i)
        self.node_results.blockSignals(False);self.find_node.setEnabled(self.node_results.count()>0)
        self.node_results.setToolTip('只查找本局保存的地图位置；已读名称须直接关联到该节点。搜索不到不表示未生成。')
        return finder
    def locate_found_node(self):
        key=self.node_results.currentData()
        if not key:return False
        zone,template,node=key;g=self.graphs.get(zone)
        if not g or g.get('template_id')!=template or not any(n['id']==node for n in g['nodes']):return False
        index=next((i for i in range(self.floors.count())if self.floors.tabData(i)==zone),None)
        if index is None:return False
        self.floors.setCurrentIndex(index);self.view.select_node(node);return True
    def latest_position_key(self):
        original=self.owner.map_view;g=original.graph
        if not g:return None
        saved=self.graphs.get(g.get('zone_id'));node=g.get('current_node')or g.get('last_confirmed_current_node')
        if not saved or saved.get('template_id')!=g.get('template_id')or not any(n['id']==node for n in saved.get('nodes',[])):return None
        return (g['zone_id'],g['template_id'],node)
    def focus_latest_position(self):
        self.refresh();key=self.latest_position_key()
        if not key:return False
        index=next((i for i in range(self.floors.count())if self.floors.tabData(i)==key[0]),None)
        if index is None:return False
        self.floors.setCurrentIndex(index);self.view.select_node(key[2])
        self.pinned_floor = None
        return True
    def show_floor(self,*_):
        if self.view.graph:
            old=(self.view.graph.get('zone_id'),self.view.graph.get('template_id'));self.floor_selections[old]=self.view.selected
        index=self.floors.currentIndex();key=self.floors.tabData(index)if index>=0 else None
        graph=self.graphs.get(key);original=self.owner.map_view;self.selected_zone=key
        row=next((r for r in reversed(snapshots(self.owner.run.state))if r['zone_id']==key and r.get('template_id')==(graph or{}).get('template_id')),None);snapshot_note=snapshot_text(row);self.floor_resources.setText(snapshot_note)
        if ((self.view.graph or{}).get('zone_id'),(self.view.graph or{}).get('template_id'))!=(key,(graph or{}).get('template_id')):
            self.hover_timer.stop();self.leave_timer.stop();self.hover_pending=None;self.hover_card.dismiss()
        historical=not(graph and original.graph and key==original.graph.get('zone_id')and graph.get('template_id')==original.graph.get('template_id')and not original.historical)
        if historical and graph:
            self.resources.set_rows([{**entry,'note':snapshot_note}for entry in snapshot_entries(row)]if row else[{'key':'unread','name':'该层资源','value':'未记录','note':snapshot_note}])
            self.resources.setAccessibleName('所选历史地图资源；缺记录不借用本局最近值')
        else:
            self.resources.refresh(self.owner.run.state);self.resources.setAccessibleName('本局最近已读资源；未读不代表零；不是历史层当时数量')
        self.context_notice.setText(('历史地图 · '+('资源为该图最后一次读取记录，其它未读'if row else'该图当时资源未记录'))if historical and graph else'最近已读地图 · 资源为本局最近读值'if graph else'尚无地图记录；等待后台读取')
        saved=self.floor_selections.get((key,(graph or{}).get('template_id')))
        self.view.blockSignals(True);self.view.set_map(graph,historical=historical);self.update_seed()
        if graph and saved in {n['id']for n in graph['nodes']}:self.view.select_node(saved)
        self.view.blockSignals(False);self.selected(self.view.selected)
        name,_=zone_info(graph);self.status.setText(name+(' · 本局历史记录'if historical else' · 最近读取')if graph else'等待地图读取，随后自动显示。')
        config=self.owner.run.state.get('config',{});grade=difficulty_value(config.get('difficulty'))
        squad=config.get('squad',{}).get('name');squad=squad if isinstance(squad,str) and squad else'未读'
        self.status.setText(self.status.text()+f'　保密等级 {grade if grade is not None else "未读"} · 分队 {squad}')
        self.context_notice.setToolTip(self.status.text()+'\n'+self.floor_resources.text())
        self.change_zoom()
        if self.hover_card.isVisible():
            binding=self.hover_card.binding
            if not graph or not binding or binding[:3]!=(self.epoch,graph.get('zone_id'),graph.get('template_id')):self.hover_card.dismiss()
            else:self.hover_card.install(binding,graph,binding[-1],self.owner.run.state.get('config',{}),self.view,force=True)
        self.check_reference()
    def change_zoom(self,*_):
        old=self.view.size()
        scale=(1,1.25,1.5,2)[self.zoom.currentIndex()];self.scroll.setWidgetResizable(scale==1)
        if scale!=1:
            self.view.resize(max(600,int(self.scroll.viewport().width()*scale)),max(330,int(self.scroll.viewport().height()*scale)))
            # Qt Image Viewer v6.11.2, Copyright (C) 2022 The Qt Company Ltd.
            # BSD-3-Clause; licenses/qt-image-viewer-BSD-3-Clause.txt.
            for bar,factor in((self.scroll.horizontalScrollBar(),self.view.width()/old.width()),(self.scroll.verticalScrollBar(),self.view.height()/old.height())):
                bar.setValue(int(factor*bar.value()+(factor-1)*bar.pageStep()/2))
    def select_interactive(self,node_id):
        if node_id:self.pinned_floor = self.selected_zone
        self.selected(node_id)
        if node_id:self.details_toggle.setChecked(True)
    def selected(self,node_id):
        from rouge.ui import player_map_reference as model
        from rouge.engine.map_reporting import format_node,location
        self.remember_entry_reading();graph=self.view.graph
        if self.reference_popup is not None and self.reference_binding[:4]!=(self.epoch,(graph or{}).get('zone_id'),(graph or{}).get('template_id'),node_id):self.close_reference()
        self.reading_key=((graph or{}).get('zone_id'),(graph or{}).get('template_id'),node_id)
        reading=self.entry_readings.get(self.reading_key,{})
        blocked=self.entry_search.blockSignals(True);self.entry_search.setText(reading.get('query',''));self.entry_search.blockSignals(blocked)
        keep=reading.get('selected');query=self.entry_search.text().strip().casefold()
        self.entries.blockSignals(True);self.entries.clear();self.entries.blockSignals(False);self.rows={};self.selected_reference=None;self.open_button.setEnabled(False)
        self.entry_count.setText('选择节点查看资料。')
        if not graph or not node_id:
            self.title.setText('请选择地图节点');self.detail.setPlainText('点击图标查看事件、奖励与作战；可切换已记录楼层。');return
        node=next(n for n in graph['nodes']if n['id']==node_id);kind,note,basis=node_style(node)
        self.title.setText(location(node,graph['grid']['rows'])+' · '+(kind or'类型未确认')+(' · '+note if basis=='history'else''))
        try:dossier=model.node_dossier(graph,node_id,self.owner.run.state.get('config',{}))
        except (NodeQueryError, OSError, UnicodeError, json.JSONDecodeError) as error:
            self.detail.setPlainText('节点资料尚不能读取：'+str(error));return
        if dossier is None:
            self.detail.setPlainText(format_node(graph,node_id,historical=self.view.historical)+'\n\n节点类型：待确认。')
            self.detail.verticalScrollBar().setValue(reading.get('scroll',0)if keep is None else 0);return
        groups=[('事件候选','event',dossier['rows']),('作战预览','battle',dossier['battle_rows']),('功能说明','function',dossier['function_rows']),('已读历史事件','event',dossier['history_observed_event_rows']),('已读历史作战','battle',dossier['history_observed_battle_rows']),('已列条件排除的事件（不是候选）','event',dossier.get('excluded_event_candidates',[]))]
        chosen=None
        total=sum(len(rows)for _,_,rows in groups);shown=0
        for label,kind,rows in groups:
            full_count=len(rows);rows=[row for row in rows if not query or query in(row.get('title')or row.get('node_type')or'').casefold()]
            if not rows:continue
            shown+=len(rows);root=QTreeWidgetItem([label+(f'（{len(rows)}/{full_count}）'if query else f'（{len(rows)}）')]);root.setData(0,257,label);self.entries.addTopLevelItem(root)
            for row in rows:
                key=(label,kind,row.get('id')or row.get('node_type'));item=QTreeWidgetItem([row.get('title')or row.get('node_type')or'功能节点']);item.setToolTip(0,item.text(0));item.setData(0,Qt.ItemDataRole.UserRole,key);root.addChild(item);self.rows[key]=row
                if key==keep:chosen=item
        self.detail.setPlainText(format_node(graph,node_id,historical=self.view.historical))
        if chosen:self.entries.setCurrentItem(chosen)
        expanded=reading.get('expanded',{})
        for i in range(self.entries.topLevelItemCount()):
            root=self.entries.topLevelItem(i);label=root.data(0,257);root.setExpanded(expanded.get(label,not label.startswith('已列条件排除')))
        self.detail.verticalScrollBar().setValue(reading.get('scroll',0)if chosen or keep is None else 0)
        self.entry_count.setText(f'节点资料 {shown} / {total}')
        # Only synchronize the owning current map; historical-floor reading never rebinds it.
        if self.owner.map_view.graph and graph.get('zone_id')==self.owner.map_view.graph.get('zone_id')and graph.get('template_id')==self.owner.map_view.graph.get('template_id'):self.owner.map_view.select_node(node_id)

    def remember_entry_reading(self):
        if not self.reading_key or not all(isinstance(value,str)and value for value in self.reading_key):return
        expanded={}
        for i in range(self.entries.topLevelItemCount()):
            root=self.entries.topLevelItem(i);label=root.data(0,257)
            expanded[label]=root.isExpanded()
        previous=self.entry_readings.get(self.reading_key,{})
        self.entry_readings[self.reading_key]={'query':self.entry_search.text(),'selected':self.selected_reference,
            'expanded':{**previous.get('expanded',{}),**expanded},'scroll':self.detail.verticalScrollBar().value()}

    def read_entry(self,*_):
        item=self.entries.currentItem();key=item.data(0,Qt.ItemDataRole.UserRole)if item else None;row=self.rows.get(key)
        self.selected_reference=key if row else None;self.open_button.setEnabled(bool(row and key[1]in('event','battle')))
        if self.reference_popup is not None and self.reference_binding!=self.reader_binding():self.close_reference()
        if not row:return
        from rouge.ui.player_node_information import node_information_text
        graph=self.view.graph or {};context=map_conditions(graph,self.owner.run.state.get('config',{}))
        entry={'kind':key[1],'record':row,'history_context_reference':self.view.historical or key[0].startswith('已读历史')}
        context['entry_mode']='content'if entry['history_context_reference']else'natural'
        node=next((n for n in graph.get('nodes',[])if n['id']==self.view.selected),{})
        observed=node.get('observed_type');context['node_type']=observed if observed and not observed.startswith('未知')else node.get('template_type')
        text=node_information_text(entry,context=context)
        if key[0].startswith('已列条件排除'):text='【不属于本节点当前资料候选】\n排除依据：'+str(row.get('reason')or'请查看已列条件')+'\n这是固定目录的条件对照，不能替代当前服务器规则或证明其它层必定出现。\n\n'+text
        self.detail.setPlainText(text)
    def open_entry(self):
        binding=self.reader_binding();key=self.selected_reference
        self.refresh()
        if binding!=self.reader_binding():return False
        row=self.rows.get(key)
        if not row:return False
        self.close_reference()
        from rouge.ui.player_map_reader import make_reader
        popup=make_reader(key[1],row,self,historical=self.view.historical or key[0].startswith('已读历史'),config=self.owner.run.state.get('config',{}),page_owner=self.page_owner)
        if popup is not None:
            self.reference_popup=popup;self.reference_binding=binding
            if self.page_owner is not None:
                from functools import partial
                popup.prepare=partial(self.prepare_reference,popup)
                return self.page_owner.present(popup)
            popup.setWindowFlag(Qt.WindowType.Tool,True);popup.show()
            area=self.screen().availableGeometry();popup.move(max(area.left(),min(self.mapToGlobal(QPoint(20,20)).x(),area.right()-popup.width()+1)),max(area.top(),min(self.mapToGlobal(QPoint(20,20)).y(),area.bottom()-popup.height()+1)))
            return True
        notice=QMessageBox(self)
        notice.setWindowTitle('资料入口')
        notice.setText('暂时无法打开这份精确资料，可手动查看完整目录。')
        open_catalog=notice.addButton('打开完整目录',QMessageBox.ButtonRole.AcceptRole)
        notice.addButton('取消',QMessageBox.ButtonRole.RejectRole)
        notice.exec()
        if notice.clickedButton() is not open_catalog:return False
        # The user may have changed the selected node while the dialog was open.
        self.refresh()
        if binding!=self.reader_binding():return False
        if key[1]=='battle':self.owner.show_catalog_battle(row['id'])
        elif key[1]=='event':self.owner.show_source_catalog_event(row['id'])
        else:return False
        self.owner.show();self.owner.raise_();self.owner.activateWindow()
        return True

    def reader_binding(self):
        graph=self.view.graph or{}
        return (self.epoch,graph.get('zone_id'),graph.get('template_id'),self.view.selected,self.selected_reference)

    def close_reference(self):
        popup=self.reference_popup;self.reference_popup=None
        self.reference_binding=None
        if popup is not None:
            if self.page_owner is None:popup.close()
            else:self.page_owner.reference_window.discard(popup,fallback=self.page_owner.map_popup)

    def prepare_reference(self,popup):
        self.refresh()
        return self.reference_popup is popup

    def check_reference(self):
        if self.reference_popup is None:return
        from rouge.ui.player_reference_window import ToolPage
        if not isinstance(self.reference_popup,ToolPage)and not self.reference_popup.isVisible()and not self.reference_popup.property('playerSuspended'):self.close_reference();return
        if self.reference_binding!=self.reader_binding():self.close_reference();return
        node_binding=getattr(self.reference_popup,'node_reference_binding',None)
        if node_binding is not None:
            from rouge.data_ref.current_node_readers import recheck
            if recheck(node_binding)is None:self.close_reference();return
        panel=self.reference_popup.panel
        if hasattr(panel,'refresh_reference')and panel.refresh_reference()is False:self.close_reference()
        elif self.selected_reference[1]=='battle':
            historical = self.view.historical or self.selected_reference[0].startswith('已读历史')
            panel.set_run_context({} if historical else self.owner.run.state)
