"""One verified exploration overlay owns drawing, input regions and node cards."""
from rouge.data_ref.map_prediction import map_data
from rouge.ui.widgets.map_visuals import node_sprite
import time
from PySide6.QtGui import QCursor
from rouge.data_ref.map_seeds import placements
from PySide6.QtCore import QObject,QTimer,Qt,QPointF,QPoint,QRect,QSize,QEvent,Signal
from PySide6.QtGui import QPainter,QColor,QPen,QRegion,QPixmap,QIcon,QFontMetrics
from PySide6.QtWidgets import QWidget,QApplication,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QToolButton,QPushButton,QScrollArea

TYPE_KINDS=('秘境行商','诡意行商','误入奇境','狭路相逢','不期而遇','作战','紧急作战','险路恶敌','得偿所愿','安全的角落','应急助力','失与得','先行一步','“居民”据点','命运所指','曲折密道','险路小径','险路尽头','羽瞰点')

def registered_rows(graph,kind,frequencies):
    """Bind a public floor/distance bucket to one confirmed template position."""
    from rouge.ui.player_map_reference import overlay_rows
    rows=overlay_rows(graph,kind,frequencies)
    template=next((t for t in map_data()['templates']if t['id']==graph.get('template_id')and t['zone_id']==graph.get('zone_id')),None)
    positions={n['id']:n for n in template['nodes']}if template else{}
    for node in graph['nodes']:
        fixed=positions.get(node['id']);mapped=bool(graph.get('status')=='matched'and fixed and
            (node.get('row'),node.get('col'),node.get('distance'))==(fixed['row'],fixed['col'],fixed['distance'])and
            sum(n['id']==node['id']for n in graph['nodes'])==1)
        rows[node['id']]['position_mapped']=mapped
        if not mapped:rows[node['id']]['frequency']=None
    return rows

def frequency_text(row):
    return '—'if row is None else '0%'if row['frequency']==0 else f"{row['frequency']:.2%}"

def battle_targets(node):
    """A node kind is not a stage identity; only its bound title/variant opens URLs."""
    from urllib.parse import quote
    from rouge.data_ref.catalog import catalog
    from rouge.data_ref.tomimi_reference import target
    content=node.get('content')or node.get('remembered_content')or{}
    if content.get('kind')!='battle' or content.get('source')!='same_frame_selected_node':return {}
    sid=content.get('variant_id');stage=catalog()['stages'].get(sid)
    if not stage or stage['name']!=content.get('title'):return {}
    result={'enemy':{'stage_id':sid,'name':stage['name'],'provider':'PRTS',
        'url':'https://prts.wiki/w/'+quote(stage['code']+'_'+stage['name'],safe='_')+'#'+quote('敌方情报')}}
    tomimi=target({'id':sid,'stage':stage})
    if tomimi:result['map']=tomimi
    return result

class OverlaySurface(QWidget):
    def __init__(self,parent,controller):
        flags=Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint|Qt.WindowType.WindowTransparentForInput|Qt.WindowType.WindowDoesNotAcceptFocus
        super().__init__(parent,flags);self.controller=controller;self.data=None;self.rows={};self.kind=None;self.frequencies=None
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground);self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setProperty('playerVisibility','ephemeral');self.setWindowTitle('地图历史频率')
    def paintEvent(self,event):
        if not self.data:return
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        label_font=self.font();label_font.setPixelSize(11);p.setFont(label_font);p.setPen(QColor('#e5eeee'));strip=self.controller.interaction.strip.geometry()
        p.drawText(QRect(strip.left()-4,strip.top()-22,strip.width()+8,18),Qt.AlignmentFlag.AlignCenter,'历史频率')
        p.setFont(self.frequency_font);count=0
        for identity,x,y in self.data['points']:
            fixed=self.data['fixed'].get(identity)
            if fixed:
                rect=QRect(round(x)-74,round(y)+24,148,25)
                p.fillRect(rect,QColor('#203d39'));p.setPen(QColor('#a9ffe2'))
                p.drawText(rect,Qt.AlignmentFlag.AlignCenter,'种子固定 · '+fixed[0])
                continue
            row=self.rows.get(identity)
            if not row or row['match']!='candidate' or row['frequency']is None:continue
            size=max(24,min(44,self.height()*.055));icon=node_sprite(self.kind)
            if not icon.isNull():
                p.setOpacity(.85);p.drawImage(QRect(round(x-size/2),round(y-size/2),round(size),round(size)),icon);p.setOpacity(1)
            text=frequency_text(row['frequency']);caption=self.data['label_rects'][identity]
            p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(13,22,25,245));p.drawRoundedRect(caption.adjusted(-4,-2,4,2),8,8)
            tx=caption.center().x()-p.fontMetrics().horizontalAdvance(text)/2;ty=caption.center().y()+(p.fontMetrics().ascent()-p.fontMetrics().descent())/2
            p.setPen(QColor(0,0,0,190));p.drawText(QPointF(tx+1.5,ty+1.5),text)
            p.setPen(QColor(255,255,255));p.drawText(QPointF(tx,ty),text);count+=1
        self.controller.painted(count)

class RoundPanel(QWidget):
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing);p.setBrush(QColor(35,48,54,225));p.setPen(QPen(QColor(166,185,188,140),1));radius=self.width()/2 if self.width()<80 else 14;p.drawRoundedRect(self.rect().adjusted(1,1,-1,-1),radius,radius)

class NodeCard(RoundPanel):
    def __init__(self,parent,controller):
        super().__init__(parent);self.controller=controller;self.binding=None;self.content_key=None
        self.setCursor(Qt.CursorShape.ArrowCursor)
        self.setObjectName('gameNodeCard');self.setStyleSheet('#gameNodeCard QLabel{color:#f4f7f7;background:transparent;border:0;} #gameNodeCard QPushButton,#gameNodeCard QToolButton{color:#eef5f5;background:rgba(255,255,255,15);border:1px solid rgba(205,225,225,50);border-radius:7px;padding:7px;} #gameNodeCard QPushButton:hover,#gameNodeCard QToolButton:hover{background:rgba(255,255,255,40);} #gameNodeCard QPushButton:disabled{color:#849093;}')
        self.body=QVBoxLayout(self);self.body.setContentsMargins(18,16,18,16);self.body.setSpacing(14)
        self.heading=QLabel('历史频率 · 路标Wiki');self.heading.setStyleSheet('font-size:12pt;font-weight:600;')
        heading=QHBoxLayout();heading.addWidget(self.heading,1)
        self.close_button=QToolButton();self.close_button.setText('×');self.close_button.setToolTip('关闭节点卡');self.close_button.setAccessibleName('关闭节点卡')
        self.close_button.clicked.connect(lambda:controller.dismiss_card('close_button'));heading.addWidget(self.close_button);self.body.addLayout(heading)
        self.date=QLabel();self.body.addWidget(self.date);self.evidence=QLabel();self.evidence.setWordWrap(True);self.body.addWidget(self.evidence)
        self.cells=QWidget();self.grid=QGridLayout(self.cells);self.grid.setContentsMargins(0,4,0,4);self.grid.setHorizontalSpacing(20);self.grid.setVerticalSpacing(18)
        for i in range(3):self.grid.setColumnStretch(i,1)
        self.types_scroll=QScrollArea();self.types_scroll.setWidgetResizable(True);self.types_scroll.setFrameShape(QScrollArea.Shape.NoFrame);self.types_scroll.setWidget(self.cells)
        self.types_scroll.setStyleSheet('QScrollArea,QWidget{background:transparent;border:0;} QScrollBar:vertical{background:transparent;width:4px;} QScrollBar::handle:vertical{background:#67777c;border-radius:2px;min-height:24px;} QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical{height:0;}');self.body.addWidget(self.types_scroll);self.values={}
        self.chosen=None
        self.events_title=QLabel();self.body.addWidget(self.events_title)
        self.events_scroll=QScrollArea();self.events_scroll.setWidgetResizable(True)
        self.events_scroll.setStyleSheet('QScrollArea,QScrollArea>QWidget>QWidget{background:transparent;border:0;} QScrollBar:vertical{width:6px;}')
        self.body.addWidget(self.events_scroll)
        self.buttons=QWidget();row=QHBoxLayout(self.buttons);row.setContentsMargins(0,0,0,0);self.enemy=QPushButton('敌方情报');self.map=QPushButton('地图');row.addWidget(self.enemy);row.addWidget(self.map);self.body.addWidget(self.buttons)
        self.enemy.clicked.connect(lambda:controller.open_web('enemy'));self.map.clicked.connect(lambda:controller.open_web('map'))
        self.stage_notice=QLabel();self.body.addWidget(self.stage_notice)
        bottom=QHBoxLayout();self.source=QToolButton();self.source.setText('来源');self.source.setCheckable(True);bottom.addWidget(self.source);bottom.addStretch();self.more=QPushButton('更多');bottom.addWidget(self.more);self.body.addLayout(bottom)
        self.details=QLabel();self.details.setWordWrap(True);self.details.hide();self.body.addWidget(self.details)
        self.source.toggled.connect(self.show_source);self.more.clicked.connect(controller.open_more);self.hide()
    def paintEvent(self,event):
        super().paintEvent(event)
        if self.controller.pending_card is not None:
            self.controller.record('card_painted',node_id=self.controller.card_node,latency_ms=(time.perf_counter()-self.controller.pending_card)*1000);self.controller.pending_card=None
    def show_source(self,value):
        self.details.setVisible(value);self.adjustSize();self.controller.place_card();self.controller.record('source_expanded',expanded=value)
    def install(self,binding,graph,node,frequencies):
        from rouge.ui.player_map_reference import candidate_types,type_match
        fixed=self.controller.current['fixed'].get(node['id'])
        config=self.controller.owner.run.state.get('config',{})
        types=(fixed[0],) if fixed else candidate_types(node);rows={kind:registered_rows(graph,kind,frequencies)[node['id']]for kind in types};targets=battle_targets(node)
        key=(binding,self.parentWidget().height(),types,fixed,repr(config),repr(node.get('content')),repr(graph.get('conditions')),repr(rows),node.get('observed_type'),node.get('template_type'),node.get('remembered_type'),repr(targets),frequencies.identity)
        self.binding=binding
        if key==self.content_key:return
        from rouge.ui.player_map_hover import candidate_events
        self.chosen=None
        self.events=candidate_events(graph,node['id'],config,fixed)
        self.events_title.setText('候选事件 · 公开样本占比' if self.events else '候选事件 · 暂无资料')
        body=QWidget();grid=QGridLayout(body);grid.setContentsMargins(0,0,0,0)
        for i,(identity,button) in enumerate(self.events.items()):
            grid.addWidget(button,i//2,i%2)
            button.clicked.connect(lambda checked=False,k=identity:self.read_event(k))
        self.events_scroll.setWidget(body);self.events_scroll.setVisible(bool(self.events))
        self.events_scroll.setFixedHeight(min(310,grid.sizeHint().height()+6))
        self.content_key=key;self.values={}
        while self.grid.count():self.grid.takeAt(0).widget().deleteLater()
        evidence='已读类型'if node.get('observed_type')in types else'模板固定'if node.get('template_type')else'候选类型'
        if node.get('remembered_type'):evidence+=' · 原为'+node['remembered_type']
        self.evidence.setText('种子固定 · '+fixed[1] if fixed else evidence)
        for i,kind in enumerate(types):
            row=rows[kind];value=frequency_text(row['frequency'])
            if row['match']=='candidate'and not row['position_mapped']:value='暂无资料'
            elif row['match']!='candidate':value='已读'if row['match']=='observed'else'模板固定'if row['match']=='template'else'本局记录'
            if fixed:value='种子固定'
            cell=QWidget();layout=QVBoxLayout(cell);layout.setContentsMargins(0,0,0,0);layout.setSpacing(6)
            picture=QLabel();picture.setAlignment(Qt.AlignmentFlag.AlignCenter);image=node_sprite(kind)
            if not image.isNull():picture.setPixmap(QPixmap.fromImage(image).scaled(34,34,Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
            else:picture.hide()
            layout.addWidget(picture)
            label=QLabel(kind);label.setAlignment(Qt.AlignmentFlag.AlignCenter);layout.addWidget(label);rate=QLabel(value);rate.setAlignment(Qt.AlignmentFlag.AlignCenter);rate.setStyleSheet('font-size:12pt;font-weight:700;');layout.addWidget(rate);self.grid.addWidget(cell,i//3,i%3);cell.show();self.values[kind]=value
        if not types:self.grid.addWidget(QLabel('暂无资料'),0,0)
        self.grid.invalidate();self.grid.activate();self.types_scroll.setFixedHeight(min(280,self.grid.sizeHint().height()+4))
        meta=frequencies.metadata or{};self.date.setText('统计更新 '+meta.get('updatedAt','—')[:10]);self.details.setText('路标Wiki · '+meta.get('sourceSchemaVersion','—')+'\n同层、距入口最短步数相同的全部节点记录；不按本局候选重新分配。')
        self.targets=targets;battle=any('作战'in kind or kind in('险路恶敌','险路尽头')for kind in types)
        self.buttons.setVisible(battle)
        self.enemy.setEnabled('enemy'in self.targets);self.map.setEnabled('map'in self.targets)
        tip=''if self.targets else'关卡待确认：请先在游戏中查看该节点详情'
        self.enemy.setToolTip(tip);self.map.setToolTip(tip or('暂无对应地图网页'if'map'not in self.targets else''))
        self.stage_notice.setText('关卡待确认'if battle and not self.targets else'地图暂无资料'if battle and'map'not in self.targets else'');self.stage_notice.setVisible(bool(self.stage_notice.text()))
        self.setFixedWidth(398)
        self.body.activate()
        excess=self.sizeHint().height()-self.parentWidget().height()+24
        if excess>0 and self.events:self.events_scroll.setFixedHeight(max(96,self.events_scroll.height()-excess))
        self.adjustSize()

    def read_event(self,identity):
        from rouge.ui.toolbar_readers import open_event
        binding=self.binding
        self.controller.tick()
        if self.binding!=binding or identity not in self.events:return
        self.chosen=identity,self.events[identity].text()
        self.controller.reading_event=(binding,self.controller.owner.map_overlay_reference['captured_at'],self.chosen)
        self.controller.selectedNodeChanged.emit()
        open_event(self.controller.companion,self.chosen)

class InteractionSurface(QWidget):
    def __init__(self,parent,controller):
        flags=Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint|Qt.WindowType.WindowStaysOnTopHint
        super().__init__(parent,flags);self.controller=controller;self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground);self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating);self.setWindowTitle('地图节点交互');self.setProperty('playerVisibility','ephemeral')
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.strip=RoundPanel(self);layout=QVBoxLayout(self.strip);layout.setContentsMargins(5,12,5,12)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QScrollArea.Shape.NoFrame);scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff);scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setStyleSheet('QScrollArea,QWidget{background:transparent;border:0;} QToolButton{background:transparent;border:0;border-radius:22px;} QToolButton:checked{background:rgba(210,240,225,45);} QToolButton:hover{background:rgba(210,240,225,25);}')
        body=QWidget();buttons=QVBoxLayout(body);buttons.setContentsMargins(0,0,0,0);buttons.setSpacing(12);self.buttons={}
        for kind in TYPE_KINDS:
            button=QToolButton();button.setFixedSize(44,44);button.setIcon(QIcon(QPixmap.fromImage(node_sprite(kind))));button.setIconSize(QSize(38,38));button.setCheckable(True);button.setToolTip(kind+' · 历史频率');button.setAccessibleName('叠加类型：'+kind);button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.clicked.connect(lambda checked=False,k=kind:controller.set_kind(k if checked else None));buttons.addWidget(button);self.buttons[kind]=button
        buttons.addStretch();scroll.setWidget(body);layout.addWidget(scroll);self.card=NodeCard(self,controller)
    def paintEvent(self,event):
        if not self.controller.current:return
        p=QPainter(self);p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor(0,0,0,1))
        for rect in self.controller.current['label_rects'].values():p.drawRect(rect.adjusted(-4,-4,4,4))
    def register(self,data):
        self.setGeometry(data['rect']);self.strip.setGeometry(round(self.width()*.014),round(self.height()*.24),54,min(360,round(self.height()*.4)))
        region=QRegion(self.strip.geometry())
        for rect in data['label_rects'].values():region|=QRegion(rect.adjusted(-4,-4,4,4))
        if self.card.isVisible():
            region|=QRegion(self.card.geometry())
        for _,x,y in data['points']:
            region-=QRegion(QRect(round(x)-12,round(y)-12,25,25),QRegion.RegionType.Ellipse)
        if self.mask()!=region:self.setMask(region)
        self.show();self.update()
    def mousePressEvent(self,event):
        # Presses ignored by the card or type strip bubble here; they must not
        # open a node caption hidden underneath.
        if event.button()==Qt.MouseButton.LeftButton and self.childAt(event.position().toPoint())is None:
            identity=self.controller.hit(event.position())
            self.controller.record('node_pressed',x=event.position().x(),y=event.position().y(),hit=identity)
            if identity:self.controller.open_node(identity)

class GameMapOverlay(QObject):
    """One interface owns registration, pixels, input regions, card and navigation."""
    selectedNodeChanged=Signal()
    kindChanged=Signal(object)
    mousePressed=Signal(object)
    wheelRequested=Signal(object)
    def __init__(self,companion,owner,*,statistics_source=None):
        super().__init__(companion);self.companion=companion;self.owner=owner;self.statistics_source=statistics_source;self.enabled=False;self.kind=None;self.current=None;self.pending_paint=None;self.pending_card=None;self.card_node=None;self.view=None
        self.reading_event=None
        self.seed='';self.seed_run=owner.run.state['id']
        self.hover=None;self.blocked=None;self.left_at=None;self.prepared=False
        self.hover_timer=QTimer(self);self.hover_timer.setInterval(16)
        self.hover_timer.setTimerType(Qt.TimerType.PreciseTimer);self.hover_timer.timeout.connect(self.track_pointer)
        self.wheelRequested.connect(self.scroll_card,Qt.ConnectionType.QueuedConnection)
        self.surface=OverlaySurface(companion,self);self.interaction=InteractionSurface(companion,self);self.card=self.interaction.card
        from rouge.ui.player_map_reference import default_frequencies
        self.frequencies=statistics_source.index if statistics_source is not None else default_frequencies();self.surface.frequencies=self.frequencies
        if statistics_source is not None:statistics_source.changed.connect(self.refresh_statistics)
        self.timer=QTimer(self);self.timer.setInterval(500);self.timer.timeout.connect(self.tick);self.timer.start()
        self.focus_return_timer=QTimer(self);self.focus_return_timer.setSingleShot(True);self.focus_return_timer.setInterval(80);self.focus_return_timer.timeout.connect(self.return_game_focus)
        self.mouse_listener=None;self.mousePressed.connect(self.outside_click,Qt.ConnectionType.QueuedConnection)
        QApplication.instance().installEventFilter(self)
    def record(self,action,**fields):
        audit=self.owner.session_recorder
        if audit is not None:audit.event('map_overlay_interaction',action=action,**fields)
    def refresh_statistics(self):
        self.frequencies=self.statistics_source.index;self.surface.frequencies=self.frequencies;self.card.content_key=None;self.tick()
    def set_enabled(self,value):self.enabled=bool(value);self.tick()
    def set_kind(self,value):
        if value==self.kind:return
        self.kind=value;self.pending_paint=time.perf_counter();self.kindChanged.emit(value)
        for name,button in self.interaction.buttons.items():button.setChecked(name==value)
        self.record('type_selected',kind=value);self.tick()
    def painted(self,count):
        if self.pending_paint is not None:
            self.record('percentages_painted',kind=self.kind,latency_ms=(time.perf_counter()-self.pending_paint)*1000,count=count);self.pending_paint=None
    def tick(self):
        self.current=None;c=self.companion;reference=self.owner.map_overlay_reference
        audit=self.owner.session_recorder;started=time.perf_counter();decision={'reason':'disabled'if not self.enabled else'reference_or_companion_unavailable'}
        if self.enabled and reference and not self.owner.closing and c.hidden_windows is None:
            snapshot=c.game_binding.api.read(c.game_binding.target())
            # A user's click may activate this overlay; showing it never does.
            if snapshot and snapshot.get('foreground_hwnd')==int(self.interaction.winId()):
                snapshot={**snapshot,'foreground_on_game':True}
                decision['foreground_scope']='overlay_interaction'
            proof=self.owner.vision.overlay
            now=time.time()
            if proof is not None:
                decision.update(proof.diagnostics)
                if not snapshot or not snapshot['active'] or not snapshot['foreground_on_game']:
                    decision['reason']='window_not_eligible'
                elif proof.run_id!=self.owner.run.state['id']:
                    decision['reason']='run_changed'
                elif (proof.target['hwnd'],proof.target['pid'])!=tuple(snapshot['key']):
                    decision['reason']='window_changed'
                elif proof.captured_at!=reference['captured_at'] or proof.generation!=self.owner.vision.stats['generation']:
                    decision['reason']='registration_changed'
                elif not 0<=now-proof.captured_at<=30:
                    decision['reason']='reference_expired'
                elif not 0<=now-proof.current_at<=2:
                    decision['reason']='current_frame_expired'
                elif tuple(snapshot['physical_client'][2:])!=(proof.rect[2]-proof.rect[0],proof.rect[3]-proof.rect[1]):
                    decision['reason']='geometry_changed'
                elif decision['reason']=='eligible':
                    area=snapshot['logical_client']
                    self.current=dict(graph=reference['observation']['map'],rect=area,
                        points=[(key,x*area.width(),y*area.height()) for key,x,y in proof.points],
                        scope='fresh_pixels_registered_map')
        if not self.current:
            self.hover_timer.stop();self.hover=self.blocked=None
            self.surface.hide();self.surface.data=None;self.dismiss_card(decision['reason']);self.interaction.hide()
        else:
            self.snapshot=snapshot
            graph=self.current['graph'];saved=self.owner.run.state.get('maps',{}).get(graph['zone_id'])or{}
            if saved.get('template_id')==graph['template_id']and saved.get('captured_at')==reference['captured_at']:self.current['graph']=saved
            graph=self.current['graph'];h,w=proof.shape;x0,y0,x1,y1=proof.rect;area=self.current['rect'];labels={}
            visible={n['id']for n in reference['observation']['map']['nodes']if n.get('visible')is True}
            self.current['points']=[p for p in self.current['points']if p[0]in visible]
            visible.intersection_update(p[0]for p in self.current['points'])
            for node in graph['nodes']:
                box=node.get('label_box')
                if box and node['id']in visible:
                    x=round((min(p[0]for p in box)*w-x0)*area.width()/(x1-x0));y=round((min(p[1]for p in box)*h-y0)*area.height()/(y1-y0))
                    u=round((max(p[0]for p in box)*w-x0)*area.width()/(x1-x0));v=round((max(p[1]for p in box)*h-y0)*area.height()/(y1-y0));labels[node['id']]=QRect(x,y,u-x,v-y)
            if self.seed_run!=self.owner.run.state['id']:self.seed=''
            self.current['fixed']=placements(self.seed,graph)
            if not self.hover_timer.isActive():
                if QApplication.platformName()=='windows':
                    import pynput.mouse  # Load the backend before dwell, without installing a listener.
                self.hover_timer.start()
            self.current['label_rects']=labels;self.surface.data=self.current;self.surface.kind=self.kind
            self.surface.rows=registered_rows(graph,self.kind,self.frequencies)if self.kind else{}
            font = self.surface.font()
            font.setBold(True)
            font.setPointSizeF(12)
            self.surface.frequency_font = font
            metrics = QFontMetrics(font, self.surface)
            icon_size = max(24, min(44, area.height() * .055))
            for identity, x, y in self.current['points']:
                row = self.surface.rows.get(identity)
                if identity in labels or not row or row['match'] != 'candidate' or row['frequency'] is None:
                    continue
                width = max(80, metrics.horizontalAdvance(frequency_text(row['frequency'])) + 12)
                labels[identity] = QRect(round(x-width/2), round(y+icon_size/2+3), width, metrics.height()+4)
            self.surface.setGeometry(self.current['rect']);self.surface.show();self.surface.update()
            if self.card_node:
                key=(self.owner.run.state['id'],graph['zone_id'],graph['template_id'],self.card_node)
                node=next((n for n in graph['nodes']if n['id']==self.card_node),None)
                if node and self.card.binding==key and any(p[0]==self.card_node for p in self.current['points']):self.card.install(key,graph,node,self.frequencies);self.place_card()
                else:self.dismiss_card('node_scope_changed')
            self.interaction.register(self.current)
        if audit is not None:audit.overlay({**decision,'evaluation_ms':(time.perf_counter()-started)*1000},did_show=self.surface.isVisible(),enabled=self.enabled,kind=self.kind)
    def hit(self,point):
        # Only captions are input regions; node icons stay with the game.
        position=QPoint(round(point.x()),round(point.y()))
        labels=[key for key,rect in self.current['label_rects'].items()if rect.adjusted(-4,-4,4,4).contains(position)]if self.current else[]
        return labels[0]if len(labels)==1 else None
    def track_pointer(self):
        point=self.interaction.mapFromGlobal(QCursor.pos())
        pressed=bool(QApplication.mouseButtons() & Qt.MouseButton.LeftButton)
        if QApplication.platformName()=='windows':
            from ctypes import windll
            pressed=bool(windll.user32.GetAsyncKeyState(1)&0x8000)
        self.dwell(point,time.monotonic(),pressed)

    def dwell(self,point,now,pressed):
        if self.card_node and self.card.geometry().contains(point):
            self.left_at=None;self.hover=None
            return
        radius=max(20,self.interaction.height()*.042)
        identity=next((k for k,x,y in self.current['points']
                       if (point.x()-x)**2+(point.y()-y)**2<=radius**2),None) or self.hit(point)
        if identity!=self.blocked:self.blocked=None
        if pressed and identity:self.blocked=identity
        if self.card_node and identity!=self.card_node:
            if self.left_at is None:self.left_at=now
            elif now-self.left_at>=.24:self.dismiss_card('pointer_left')
        else:self.left_at=None
        if not identity or identity in (self.blocked,self.card_node):
            self.hover=None
            return
        graph=self.current['graph']
        key=(self.owner.run.state['id'],graph['zone_id'],graph['template_id'],identity)
        if self.hover!=key:
            self.hover=key;self.entered=now;self.prepared=False
        elif now-self.entered>=.25:
            self.open_node(identity)
        elif not self.prepared and not self.card_node and now-self.entered>=.05:
            # Decode illustrations during dwell. Keep the card hidden and input unbound.
            self.prepared=True
            node=next(n for n in graph['nodes'] if n['id']==identity)
            self.card.install(key,graph,node,self.frequencies)
            self.card.binding=None

    def scroll_card(self,reading):
        binding,local,delta=reading
        if binding!=self.card.binding:return
        scroll=self.card.events_scroll if self.card.events and local.y()>=self.card.events_title.y() else self.card.types_scroll
        bar=scroll.verticalScrollBar()
        bar.setValue(bar.value()-round(delta*48/120))

    def open_node(self,identity):
        started=time.perf_counter();self.tick()
        if not self.current or not any(k==identity for k,_,_ in self.current['points']):return
        self.hover=self.left_at=None
        self.pending_card=started
        graph=self.current['graph'];node=next(n for n in graph['nodes']if n['id']==identity)
        self.card_node=identity;binding=(self.owner.run.state['id'],graph['zone_id'],graph['template_id'],identity)
        self.card.install(binding,graph,node,self.frequencies);self.card.show();self.place_card()
        if self.mouse_listener is None and QApplication.platformName()=='windows':
            from pynput.mouse import Listener,Button
            def click(x,y,button,pressed,injected):
                if pressed and button==Button.left and self.card.binding is not None:self.mousePressed.emit((self.card.binding,x,y))
            def wheel(message,data):
                if message!=0x020A:return
                binding,left,top,width,height,scale,holes=self.wheel_bounds
                x,y=data.pt.x-left,data.pt.y-top
                if 0<=x<width and 0<=y<height and all((x-hx)**2+(y-hy)**2>(13*scale)**2 for hx,hy in holes):
                    from ctypes import c_short
                    self.wheelRequested.emit((binding,QPoint(round(x/scale),round(y/scale)),c_short(data.mouseData>>16).value))
                    listener.suppress_event()
            listener=Listener(on_click=click,suppress=False,win32_event_filter=wheel)
            self.mouse_listener=listener;self.mouse_listener.start();self.mouse_listener.wait()
            self.record('mouse_listener_started',listener_id=id(self.mouse_listener))
        self.selectedNodeChanged.emit()
        self.record('card_shown',node_id=identity,latency_ms=(time.perf_counter()-started)*1000)
    def place_card(self):
        if not self.current or not self.card_node:return
        _,x,y=next(p for p in self.current['points']if p[0]==self.card_node)
        right=round(x)+48;left=round(x)-48-self.card.width()
        top=max(12,min(round(y)-80,self.interaction.height()-self.card.height()-12))
        limit=self.interaction.width()-self.card.width()-12
        choices=[max(78,min(limit,v)) for v in (right,left)]
        def covered(start):
            rect=QRect(start,top,self.card.width(),self.card.height()).adjusted(-13,-13,13,13)
            return sum(rect.contains(round(cx),round(cy)) for _,cx,cy in self.current['points'])
        self.card.move(min(choices,key=covered),top)
        px,py,w,_=self.snapshot['physical_client'];scale=w/self.interaction.width()
        self.wheel_bounds=(self.card.binding,px+self.card.x()*scale,py+self.card.y()*scale,
                           self.card.width()*scale,self.card.height()*scale,scale,
                           [((x-self.card.x())*scale,(y-self.card.y())*scale) for _,x,y in self.current['points']])
        self.interaction.register(self.current)
    def dismiss_card(self,reason='dismissed'):
        if self.card.isVisible():self.record('card_dismissed',reason=reason,node_id=self.card_node)
        selected=self.card_node is not None
        if selected:
            self.blocked=self.card_node;self.left_at=None;self.card.chosen=None
        self.card.hide();self.card_node=None;self.card.binding=None;self.pending_card=None
        if selected:self.selectedNodeChanged.emit()
        if self.mouse_listener is not None:
            listener=self.mouse_listener;self.mouse_listener=None;listener.stop();listener.join()
            self.record('mouse_listener_stopped',listener_id=id(listener),reason=reason)
        if self.current is not None:self.interaction.register(self.current)
    def outside_click(self,reading):
        binding,x,y=reading
        if not self.card.isVisible()or binding!=self.card.binding:return
        client=self.current['rect'];physical=self.snapshot['physical_client'];point=QPoint(round((x-physical[0])*client.width()/physical[2]),round((y-physical[1])*client.height()/physical[3]))
        caption=any(rect.adjusted(-4,-4,4,4).contains(point)for rect in self.current['label_rects'].values())
        if not self.card.geometry().contains(point)and not self.interaction.strip.geometry().contains(point)and not caption:
            self.dismiss_card('outside_click')
    def return_game_focus(self):
        snapshot=self.companion.game_binding.api.read(self.companion.game_binding.target())
        if (not snapshot or not snapshot.get('cursor_on_game')
                or snapshot.get('foreground_hwnd')!=int(self.interaction.winId())
                or QApplication.platformName()!='windows'):
            return
        from ctypes import windll
        from ctypes.wintypes import HWND
        accepted=bool(windll.user32.SetForegroundWindow(HWND(snapshot['key'][0])))
        self.record('game_focus_returned',accepted=accepted,reason='pointer_returned_to_game')
    def eventFilter(self,widget,event):
        if widget is self.interaction and event.type()==QEvent.Type.Leave:
            self.focus_return_timer.start()
        elif widget is self.interaction and event.type()==QEvent.Type.Enter:
            self.focus_return_timer.stop()
        if event.type()==QEvent.Type.KeyPress and event.key()==Qt.Key.Key_Escape and self.card.isVisible()and isinstance(widget,QWidget)and widget.window()in QApplication.topLevelWidgets():
            if widget is self.interaction or self.interaction.isAncestorOf(widget)or widget is self.companion or self.companion.isAncestorOf(widget):
                self.dismiss_card('escape');return True
        return False
    def open_web(self,kind):
        if not self.current or not self.card_node:return
        target=self.card.targets.get(kind)
        if target:
            from rouge.ui.player_reference_links import open_overlay_web
            self.record('web_open',provider=target.get('provider','Tomimi'));open_overlay_web(self.companion,target,self.current['rect'])
    def open_more(self):
        if not self.current or not self.card_node:return
        graph=self.current['graph'];identity=self.card_node
        from rouge.ui.player_map_hover import NodeHoverCard
        from types import SimpleNamespace
        if self.view is None:
            self.view=SimpleNamespace(sprite_for=node_sprite,historical=False,frequencies=self.frequencies);self.more_card=NodeHoverCard(self.companion);self.more_card.entryRequested.connect(self.open_entry)
        self.more_binding=self.card.binding
        self.view.frequencies=self.frequencies;self.view.historical=False
        self.more_card.install(self.card.binding,graph,identity,self.owner.run.state.get('config',{}),self.view)
        self.more_card.show();self.more_card.move(self.card.mapToGlobal(QPoint(0,0)))
    def open_entry(self,node_id,kind,identity):
        if self.owner.run.state['id']!=self.more_binding[0]:return False
        self.companion.open_map();panel=self.companion.map_popup.panel
        for i in range(panel.floors.count()):
            zone=panel.floors.tabData(i)
            if zone==self.more_binding[1]and panel.graphs[zone].get('template_id')==self.more_binding[2]:
                panel.floors.setCurrentIndex(i);return panel.open_hover_entry(node_id,kind,identity)
        return False
    def close(self):
        self.hover_timer.stop();self.timer.stop();self.focus_return_timer.stop();self.current=None;self.dismiss_card('window_closed')
        QApplication.instance().removeEventFilter(self);self.surface.close();self.interaction.close()
        if self.view:self.more_card.close()
