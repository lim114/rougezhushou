"""Native player assistant and explicit diagnostic workspaces."""
# Paint the actual dock before loading the reference and calculation pages.
def prepare_dock():
    from rouge.ui.web_host import ensure_rouge_scheme_registered
    ensure_rouge_scheme_registered()
    import sys
    from PySide6.QtWidgets import QApplication
    from rouge.ui.player_compact import CompactAssistant
    app=QApplication(sys.argv)
    dock=CompactAssistant()
    dock.show()
    app.processEvents()
    return app,dock


if __name__=='__main__':
    startup=prepare_dock()


from rouge.core.constants import NORMAL_GRADES
from rouge.data_ref.map_conditions import map_conditions
from rouge.data_ref.run_settings import difficulty_value
from rouge.ui.player_compact import CompactAssistant
from rouge.storage.note_store import NoteStore
from rouge.ui.player_reference_notes import open_reference as open_note_reference
import json
import os
import sys
import threading
import time
import win32gui
from pathlib import Path
from PySide6.QtCore import QObject, Signal, Qt, QTimer,QSignalBlocker,QSettings
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QComboBox, QPlainTextEdit, QCheckBox, QListWidgetItem, QSplitter,QScrollArea)
from rouge.core import vision_protocol as protocol
from rouge.ui.vision_client import VisionClient
from rouge.platform.win32_windows import list_game_windows
from rouge.data_ref.catalog import catalog,operator_profiles,stage_previews
from rouge.data_ref.operator_summary import format_operator_observation
from rouge.storage.account_cache import AccountCache
from rouge.storage.run_state import RunState
from rouge.data_ref.record_flags import active_record
from rouge.data_ref.relic_matching import mechanics,matches
from rouge.data_ref.offline_scope import active_effects,partition
from rouge.platform.credentials import save_key
from rouge.platform.desktop_backend import DesktopBackend
from rouge.ui.ui_state import replace_text,calculation_batch
from rouge.ui.view_catalog import (enemy_groups,skill_icon,
                           SubjectPicture,PROFESSIONS,ENEMY_TIERS)

from rouge.engine.relic_history import apply_relic_history_notice

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / 'local-settings.json'
OPERATOR_STATE=ROOT/'.local/operator-state.json'
RUN_STATE=ROOT/'.local/run-state.json'

class Events(QObject):
    error = Signal(str, str)
    chunk = Signal(str)
    chat_done = Signal(bool)
    desktop_state = Signal(object)

from rouge.ui.numeric_control import number

def whole_page_visible(bar):
    return bool(bar and any(popup and popup.panel.isVisible()
                            for popup in (bar.inventory_popup, bar.map_popup)))


from rouge.ui.chat_workspace import ChatWorkspace
from rouge.ui.calculation_controls import CalculationControls

class MainWindow(ChatWorkspace, CalculationControls, QMainWindow):
    def show_barrier_ledger(self):
        panel=self.offline_tools
        panel.family.setCurrentIndex(panel.family.findData('calibration'))
        panel.query.setCurrentIndex(panel.query.findData('barrier-ledger'))
        self.workspace.setCurrentWidget(panel,explicit_tool=True)

    def show_shield_grants(self):
        self.offline_tools.select_query('calibration','shield-grants')
        self.workspace.setCurrentWidget(self.offline_tools,explicit_tool=True)

    def show_shield_inventory(self):
        self.offline_tools.select_query('calibration','shield-inventory')
        self.workspace.setCurrentWidget(self.offline_tools,explicit_tool=True)

    def show_explosion_values(self):
        self.offline_tools.select_query('calibration','explosion-values')
        self.workspace.setCurrentWidget(self.offline_tools,explicit_tool=True)

    def __init__(self, *, include_historical_route_diagnostics=False, diagnostic_layout=None, session_recorder=None, ocr_backend=None, lazy=False):
        if diagnostic_layout is not None and type(diagnostic_layout) is not bool:
            raise ValueError('诊断布局需要明确的开关。')
        super().__init__()
        self.session_recorder = session_recorder
        self.diagnostic_layout=(os.environ.get('ROUGE_DIAGNOSTIC_LAYOUT')=='1' if diagnostic_layout is None else diagnostic_layout)
        from rouge.data_ref.information_scope import require_query_scope
        require_query_scope('exploration',None,include_historical_route_diagnostics)
        self.include_historical_route_diagnostics=include_historical_route_diagnostics
        self.setWindowTitle('黑流树海助手 · 局外计算与节点测试')
        if self.diagnostic_layout:self.setWindowTitle(self.windowTitle()+' · 历史布局诊断')
        self.resize(1050, 830)
        self.vision_preferences = QSettings(str(ROOT / '.local/vision.ini'), QSettings.Format.IniFormat)
        preferred = self.vision_preferences.value('backend')
        self.vision = VisionClient(self, ocr_backend or (preferred if preferred in ('openvino', 'openvino-gpu') else None))
        self.sample_jobs = {}
        self.gold_preview = None
        self.events = Events()
        self.busy = False
        self._damage_ready = False
        self._calculation_batch_depth = 0
        self._calculation_requested = False
        self._scenario_receivers = ()
        self.closing = False
        self.sample_epoch = 0
        self.last_sample_at = 0
        self.last_sample_seq = 0
        self.active_sample_seq = 0
        self.observation_timeline = None
        self.timeline_marker = None
        self.next_capture_attempt = 0
        self.observation = None
        self.map_overlay_reference = None
        self.compact_window = None
        self.map_frame = None
        self.map_frames = {}
        self.map_frame_sequences = {}
        self.map_frame_seq = 0
        self.damage_result = None
        self.history = []
        self.chat_busy = False
        self.cancel_event = threading.Event()
        self.answer = ''
        self.desktop_snapshot = None
        self.desktop_request_busy = False
        self.last_chat_mode = 0
        self.account_cache=AccountCache(OPERATOR_STATE,operator_profiles(),catalog()['operators'])
        self.operator_observations=self.account_cache.records
        self.run=RunState(RUN_STATE)
        self.level_override=False
        self.skill_override=False
        self.display_operator=None
        self.last_observed_operator=None
        self.last_observed_stage=None
        self.map_detail_key=None
        self.damage_detail_key=None
        self.displayed_enemy_context=None
        self.transcript_key=None
        self.desktop = DesktopBackend(ROOT/'.local/desktop-chat',self.events.desktop_state.emit)
        self.held_names_job = None
        self.sample_hud = {}
        self.sample_hud_seq = 0
        self.events.error.connect(self.show_error)
        self.events.chunk.connect(self.chat_chunk)
        self.events.chat_done.connect(self.chat_finished)
        self.events.desktop_state.connect(self.desktop_state_received)
        self.workspace = None
        self.inventory_cache=ROOT/'.local/public-reference/archive.json'
        self._inventory = None
        self.pending_stage = None
        self.note_store=NoteStore(ROOT/'.local/player-notes')
        self._notes=None
        self.public_statistics=None
        self._node_statistics_source=None
        self.public_archive=None
        self._map_view=None
        self.map_display=(None,None,True)
        self.capture_summary=None
        self.make_sampling_controls()
        self.timer = QTimer(self)
        self.timer.timeout.connect(lambda:self.sample_now(automatic=True))
        self.ready_timer = QTimer(self)
        self.ready_timer.setSingleShot(True)
        self.ready_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self.ready_timer.timeout.connect(lambda:self.sample_now(automatic=True))
        self.auto.toggled.connect(self.toggle_auto)
        self.refresh_windows()
        if self.diagnostic_layout or not lazy:
            self.ensure_workspace()
        else:
            self.render_map()

    @property
    def player_notes(self):
        if self._notes is None:
            from rouge.ui.player_notes import NotesDialog
            self._notes=NotesDialog(self.note_store,self)
            self._notes.openReference.connect(lambda content:open_note_reference(self,content))
        return self._notes

    @property
    def map_view(self):
        if self._map_view is None:
            from rouge.ui.map_view import MapView
            self._map_view=MapView(include_historical_route_diagnostics=self.include_historical_route_diagnostics)
            graph,image,historical=self.map_display
            self._map_view.set_map(graph,image,historical=historical)
        return self._map_view

    @property
    def inventory_panel(self):
        if self._inventory is None:
            from rouge.ui.player_inventory import InventoryPanel
            self._inventory=InventoryPanel(self.run,self.inventory_cache)
            self._inventory.openPoolReference.connect(self.open_public_pool_reference)
            self._inventory.openExchangeReference.connect(lambda version,identity:(self.show_compact(),self.compact_window.open_exchange(version,identity)))
            self._inventory.openReference.connect(self.open_item_reference)
        return self._inventory

    def ensure_workspace(self):
        if self.workspace is None:
            from rouge.ui.workspace_builder import build_workspace
            build_workspace(self)

    def show(self):
        if not self.diagnostic_layout and self.centralWidget() is None:
            return self.compact_window.open_full()
        returned=super().show()
        if self.diagnostic_layout:
            from rouge.ui.diagnostic_workspace import record_layout
            record_layout(self,'show')
        return returned

    def show_compact(self):
        if self.compact_window is None:
            self.compact_window=CompactAssistant(self,ROOT/'.local/player-shortcut.json')
            self.compact_window.resources_refreshed.connect(self.reapply_sample_hud)
            if self.run.shop_images.cleanup_errors:
                self.shop_notice('旧局临时商店原图未能清理完毕，将在下次启动或重置时继续清理','\n'.join(self.run.shop_images.cleanup_errors))
        self.compact_window.install_session_controls()
        if self.compact_window.hidden_windows is not None:self.compact_window.toggle_visibility()
        self.compact_window.refresh();self.compact_window.show();self.hide()

    def open_public_archive(self):
        self.show_compact();return self.compact_window.open_archive()
    def open_public_pool_reference(self,version,identity):
        self.show_compact();return self.compact_window.open_archive_pool(version,identity)

    def node_statistics_source(self):
        if self._node_statistics_source is None:
            from rouge.ui.node_statistics_source import NodeStatisticsSource
            self._node_statistics_source=NodeStatisticsSource(ROOT/'.local/public-statistics/nodes.json',self)
        return self._node_statistics_source

    def open_public_statistics(self):
        self.show_compact();return self.compact_window.open_map_statistics(self.map_view.graph,self.map_view.selected)

    def open_scene_notes(self):
        content=self.run.state.get('last_node_content')
        if not content:
            self.context_bar.label.setText('尚未读取具名节点或关卡，暂不能绑定场景笔记。');return False
        if not self.diagnostic_layout:
            self.show_compact();return self.compact_window.open_saved_note(content)
        ready=self.player_notes.set_context(content)
        self.player_notes.show();return ready

    def open_item_reference(self,identity):
        panel=self.reference_panel('relics')
        panel.item_kind.setCurrentIndex(0);panel.scope.setCurrentIndex(panel.scope.findData(False))
        panel.search.clear()
        for i in range(panel.entries.count()):
            if panel.entries.item(i).data(Qt.ItemDataRole.UserRole)==identity:
                panel.entries.setCurrentRow(i);return True
        panel.entries.setCurrentRow(-1);return False

    def open_recent_content(self):
        from rouge.ui.player_context import recent_content
        title=recent_content(self.run.state)
        if not title:return
        panel=self.node_catalog
        panel.show_directory()
        for control in (panel.kind,panel.node_type,panel.floor):control.setCurrentIndex(0)
        panel.search.setText(title)
        self.workspace.setCurrentWidget(panel)

    def make_sampling_controls(self):
        # Vision signals need the controls before the diagnostic tab is opened.
        self.sampling_controls=QWidget(self)
        self.sampling_controls.hide()
        layout=QVBoxLayout(self.sampling_controls)
        layout.setContentsMargins(0,0,0,0)
        controls = QHBoxLayout()
        self.windows = QComboBox()
        controls.addWidget(self.windows,1)
        refresh = QPushButton('刷新窗口')
        refresh.clicked.connect(self.refresh_windows)
        controls.addWidget(refresh)
        self.connect_button = QPushButton('连接游戏')
        self.connect_button.clicked.connect(self.connect_game)
        controls.addWidget(self.connect_button)
        self.sample_button = QPushButton('一键采样')
        self.sample_button.clicked.connect(self.sample_now)
        controls.addWidget(self.sample_button)
        self.auto = QCheckBox('自动采样')
        controls.addWidget(self.auto)
        self.period = number(.1,5,2)
        self.period.setMinimum(.05)
        self.period.valueChanged.connect(lambda value: self.timer.setInterval(int(value*1000)))
        controls.addWidget(QLabel('自动检查秒'))
        controls.addWidget(self.period)
        self.sampling_status=QLabel('后台最多10帧/秒；有变化的画面自动排队识别，切页后继续提取。')
        self.sampling_status.setWordWrap(True)
        layout.addWidget(self.sampling_status)
        layout.addLayout(controls)
        methods=QHBoxLayout()
        self.recognition_mode=QComboBox()
        self.recognition_mode.addItem('视觉判页与区域 OCR','adaptive')
        self.recognition_mode.addItem('纯视觉试验（不调用 OCR，字段有限）','visual')
        self.recognition_mode.currentIndexChanged.connect(self.change_recognition_mode)
        methods.addWidget(QLabel('识别方案'))
        methods.addWidget(self.recognition_mode,1)
        layout.addLayout(methods)
        self.capture_status = QLabel('请连接游戏。已确认的商店原图只保留在本局。')
        self.capture_status.setWordWrap(True)
        self.preview = QLabel('尚未采样')
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setMinimumHeight(180)
        self.preview.setParent(self.sampling_controls)
        self.preview.hide()

    def make_capture_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        from rouge.ui.player_overview import RunOverviewPanel
        self.run_cards=RunOverviewPanel(self.run,
            show_map=lambda:self.workspace.setCurrentWidget(self.exploration_map_tab),
            show_operators=lambda:self.workspace.show_group('干员计算'),
            show_items=lambda:self.workspace.setCurrentWidget(self.inventory_panel))
        layout.addWidget(self.run_cards)
        from rouge.ui.player_context import Fold
        details=QWidget();details_layout=QVBoxLayout(details)
        self.capture_details=Fold('连接与采样设置、读取详情',details)
        layout.addWidget(self.capture_details)
        layout.addStretch(1)
        layout=details_layout
        layout.addWidget(self.sampling_controls)
        self.sampling_controls.show()
        presets = QHBoxLayout()
        self.difficulty = QComboBox()
        for grade in NORMAL_GRADES:
            self.difficulty.addItem(f'保密等级 {grade}',grade)
        self.ending = QComboBox()
        for ending in catalog()['endings']:
            self.ending.addItem(ending['name'],ending['id'])
        presets.addWidget(QLabel('难度预设'))
        presets.addWidget(self.difficulty)
        presets.addWidget(QLabel('目标结局'))
        presets.addWidget(self.ending)
        presets.addStretch()
        layout.addLayout(presets)
        layout.addWidget(self.capture_status)
        self.run_summary=QLabel(self.run.summary())
        self.run_summary.setWordWrap(True)
        layout.addWidget(self.run_summary)
        self.reset_run_button=QPushButton('开始新局（清空本局读取，保留账号档案）')
        self.reset_run_button.clicked.connect(self.reset_run)
        layout.addWidget(self.reset_run_button)
        self.capture_operator_picture=SubjectPicture();layout.addWidget(self.capture_operator_picture)
        self.operator_summary=QPlainTextEdit('干员信息：等待自动读取详情页。')
        self.operator_summary.setReadOnly(True)
        self.operator_summary.setMaximumHeight(230)
        layout.addWidget(self.operator_summary)
        splitter = QSplitter(Qt.Orientation.Vertical)
        splitter.addWidget(self.preview)
        self.preview.show()
        self.observed_text = QPlainTextEdit()
        self.observed_text.setReadOnly(True)
        splitter.addWidget(self.observed_text)
        if self.observation is not None:
            replace_text(self.observed_text,json.dumps(self.observation,ensure_ascii=False,indent=2))
        if self.capture_summary is not None:
            self.display_capture_summary(*self.capture_summary)
        layout.addWidget(splitter,1)
        notice = QLabel('地图预测页提供模板匹配、隐藏节点候选及已揭示内容的奖励资料。具名事件奖励保留条件；宝箱与特殊敌人只列资料候选，完整掉落池和概率仍待核验。伤害页可选关卡敌人套用已支持的本局修正。')
        notice.setWordWrap(True)
        layout.addWidget(notice)
        scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(tab)
        return scroll

    def make_map_tab(self):
        tab=QWidget();layout=QVBoxLayout(tab)
        notice=QLabel('点击节点查看类型、候选与相邻连接。青色＝已读类型，紫色＝隐藏候选，橙色＝本局历史；灰虚线＝模板全部连线。绿色圈＝当前确认位置，橙虚线圈＝历史位置。节点信息不代表可通行，也不自动选择或推荐路线。')
        if self.include_historical_route_diagnostics:
            notice.setText('历史路线诊断：蓝绿色路线＝途中类型符合穿越条件；橙虚线路线＝仅拓扑参考，实际阻碍仍待确认。')
        notice.setWordWrap(True);layout.addWidget(notice)
        self.map_mode=QLabel();self.map_mode.setWordWrap(True);layout.addWidget(self.map_mode)
        self.movement_source_button=QPushButton('加工品获取清单与来源机会')
        self.movement_source_button.clicked.connect(self.show_movement_sources)
        layout.addWidget(self.movement_source_button);self.movement_source_dialog=None
        self.public_statistics_button=QPushButton('所选位置的公开节点统计（历史参考）')
        self.public_statistics_button.clicked.connect(self.open_public_statistics);layout.addWidget(self.public_statistics_button)
        self.fruit_marker_button=QPushButton('藏果地标记：核对声明探索与密道保留')
        self.fruit_marker_button.clicked.connect(self.show_fruit_marker_flow)
        layout.addWidget(self.fruit_marker_button);self.fruit_marker_dialog=None
        self.map_content=QLabel();self.map_content.setWordWrap(True);layout.addWidget(self.map_content)
        self.map_view.nodeSelected.connect(self.map_node_selected)
        self.map_view.referenceNodeSelected.connect(self.map_reference_node_selected)
        layout.addWidget(self.map_view,4)
        self.map_nodes=QComboBox();self.map_nodes.setAccessibleName('按地图位置选择节点')
        self.map_nodes.currentIndexChanged.connect(lambda: self.map_view.select_node(self.map_nodes.currentData()))
        layout.addWidget(self.map_nodes)
        self.map_route=QLabel('请选择地图节点查看位置与相邻连接。');self.map_route.setWordWrap(True)
        self.map_route.setAccessibleName('所选节点连接信息');layout.addWidget(self.map_route)
        self.map_detail=QPlainTextEdit();self.map_detail.setReadOnly(True)
        self.map_detail.setPlaceholderText('点击预览图上的节点查看详细依据；也可在上方按位置选择。')
        self.map_detail.setMaximumHeight(150);layout.addWidget(self.map_detail,1)
        self.map_technical=QCheckBox('显示技术资料（全部节点、原始标识与来源）');layout.addWidget(self.map_technical)
        self.map_text=QPlainTextEdit();self.map_text.setReadOnly(True)
        self.map_text.setVisible(False);self.map_technical.toggled.connect(self.map_text.setVisible)
        self.map_technical.toggled.connect(lambda:self.map_reference_node_selected(self.map_view.selected)
            if self.map_view.reference_binding is not None else self.map_node_selected(self.map_view.selected))
        layout.addWidget(self.map_text,1)
        return tab

    def map_node_selected(self, node_id, *, update_catalog=True):
        from rouge.engine.map_reporting import format_node, format_route, node_reports
        graph=self.map_view.graph or {}
        historical=self.map_view.historical
        technical=self.map_technical.isChecked()
        if self.include_historical_route_diagnostics:
            summary=format_route(graph,node_id,historical=historical,compact=True) if node_id else '请选择地图上的节点查看路线。'
            detail=format_node(graph,node_id,historical=historical,technical=technical,include_historical_route_diagnostics=True)
        else:
            summary,detail=node_reports(graph,node_id,historical=historical,technical=technical)
        self.map_route.setText(summary)
        key=(graph.get('zone_id'),graph.get('template_id'),node_id,technical)
        replace_text(self.map_detail,detail,preserve=self.map_detail_key==key)
        self.map_detail_key=key
        if hasattr(self,'node_catalog'):
            # Viewing availability follows the latest map selection, without binding its dossier.
            self.node_catalog.bind_button.setEnabled(type(node_id) is str and
                any(node.get('id')==node_id for node in graph.get('nodes',[])))
            if update_catalog:
                self.node_catalog.set_node(graph,node_id,**map_conditions(graph,self.run.state.get('config',{})))
        self.map_nodes.blockSignals(True)
        self.map_nodes.setCurrentIndex(max(0,self.map_nodes.findData(node_id or None)))
        self.map_nodes.blockSignals(False)

    def render_map(self):
        from rouge.engine.map_reporting import format_map, format_rewards, location
        current=(self.observation or {}).get('map')
        zid=(current or {}).get('zone_id') or self.run.state.get('config',{}).get('zone',{}).get('id')
        remembered=self.run.state.get('maps',{}).get(zid)
        captured=(self.observation or {}).get('captured_at')
        fresh=bool(current and current.get('status')=='matched' and remembered and
                   current.get('template_id')==remembered.get('template_id') and
                   captured==remembered.get('captured_at') and captured>=self.run.state['started_at'])
        if fresh and self.map_frame is not None:
            self.map_frames[zid]=(remembered['template_id'],captured,self.map_frame)
            self.map_frame_sequences[zid]=self.map_frame_seq
        saved=self.map_frames.get(zid)
        paired=bool(remembered and saved and saved[:2]==(remembered['template_id'],remembered.get('captured_at')))
        image=saved[2] if paired else None
        if self.workspace is None:
            self.map_display=(remembered,image,not fresh)
            if self._map_view is not None:self._map_view.set_map(remembered,image,historical=not fresh)
            if self.compact_window is not None:self.compact_window.refresh()
            return
        if not remembered:
            mode='尚无可用地图记录；等待充分匹配的后台采样。'
        elif fresh:
            mode=("当前画面" if paired else "当前示意图")+f" · {time.strftime('%H:%M:%S',time.localtime(captured))}采样 · 模板 {remembered['template_id']} · 点击节点查看完整候选；候选不是概率。"
        else:
            mode=('历史画面' if paired else '历史示意图')+f" · 模板 {remembered['template_id']} · 仅作本局历史参考。"
        if not fresh and current and current.get('reason'):
            mode+=' 本帧：'+current['reason']
        self.map_mode.setText(mode)
        content=((self.observation or {}).get('node_content') if captured is None or captured>=self.run.state['started_at'] else None) or self.run.state.get('last_node_content')
        if content:
            bound=content.get('location') or (((self.observation or {}).get('map') or {}).get('content_binding'))
            summary='最近内容读取：'+content['title']+'（'+('已定位到节点' if bound else '位置未确认，不自动绑定当前位置')+'）'
            if content.get('kind')=='event':
                summary+=f"；流程阶段{len(content.get('scene_candidates',[]))}个候选"
        else:summary='具体事件/关卡需读取详情确认；同一节点类型可以包含不同内容，未揭示时不臆测事件。'
        self.map_content.setText(summary)
        report=format_map(current if not current or current.get('status')!='matched' or fresh else None,remembered,technical=True)
        if content:
            report+='\n\n最近读取内容（位置未确认时仅作独立参考）：\n'+format_rewards(content,technical=True)
        replace_text(self.map_text,report)
        choices=[('请选择地图上的节点',None)]
        if remembered:choices.extend((location(node,remembered['grid']['rows']),node['id'])for node in sorted(remembered['nodes'],key=lambda n:(n['row'],n['col'])))
        if [(self.map_nodes.itemText(i),self.map_nodes.itemData(i))for i in range(self.map_nodes.count())]!=choices:
            previous=self.map_nodes.currentData();self.map_nodes.blockSignals(True);self.map_nodes.clear()
            for label,value in choices:self.map_nodes.addItem(label,value)
            self.map_nodes.setCurrentIndex(max(0,self.map_nodes.findData(previous)));self.map_nodes.blockSignals(False)
        self.map_view.set_map(remembered,image,historical=not fresh)
        from rouge.data_ref.event_run_context import observed_event_context
        context=observed_event_context(self.run)
        self.node_catalog.set_map_context(remembered,map_conditions(remembered,self.run.state.get('config',{})),
            epoch=self.run.state['id'],historical=not fresh,runtime_context=context,defer_refresh=True)
        self.offline_tools.set_graph(remembered,epoch=self.run.state['id'],historical=not fresh)
        if self.include_historical_route_diagnostics:
            self.route_constraints.set_graph(remembered,epoch=self.run.state['id'],historical=not fresh)
            self.resident_route_review.set_graph(remembered,epoch=self.run.state['id'],historical=not fresh)
            self.route_resource_ledger.set_graph(remembered,epoch=self.run.state['id'],historical=not fresh)
            self.route_scenarios.set_graph(remembered,epoch=self.run.state['id'],historical=not fresh)
            self.route_continuation.set_graph(remembered,epoch=self.run.state['id'],historical=not fresh)
        if self.movement_source_dialog:
            self.movement_source_dialog.set_map_context(remembered if fresh else None,
                context=self.observed_event_context() if fresh else {},epoch=self.run.state['id'])

        if self.compact_window is not None:self.compact_window.refresh()

    def refresh_windows(self):
        if self.busy:
            return
        previous=self.windows.currentData() or {}
        key=(previous.get('hwnd'),previous.get('pid'))
        self.windows.blockSignals(True)
        self.windows.clear()
        for target in list_game_windows():
            self.windows.addItem(f'{target["title"]} · PID {target["pid"]}' + (' · 最小化' if target['minimized'] else ''),target)
        index=next((i for i in range(self.windows.count()) if
                    (self.windows.itemData(i).get('hwnd'),self.windows.itemData(i).get('pid'))==key),0)
        self.windows.setCurrentIndex(index if self.windows.count() else -1)
        self.windows.blockSignals(False)
        if not self.windows.count():
            self.capture_status.setText('未找到 Arknights.exe 游戏窗口；请打开原生客户端后刷新。')

    def connect_game(self):
        if self.busy:
            return
        target = self.windows.currentData()
        if not target:
            self.capture_status.setText('请打开游戏并刷新窗口列表。')
            return
        self.vision.bind(target)

    def invalidate_sampling(self):
        self.sample_epoch += 1
        self.vision.overlay = self.map_overlay_reference = None
        self.vision.thumbnail = self.vision.thumbnail_key = None
        self.vision.pending.clear()
        self.sample_jobs.clear()
        self.timeline_marker = None
        self.busy = False
        self.ready_timer.stop()
        self.clear_held_names()
        self.gold_preview = None
        self.restore_committed_hud()
        self.sample_button.setEnabled(True)
        self.connect_button.setEnabled(True)
        self.recognition_mode.setEnabled(True)
        if self.compact_window:
            hover=self.compact_window.game_hover
            hover.invalidate()
            hover.busy=False
            self.refresh_display_hud()

    def toggle_auto(self, checked):
        if checked:
            self.timer.start(int(self.period.value()*1000))
            self.sample_now(automatic=True)
        else:
            self.timer.stop()
            self.invalidate_sampling()
            self.vision.sync()
            self.capture_status.setText('自动采样已暂停；保留上次观测。')

    def update_sampling_status(self):
        stats=self.vision.stats
        age=max(0,time.time()-stats['oldest_at']) if stats.get('oldest_at') else 0
        self.sampling_status.setText(f"后台最多10帧/秒 · 待识别{stats['pending']}帧 · 缓存{stats['bytes']/1048576:.1f} MiB"
            +(f' · 较早帧等待{age:.1f}秒' if stats['pending'] else '')
            +(f" · 缓存已满丢弃{stats['overflow']}帧" if stats['overflow'] else '')
            +(f" · 超出单帧预算{stats['oversized']}帧" if stats.get('oversized') else ''))

    def change_recognition_mode(self):
        self.invalidate_sampling()
        self.vision.sync()
        if self.auto.isChecked():QTimer.singleShot(0,lambda:self.sample_now(automatic=True))

    def waiting_for_current_map(self):
        bar = self.compact_window
        return (bar and bar.map_popup and bar.map_popup.panel.view.isVisible()
                and ((self.observation or {}).get('map') or {}).get('status') != 'matched')

    def vision_context(self):
        bar=self.compact_window
        inventory=bool(bar and bar.inventory_popup and bar.inventory_popup.panel.isVisible())
        current=self.run.recognition_context()
        history=self.observation_timeline.base_run.recognition_context() if self.timeline_marker else current
        flags=dict(auto=self.auto.isChecked(),mode=self.recognition_mode.currentData(),
                   context=current,history=history,active_inventory=inventory and bar.active_popup is bar.inventory_popup,
                   hud=bool(bar and bar.visible_current_resource_strips()),
                   overlay=bool(bar and bar.game_overlay.enabled),
                   map_visible=bool(bar and bar.map_popup and bar.map_popup.panel.view.isVisible()),
                   waiting=bool(self.waiting_for_current_map()))
        return protocol.SyncRunContext(self.sample_epoch,current['run_id'],inventory,bool(whole_page_visible(bar)),flags)

    def sample_now(self, checked=False, *, automatic=False):
        if self.closing or automatic and (not self.auto.isChecked() or time.monotonic()<self.next_capture_attempt):
            return
        if self.vision.target is None:
            targets=list_game_windows()
            if len(targets)==1:self.vision.bind(targets[0])
            else:self.connect_game()
            if self.vision.target is None:
                self.next_capture_attempt=time.monotonic()+1
                if not self.vision.connection or self.vision.ready:
                    self.capture_status.setText('等待游戏窗口；自动模式会继续重试。' if automatic else '请连接游戏窗口。')
                return
        self.vision.request(protocol.RequestSample(self.sample_epoch,automatic))

    def start_sample(self,event):
        marker=(event.epoch,event.generation,self.run.state['id'])
        if self.timeline_marker!=marker:
            from rouge.data_ref.observation_timeline import ObservationTimeline
            self.observation_timeline=ObservationTimeline(self.run,self.account_cache)
            self.timeline_marker=marker
        self.sample_jobs[event.job_id]=dict(seq=event.seq,marker=marker,received=set())
        self.busy=True
        self.active_sample_seq=event.seq
        self.ready_timer.stop()
        self.sample_button.setEnabled(False)
        self.connect_button.setEnabled(False)
        self.recognition_mode.setEnabled(False)
        self.capture_status.setText('正在提取已捕获页面；后台仍继续采集…')
        if event.preferred:self.clear_held_names()
        if event.names:self.held_names_job=event.job_id

    def clear_held_names(self):
        if self.held_names_job is not None:
            panel = self.compact_window.inventory_popup.panel
            panel.current_names.hide()
            if panel.preview_ids:
                panel.preview_ids.clear()
                # A successful full read commits in this same signal handler.
                # Refresh afterwards to keep selection through the handover.
                QTimer.singleShot(0, panel.refresh)
            self.held_names_job = None

    def show_held_names(self, payload):
        job_id, marker, captured_at, seq, names = payload
        if (self.closing or job_id != self.held_names_job
                or marker != (self.sample_epoch, self.vision.stats['generation'], self.run.state['id'])
                or captured_at < max(self.run.state['started_at'], self.run.state.get('last_read') or 0)
                or (captured_at, seq) < (self.last_sample_at, self.last_sample_seq)):
            return
        panel = self.compact_window.inventory_popup.panel
        if panel.isVisible():
            from rouge.data_ref.held_cards import held_item_index
            _, identities = held_item_index()
            relics = catalog()['relics']
            panel.preview_ids = {ids[0] for name in names if len(ids := identities.get(name, ())) == 1
                                 and ids[0] in relics}
            panel.current_names.setText('本页已读到 ' + '、'.join(names))
            panel.current_names.show()
            panel.refresh()

    def show_sample_hud(self, payload):
        marker, at, seq, hud = payload
        if (self.closing or not self.busy or marker != (self.sample_epoch, self.vision.stats['generation'], self.run.state['id'])
                or at < max(self.run.state['started_at'], self.run.state.get('last_read') or 0)
                or (at, seq) < (self.last_sample_at, self.last_sample_seq)
                or ((at, seq) == (self.last_sample_at, self.last_sample_seq)
                    and (self.observation or {}).get('_sampling',{}).get('phase') != 'map')
                or seq < self.sample_hud_seq):
            return
        self.sample_hud = {key: {**record, 'captured_at': at} for key, record in hud.items()}
        self.sample_hud_seq = seq
        self.refresh_display_hud()

    def reapply_sample_hud(self):
        if self.sample_hud or self.gold_preview is not None:
            self.refresh_display_hud()

    def refresh_display_hud(self):
        resources = {**self.run.state['resources'], **self.sample_hud}
        preview = self.gold_preview
        gold_seq = self.sample_hud_seq if 'gold' in self.sample_hud else self.last_sample_seq
        if preview is not None and (preview[1]['captured_at'], preview[0]) > (
                resources.get('gold', {}).get('captured_at', 0), gold_seq):
            resources['gold'] = preview[1]
        self.compact_window.update_current_hud(resources)

    def restore_committed_hud(self):
        if self.sample_hud:
            self.sample_hud = {}
            self.refresh_display_hud()

    def finish_sample(self, job_id=None, seq=0):
        if job_id == self.held_names_job:
            self.clear_held_names()
        if job_id is not None:del self.sample_jobs[job_id]
        if seq >= self.sample_hud_seq:self.restore_committed_hud()
        self.busy=bool(self.sample_jobs)
        self.recognition_mode.setEnabled(not self.busy)
        self.sample_button.setEnabled(not self.busy)
        self.connect_button.setEnabled(not self.busy)
        if self.auto.isChecked():
            QTimer.singleShot(0,lambda:self.sample_now(automatic=True))

    def sample_failed(self, result):
        if self.closing:return
        epoch,generation,message,job_id,seq=result
        valid=epoch==self.sample_epoch and generation==self.vision.stats['generation']
        self.finish_sample(job_id,seq)
        if valid:
            self.show_error('capture',message)

    def sample_received(self, result):
        if self.closing:
            return
        ui_start=time.perf_counter()
        _, observation = result
        marker=observation.get('_sampling')
        map_progress=(marker or {}).get('phase')=='map'
        valid=not marker or (marker['epoch']==self.sample_epoch and marker['generation']==self.vision.stats['generation'])
        seq=(marker or{}).get('seq')or 0
        if (map_progress and marker.get('current_map_preview') and
                (not valid or marker['job_id'] not in self.sample_jobs or
                 (observation['captured_at'],seq) <= (self.last_sample_at,self.last_sample_seq))):
            return
        if not map_progress:self.finish_sample((marker or {}).get('job_id'),seq)
        prepared=None
        if valid and marker is not None and 'job_id' in marker and observation['captured_at'] >= self.run.state['started_at']:
            # All completions fold against the latest timeline on the GUI thread.
            # In-flight frames have left the capture buffer but still hold back
            # compaction, so late historical facts can be inserted chronologically.
            current_marker=(marker['epoch'],marker['generation'],self.run.state['id'])
            pending=[job['seq'] for job in self.sample_jobs.values() if job['marker']==current_marker]
            oldest=self.vision.stats.get('oldest_seq')
            if oldest is not None:pending.append(oldest)
            fold_start=time.perf_counter()
            prepared=self.observation_timeline.prepare(observation,seq,min(pending) if pending else None)
            observation.setdefault('performance',{})['state_fold_ms']=(time.perf_counter()-fold_start)*1000
        current_frame=(observation['captured_at'],seq)>=(self.last_sample_at,self.last_sample_seq)
        if not valid or observation.get('captured_at',0)<self.run.state['started_at'] or (prepared is None and not current_frame):
            if self.session_recorder is not None:
                self.session_recorder.sample(observation,self.run.state,applied=False,reason='stale_generation' if not valid else 'old_frame')
            return
        if marker is not None:observation={**observation,'_sampling':{**marker,'updates_current_view':current_frame}}
        run_changed=account_changed=False
        if prepared is not None:
            run_changed,account_changed=prepared.commit(self.run,self.account_cache)
            self.operator_observations=self.account_cache.records
            self.observation_timeline=prepared
        if current_frame:
            self.last_sample_at=observation['captured_at'];self.last_sample_seq=seq
            previous=self.map_overlay_reference;graph=observation.get('map')or{}
            retain_map=bool(previous and observation.get('page')=='exploration'and graph.get('status')in('ambiguous','insufficient')
                            and graph.get('zone_id')==(previous['observation'].get('map')or{}).get('zone_id'))
            # A missed template read is not a new registration. Keep its real
            # capture time; payload still checks fresh pixels and the30s limit.
            if not retain_map:
                self.map_overlay_reference=(dict(captured_at=observation['captured_at'],observation=observation)
                                            if graph.get('status')=='matched' else None)
            self.observation=observation
            self.map_frame=self.vision.thumbnail if self.vision.thumbnail_key==(self.sample_epoch,self.vision.stats['generation'],seq) else None
            self.map_frame_seq=seq
        popup = self.compact_window.map_popup if current_frame and map_progress and self.compact_window else None
        paint_map_first = popup is not None and popup.panel.view.isVisible()
        if paint_map_first:
            # The committed graph and its source frame are ready. Paint the open
            # player map before calculating other panels on this same GUI thread.
            self.render_map()
            popup.panel.view.repaint()
        with calculation_batch(self):
            stage=observation.get('stage')
            if current_frame and observation.get('page')=='node_detail' and stage:
                if self.workspace is None:
                    self.pending_stage=stage
                else:
                    self.apply_stage(stage)
            run_applied=False
            if prepared is not None:
                run_applied=run_changed
                if run_changed:self.refresh_run_observation((observation.get('run')or{}).get('selected_operator')if current_frame else None,refresh_player=False)
                elif account_changed and self.workspace is not None:self.update_operator(preserve_level=self.level_override)
            elif observation.get('run'):
                run_applied=self.apply_run_observation(observation['run'],observation.get('captured_at',time.time()),refresh_player=False)
            if current_frame and observation.get('operator'):
                if prepared is None:self.apply_operator_observation(observation['operator'],observation.get('captured_at',time.time()))
                else:self.show_observed_operator(observation['operator']['id'])
            if current_frame:
                self.capture_summary=(observation,run_applied)
                if self.workspace is not None:self.display_capture_summary(*self.capture_summary)
        if not current_frame:
            self.render_map();self.update_sampling_status()
            self.capture_status.setText('已补记较早页面；当前画面与最新数值保持。')
            if self.session_recorder is not None:self.session_recorder.sample(observation,self.run.state,applied=True,reason='historical_backfill',ui_ms=(time.perf_counter()-ui_start)*1000)
            return
        if self.workspace is not None:replace_text(self.observed_text,json.dumps(observation,ensure_ascii=False,indent=2))
        performance=observation.get('performance',{})
        timing=f" · 识别{performance['total_ms']/1000:.2f}秒" if 'total_ms' in performance else ''
        if not paint_map_first:
            self.render_map()
        reuse=' · 静帧精确复用' if performance.get('reuse')=='exact_frame' else ''
        backend=' · 纯视觉' if performance.get('backend')=='visual' else ' · 动态OCR'
        if performance.get('feature_cache_hits',0):reuse+=' · 特征精确复用'
        routing=performance.get('routing',{})
        if routing.get('feature_reuse')=='exact_controls':reuse+=' · 核心控件精确复用'
        if routing.get('strategy')=='visual_region_ocr':reuse+=' · 页面区域优先'
        batch_hits=performance.get('ocr',{}).get('reused_batches',0)
        if batch_hits:reuse+=f' · 文字批精确复用{batch_hits}组'
        if routing.get('fallback_reason')=='page_outside_regions_changed':reuse+=' · 页外变化已完整复核'
        capture_timing=f" · 采集{observation['capture_ms']/1000:.2f}秒" if 'capture_ms' in observation else ''
        ui_timing=f' · 界面更新{time.perf_counter()-ui_start:.2f}秒'
        age=max(0,time.time()-observation['captured_at'])
        stamp=time.strftime('%H:%M:%S',time.localtime(observation['captured_at']))
        width,height=(marker or {}).get('source_size') or (observation.get('viewport') or {}).get('source_size') or ('—','—')
        self.capture_status.setText(f'画面{stamp}（{age:.1f}秒前） · {width}×{height} · {observation["page"]} · {len(observation["nodes"])} 个可见标签。'+backend+capture_timing+timing+ui_timing+reuse)
        self.update_sampling_status()
        if self.session_recorder is not None:
            self.session_recorder.sample(observation,self.run.state,applied=True,reason='map_ready' if map_progress else 'applied',ui_ms=(time.perf_counter()-ui_start)*1000)

    def display_capture_summary(self,observation,run_applied):
        if observation.get('operator'):
            saved=self.account_cache.view(observation['operator']['id'])
            profile=operator_profiles()[observation['operator']['id']]
            self.capture_operator_picture.set_subject('operator',observation['operator']['id'],
                profile['name']+' · '+PROFESSIONS[profile['profession']])
            note='本帧纯视觉只确认身份与已匹配潜能；其余项来自以前已确认记录。\n' if observation.get('performance',{}).get('backend')=='visual' else ''
            account_notice=self.account_cache.notice(observation['operator']['id'])
            summary=format_operator_observation(saved) if saved else '本帧干员档案尚未确认；未使用不可用的账号记录。'
            replace_text(self.operator_summary,note+summary+('\n'+account_notice if account_notice else ''))
        elif run_applied and (observation.get('run') or {}).get('selected_operator'):
            selected=observation['run']['selected_operator']
            profile=operator_profiles()[selected]
            self.capture_operator_picture.set_subject('operator',selected,profile['name']+' · '+PROFESSIONS[profile['profession']])
            from rouge.ui.training_view import format_run_training_observation
            replace_text(self.operator_summary,format_run_training_observation(selected,self.run.state['operators'][selected]))
        else:
            self.capture_operator_picture.set_subject(None,None,'')
            replace_text(self.operator_summary,'本帧未确认新的干员培养信息；本局已确认记录继续保留，见本局状态与计算页。')

    def apply_stage(self,stage):
        sid=stage.get('visible_variant_id') or stage.get('id')
        key=(sid,stage['name'])
        if key!=self.last_observed_stage:
            self.last_observed_stage=key
            if sid or (self.target_stage.currentData() and catalog()['stages'][self.target_stage.currentData()]['name']!=stage['name']):
                self.target_stage_choices.select_value(sid)
        self.target_stage.setToolTip('最近节点详情：'+stage['name']+'；'+stage.get('variant_source','普通/紧急变体尚未确认，请选择明确的测试关卡。'))


    def update_target_enemies(self):
        sid=self.target_stage.currentData()
        self.target_preview_button.setVisible(sid is not None);self.target_preview_status.hide()
        previous=self.target_enemy.currentData()
        self.target_enemy.blockSignals(True)
        self.target_enemy_choices.set_groups(enemy_groups((stage_previews().get(sid) or {}).get('possible_enemies',[]),
                   lambda e:{'stage_id':sid,'enemy_id':e['id'],'level':e['level']}),
                   emit=False)
        index=next((i for i in range(self.target_enemy.count()) if self.target_enemy.itemData(i)==previous),0)
        self.target_enemy.setCurrentIndex(index)
        self.target_enemy.blockSignals(False)
        self.update_enemy_context()
        if hasattr(self,'battle_preview'):self.battle_preview.set_stage(sid)
        if hasattr(self,'offline_tools'):self.offline_tools.set_stage(sid)

    def open_calculation_target(self,*,source='calculator'):
        from rouge.ui.player_calculation_target import open_target
        return open_target(self,source=source)

    def show_catalog_battle(self,sid):
        self.ensure_workspace()
        self.select_battle_stage(sid)
        self.battle_preview.set_stage(sid)
        self.workspace.setCurrentWidget(self.battle_preview)

    def show_catalog_map_node(self,node_id,binding):
        """Navigate the assistant only, rejecting stale run/template/position links."""
        self.ensure_workspace()
        graph=self.map_view.graph or {}
        if isinstance(binding,dict) and binding.get('reference_kind')=='resident_location_reference':
            from rouge.data_ref.resident_location_references import resident_binding_matches
            if not resident_binding_matches(graph,binding,epoch=self.run.state['id'],historical=self.map_view.historical):
                self.node_catalog.status.setText('据点位置链接已过期或证据改变；请重新选择资料位置。');return
        node=next((n for n in graph.get('nodes',[]) if n['id']==node_id),None)
        valid=(isinstance(binding,dict) and isinstance(binding.get('epoch'),str) and bool(binding['epoch'])
            and binding['epoch']==self.run.state['id']
            and binding.get('zone_id')==graph.get('zone_id') and binding.get('template_id')==graph.get('template_id')
            and binding.get('node_id')==node_id and node is not None
            and type(binding.get('row')) is int and type(binding.get('col')) is int
            and binding['row']==node['row'] and binding['col']==node['col'])
        if not valid:
            self.node_catalog.status.setText('节点链接已过期或位置不符；请使用本局当前地图记录。');return
        if isinstance(binding,dict) and binding.get('reference_kind')=='resident_location_reference':
            self.map_view.select_node(node_id,emit_selected=False,reference_binding=binding)
        else:self.map_view.select_node(node_id)
        self.workspace.setCurrentWidget(self.exploration_map_tab)

    def map_reference_node_selected(self,node_id):
        """Revalidate UI reference origin against the latest graph, run and historical context."""
        from rouge.data_ref.resident_location_references import resident_binding_matches
        graph=self.map_view.graph or {};binding=self.map_view.reference_binding
        if (not isinstance(binding,dict) or binding.get('node_id')!=node_id
                or not resident_binding_matches(graph,binding,epoch=self.run.state['id'],historical=self.map_view.historical)):
            self.map_view.clear_reference_selection()
            self.map_node_selected('',update_catalog=False)
            self.node_catalog.status.setText('据点位置链接已过期或证据改变；请重新选择资料位置。');return False
        self.map_node_selected(node_id,update_catalog=False)
        return True


    def select_battle_stage(self,sid):
        self.target_stage_choices.select_value(sid)

    def recruited_operator_ids(self):
        return tuple(key for key,member in self.run.state['operators'].items()
                     if key in operator_profiles() and active_record(member,'present') and member.get('scope')!='account')

    def refresh_operator_overview(self):
        return self.operator_choices.set_overview(self.recruited_operator_ids(),emit=False)


    def show_battle_event_reference(self,token):
        from rouge.data_ref.battle_event_references import resolve_stage_event_reference
        stage_id=self.battle_preview.current_stage
        if not resolve_stage_event_reference(stage_id,token):return False
        if not self.node_catalog.open_battle_event_reference(stage_id,token):return False
        self.workspace.setCurrentWidget(self.node_catalog)
        if self.battle_preview.entry_reference_window:self.battle_preview.entry_reference_window.hide()
        return True

    def show_source_catalog_event(self,event_id):
        self.ensure_workspace()
        panel=self.node_catalog;panel.show_directory()
        panel.kind.setCurrentIndex(panel.kind.findData('event'))
        panel.floor.setCurrentIndex(0);panel.node_type.setCurrentIndex(0);panel.search.clear();panel.refresh()
        row=next((i for i,e in enumerate(panel.entries) if e['kind']=='event' and e['record']['id']==event_id),None)
        if row is not None:
            panel.list.setCurrentRow(row);self.workspace.setCurrentWidget(panel)

    def select_operator(self,op):
        self.ensure_workspace()
        return self.operator_choices.select_value(op)

    def update_enemy_context(self):
        if not hasattr(self,'orb_mode'):return
        target=self.target_enemy.currentData() or {}
        enemy=next((e for e in (stage_previews().get(target.get('stage_id')) or {}).get('possible_enemies',[])
                    if e['id']==target.get('enemy_id') and e['level']==target.get('level')),None)
        self.target_enemy_picture.set_subject('enemy',target.get('enemy_id'),
            enemy['name']+' · '+ENEMY_TIERS.get(enemy['level_type'],'类别未确认') if enemy else '')
        self.damage_form.setRowVisible(self.target_enemy_picture,bool(enemy))
        if hasattr(self,'resistance'):
            self.damage_form.setRowVisible(self.defense,not enemy)
            self.damage_form.setRowVisible(self.resistance,not enemy)
        key=(target.get('stage_id'),target.get('enemy_id'),target.get('level'))
        if key!=self.displayed_enemy_context:
            self.orb_mode.blockSignals(True);self.orb_mode.setCurrentIndex(0);self.orb_mode.blockSignals(False)
            self.displayed_enemy_context=key
        self.damage_form.setRowVisible(self.orb_mode,target.get('enemy_id')=='enemy_2148_shorbb')
        self.calculate()


    def supplemental_run_environment(self):
        from copy import deepcopy
        from rouge.engine.supplemental_skills import supplemental_profiles
        from rouge.ui.training_view import run_operator_metadata
        ids=(self.run.held_relic_ids() if self.auto_relics.isChecked() else
             [self.relic_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.relic_list.count())
              if self.relic_list.item(i).checkState()==Qt.CheckState.Checked])
        resources=self.run.calculation_resources()
        context={key:record['value'] for key,record in resources.items() if 'value' in record}
        parts=resources.get('parts_count',{})
        if type(parts.get('capacity')) is int and type(parts.get('value')) is int:
            context['empty_slots']=parts['capacity']-parts['value']
        metadata={}
        for identity in supplemental_profiles()['operators']:
            member=run_operator_metadata(self.run.state['operators'].get(identity),enabled=self.use_run_training.isChecked())
            metadata[identity]={key:member[key] for key in ('recruitment_kind','char_buff_ids','char_buffs_complete',
                               'char_buff_absent_ids','char_buff_pending_ids') if key in member}
        return deepcopy({'relic_ids':ids,'run_config':self.run.state.get('config',{}),'relic_context':context,
            'inventory_status':self.run.inventory_status() if self.auto_relics.isChecked() else
                {'source':'manual_test','complete':True,'recognized':len(ids),'expected_count':None},
            'operator_metadata':metadata})


    def current_operator_state(self,*,preserve_level=None):
        from rouge.ui.training_view import select_training_view
        op=self.operator.currentData()
        account=self.account_cache.view(op)
        member=self.run.state['operators'].get(op) if self.use_run_training.isChecked() else None
        preserve=self.level_override if preserve_level is None else preserve_level
        result=select_training_view(op,account,member,operator_profiles(),catalog()['operators'],
                                   use_record_level=not preserve)
        self.training_view_notice=result['notice']
        return result['state']

    def current_run_operator_state(self):
        from rouge.ui.training_view import run_operator_metadata
        op=self.operator.currentData()
        member=self.run.state['operators'].get(op)
        return run_operator_metadata(member,enabled=self.use_run_training.isChecked())

    def account_training_status(self,text):
        op=self.operator.currentData()
        state=self.current_operator_state()
        confirmed=bool(state and state.get('scope')=='run')
        notice=self.account_cache.notice(op,run_confirmed=confirmed)
        view_notice=self.training_view_notice
        if view_notice:notice += ('\n' if notice else '')+view_notice
        self.training_status.setText(text+('\n'+notice if notice else ''))

    def training_conditions(self):
        op=self.operator.currentData()
        fields=self.current_operator_state().get('fields',{})
        elite=fields.get('elite',len(operator_profiles()[op]['phases'])-1)
        return {'elite':elite,'level':self.level.value(),'trust':fields.get('trust',100),
                'potential':fields.get('potential',1),'module_id':fields.get('module_id'),
                'module_level':fields.get('module_level',0)}

    def skill_rank_selection(self):
        from rouge.data_ref.skill_cultivation import select_rank
        op=self.operator.currentData()
        profile=operator_profiles().get(op)
        state=self.current_operator_state()
        elite=state.get('fields',{}).get('elite',len(profile['phases'])-1 if profile else 2)
        return select_rank(profile,self.skill.currentData(),elite,state=state,
            account=self.account_cache.view(op),
            account_reference=self.account_skill_reference.isChecked(),
            run_common_reference=self.run_common_skill_reference.isChecked(),
            level=self.level.value())

    def skill_rank_value(self):
        return self.skill_rank_selection()['rank']

    def clear_skill_rank_reference(self):
        self.account_skill_reference_key=None
        self.account_skill_reference.blockSignals(True)
        self.account_skill_reference.setChecked(False)
        self.account_skill_reference.blockSignals(False)
        self.run_common_skill_reference.blockSignals(True)
        self.run_common_skill_reference.setChecked(False)
        self.run_common_skill_reference.blockSignals(False)

    def update_skill_rank_source(self):
        from rouge.data_ref.skill_cultivation import explanation,format_explanation
        op,skill=self.operator.currentData(),self.skill.currentData()
        key=(op,skill)
        if key!=self.account_skill_reference_key:
            self.clear_skill_rank_reference()
            self.account_skill_reference_key=key
        selection=self.skill_rank_selection()
        self.account_skill_reference.setEnabled(selection['account_usable'])
        if not selection['account_usable'] and self.account_skill_reference.isChecked():
            self.account_skill_reference.blockSignals(True)
            self.account_skill_reference.setChecked(False)
            self.account_skill_reference.blockSignals(False)
            selection=self.skill_rank_selection()
        self.account_skill_reference.setToolTip(selection['account_reason'] or
            '明确选择该技能已读账号等级作局外模拟；不会标作本局读取，不改写账号或本局记录。')
        usable=selection.get('common_reference_usable',False) and not self.account_skill_reference.isChecked()
        if not usable and self.run_common_skill_reference.isChecked():
            self.run_common_skill_reference.blockSignals(True)
            self.run_common_skill_reference.setChecked(False)
            self.run_common_skill_reference.blockSignals(False)
            selection=self.skill_rank_selection()
        self.run_common_skill_reference.setEnabled(usable)
        self.damage_form.setRowVisible(self.run_common_skill_reference,selection.get('common_reference_usable',False))
        common=selection.get('common_reference',{})
        self.run_common_skill_reference.setToolTip(common.get('reason') or
            '仅对精英0/1本局已确认形态采用其它已开放技能的同一公共等级来源；该技能未直接读取，不传递专精，不补账号或招募上限，不改写本局。')
        profile=operator_profiles().get(op)
        state=self.current_operator_state()
        elite=state.get('fields',{}).get('elite',len(profile['phases'])-1 if profile else 2)
        row=explanation(op,profile,skill,elite,selection)
        self.skill_cultivation_row=row
        self.skill_cultivation_explanation.setText(format_explanation(row))
        self.damage_form.setRowVisible(self.skill_cultivation_explanation,row is not None)

    def update_operator(self,*,preserve_level=False):
        if not hasattr(self,'attack'):
            return
        op = self.operator.currentData()
        self.token_comparison_button.setEnabled(bool(catalog()['operators'].get(op,{}).get('tokens')))
        if op is None:
            self.display_operator=None;self.skill_override=False;self.level_override=False
            self.operator_picture.set_subject(None,None,'');self.level.setEnabled(False)
            self.skill.blockSignals(True);self.skill.clear();self.skill.blockSignals(False)
            for widget in (self.elite,self.trust,self.potential,self.module):widget.setText('未选择干员')
            self.account_training_status('总览只显示本局已确认招募的干员；可选职业分支进行局外预览。')
            self.update_skill_options()
            return
        self.level.setEnabled(True)
        state=self.current_operator_state(preserve_level=preserve_level)
        fields=state.get('fields',{})
        profile=operator_profiles()[op]
        self.operator_picture.set_subject('operator',op,profile['name']+' · '+PROFESSIONS[profile['profession']])
        elite=fields.get('elite',len(profile['phases'])-1)
        maximum=profile['phases'][elite]['max_level']
        if self.display_operator!=op:self.skill_override=False
        self.display_operator=op
        self.level.blockSignals(True)
        self.level.setMaximum(maximum)
        if not preserve_level:self.level.setValue(fields.get('level',maximum))
        self.level.blockSignals(False)
        self.level_override=preserve_level
        previous=self.skill.currentData()
        self.skill.blockSignals(True)
        choices=[i+1 for i,s in enumerate(profile['skills']) if s.get('unlock_elite',i)<=elite]
        rows=[(f"S{skill} · {profile['skills'][skill-1]['levels'][-1]['name']}",skill)for skill in choices]
        if [(self.skill.itemText(i),self.skill.itemData(i))for i in range(self.skill.count())]!=rows:
            self.skill.clear()
            for label,skill in rows:self.skill.addItem(skill_icon(profile['skills'][skill-1]['id']),label,skill)
        preferred=fields.get('selected_skill',{'kaltsit':2,'silverash':3,'mechanist':1}.get(op,1))
        if self.skill_override and previous in choices:preferred=previous
        if preferred in choices:self.skill.setCurrentIndex(choices.index(preferred))
        self.skill.blockSignals(False)
        self.elite.setText(f'精英 {fields["elite"]}' if 'elite' in fields else f'未确认（档案预览：精英 {elite}）')
        self.trust.setText(f'{fields.get("trust_display",fields.get("trust"))}%（读取）' if 'trust' in fields else '未确认（档案预览：满信赖加成）')
        self.potential.setText(str(fields['potential']) if 'potential' in fields else '未确认（档案预览：潜能 1）')
        if 'module_id' not in fields:self.module.setText('未确认（档案预览：未计模组）')
        elif fields['module_id'] is None:self.module.setText('未装备模组' if profile['modules'] else '此数据档案无可装备模组')
        else:
            module=next((m for m in profile['modules'] if m['id']==fields['module_id']),None)
            self.module.setText(f'{module["name"] if module else "未知模组"} · 阶段 {fields.get("module_level","未确认")}')
        stamp=time.strftime('%H:%M:%S',time.localtime(state.get('captured_at',0))) if state else '尚未读取'
        if state.get('scope')=='run':
            confirmed=set(state['run_confirmed_fields'])
            for key,widget in [('elite',self.elite),('trust',self.trust),('potential',self.potential),('module_id',self.module)]:
                if key in fields and key not in confirmed:widget.setText(widget.text()+'（账号档案参考，本局未确认）')
            status='使用本局已确认培养记录，最后读取：'+stamp+'；切页后保留。缺失项使用标注的账号参考/预览条件。'
            if state.get('recruitment_kind')=='emergency_hire':
                status+=' 来源：应急雇佣，仅一次作战。'
        else:status='档案最后读取：'+stamp+'；本局实际培养尚待核对。未确认字段使用明确标注的预览条件。'
        self.account_training_status(status)
        self.update_base_attack()
        self.update_skill_options()

    def level_changed(self):
        self.level_override=True
        self.update_base_attack()
        self.update_skill_options()

    def skill_changed(self):
        self.skill_override=True
        self.update_skill_options()

    def apply_operator_observation(self,operator,captured_at):
        if self.account_cache.observe(operator,captured_at):
            self.show_observed_operator(operator['id'])

    def show_observed_operator(self,op):
        """Follow a newly observed identity once; repeated frames keep manual browsing."""
        new_identity=op!=self.last_observed_operator
        self.last_observed_operator=op
        if self.workspace is None:return False
        if op not in operator_profiles() or (self.operator.currentData()!=op and not new_identity):return False
        preserve=self.operator.currentData()==op and self.level_override
        self.operator_choices.select_value(op,emit=False)
        self.update_operator(preserve_level=preserve)
        return True

    def apply_run_observation(self,observed,captured_at,*,refresh_player=True):
        with calculation_batch(self):
            if not self.run.apply(observed,captured_at):return False
            self.refresh_run_observation(observed.get('selected_operator'),refresh_player=refresh_player)
            return True

    def refresh_run_observation(self,selected=None,*,refresh_player=True):
        if self.workspace is None:
            if selected:self.last_observed_operator=selected
            if refresh_player and self.compact_window is not None:self.compact_window.refresh()
            return
        self.refresh_operator_overview()
        self.run_summary.setText(self.run.summary())
        self.sync_run_config(refresh_player=refresh_player)
        self.sync_run_relics()
        if not selected or not self.show_observed_operator(selected):
            self.update_operator(preserve_level=self.level_override)

    def sync_run_config(self,*,refresh_player=True):
        self.run_cards.refresh()
        if hasattr(self,'context_bar'):self.context_bar.refresh()
        if self.inventory_panel.isVisible():self.inventory_panel.refresh()
        if refresh_player and self.compact_window is not None:self.compact_window.refresh()
        if hasattr(self,'battle_preview'):self.battle_preview.set_context(self.run.state.get('config',{}))
        difficulty=self.run.state.get('config',{}).get('difficulty')
        grade=difficulty_value(difficulty)
        self.difficulty.setEnabled(grade is None)
        self.difficulty.setToolTip('自动读取本局保密等级；切换页面后保留最近确认值。' if grade is not None else
            '缓存中的保密等级尚未满足当前常规模式资格；原记录保留，此处仅为分析预设。' if difficulty else
            '尚未自动确认；此处仅为分析预设。')
        if grade==16:self.difficulty.setToolTip('已读取保密等级16；战斗预览可查看已核验分项，干员伤害页的该难度仍待适配。')
        if grade is not None:
            index=self.difficulty.findData(grade)
            if index>=0:self.difficulty.setCurrentIndex(index)

    def sync_run_relics(self):
        if not hasattr(self,'relic_list'):return
        automatic=self.auto_relics.isChecked()
        held=set(self.run.held_relic_ids()) if automatic else set()
        self.relic_list.blockSignals(True)
        for i in range(self.relic_list.count()):
            item=self.relic_list.item(i)
            flags=item.flags()
            item.setFlags(flags&~Qt.ItemFlag.ItemIsUserCheckable if automatic else flags|Qt.ItemFlag.ItemIsUserCheckable)
            if automatic:
                item.setCheckState(Qt.CheckState.Checked if item.data(Qt.ItemDataRole.UserRole) in held else Qt.CheckState.Unchecked)
        self.relic_list.blockSignals(False)
        self.calculate()

    def shop_notice(self,message,detail):
        self.capture_status.setText(message)
        self.capture_status.setToolTip(detail)
        if self.compact_window is not None:
            self.compact_window.tray.showMessage('商店原图',message+'\n'+detail)

    def reset_run(self):
        with calculation_batch(self):
            from rouge.ui.player_history_store import archive_before_manual_reset
            try:archive_before_manual_reset(self.run,Path(self.run.file).parent/'run-history')
            except(OSError,ValueError,TypeError,RecursionError)as error:
                from rouge.ui.player_file_messages import file_issue
                self.capture_status.setText('未开始新局：上一局本机归档未完成。'+file_issue(error)+' 当前记录保持，请处理后重试。');self.capture_status.setToolTip(str(error));return False
            self.run.reset()
            self.invalidate_sampling()
            self.vision.sync()
            self.pending_stage=None
            self.observation=None
            self.capture_summary=None
            if self.workspace is not None:
                self.capture_operator_picture.set_subject(None,None,'')
                replace_text(self.operator_summary,'本局已重置，等待新的干员页面读取；账号档案仍保留。',preserve=False)
                self.preview.clear();self.preview.setText('本局尚未采样')
                replace_text(self.observed_text,'',preserve=False)
            errors=self.run.shop_images.cleanup_errors
            if errors:
                self.shop_notice('已开始新局；旧局临时商店原图暂被占用未能清理完毕，将在下次启动或重置时继续清理','\n'.join(errors))
            else:
                self.capture_status.setText('已开始新局，等待新的页面采样；账号档案已保留。')
                self.capture_status.setToolTip('')
            self.update_sampling_status()
            self.map_frame=None
            self.map_frames.clear();self.map_frame_sequences.clear();self.map_frame_seq=0;self.last_sample_seq=0
            self.last_observed_operator=None;self.last_observed_stage=None
            if self.workspace is None:
                self.refresh_run_observation()
                self.render_map()
                return
            self.clear_skill_rank_reference()
            self.refresh_operator_overview()
            self.target_stage.setToolTip('本局节点详情尚未确认；可手动选择关卡进行局外预览。')
            self.target_stage.setCurrentIndex(0)
            self.target_enemy.setCurrentIndex(0)
            self.sync_run_config()
            self.relic_context_previews.clear()
            self.relic_context.blockSignals(True);self.relic_context.clear();self.relic_context.blockSignals(False)
            self.target_buff_previews.clear();self.target_preview_operator=None
            self.target_buff_test.blockSignals(True);self.target_buff_test.setChecked(False);self.target_buff_test.blockSignals(False)
            self.target_buff_list.blockSignals(True);self.target_buff_list.clear();self.target_buff_list.blockSignals(False)
            self.run_summary.setText(self.run.summary())
            self.sync_run_relics()
            self.update_operator()
            self.render_map()


    def calculate(self):
        if not self._damage_ready:return
        if self._calculation_batch_depth:
            self._calculation_requested = True
            return
        try:
            self._calculate_current()
        finally:
            if self.damage_result is None:
                for receive in self._scenario_receivers:receive(None)

    def _calculate_current(self):
        from rouge.data_ref.manual_scenario import parse_preview_object
        from rouge.engine.damage import calculate_damage
        self.charge_timeline_button.setEnabled(False)
        self.shield_timeline_button.setEnabled(False)
        self.healing_budget_button.setEnabled(False)
        self.skill_upgrade_button.setEnabled(False)
        self.enemy_comparison_button.setEnabled(False)
        self.scenario_library_button.setEnabled(False)
        self.damage_budget_button.setEnabled(False)
        self.damage_result=None
        self.damage_form.setRowVisible(self.relic_context,False)
        op=self.operator.currentData()
        self.sync_player_tools(op,self.skill.currentData())
        self.sync_animation_references(op,self.skill.currentData())
        self.sync_target_buffs(op)
        self.sync_scenario_previews(op,self.skill.currentData())
        if op is None:
            self.show_damage_text('本局总览暂无已确认招募干员。请选择职业分支进行局外预览。')
            return
        if op not in catalog()['operators']:
            state=self.current_operator_state() or {'id':op,'fields':{},'skill_ranks':{}}
            text=format_operator_observation({**state,'id':op})
            if not state.get('fields'):text+='\n未读取培养状态，以上为明确的档案预览条件。'
            self.show_damage_text(text+'\n\n此干员可读取培养档案；技能伤害规则尚未实现，不将未知伤害显示为零。')
            return
        if self.skill.currentData() is None:
            self.show_damage_text('该精英阶段尚无已实现的技能，请选择已开放的计算档案。')
            return
        ids = [self.relic_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.relic_list.count())
               if self.relic_list.item(i).checkState() == Qt.CheckState.Checked]
        scenario = {'operator':self.operator.currentData(),'skill':self.skill.currentData(),
            **self.training_conditions(),'deployment_elapsed_seconds':self.deployment_elapsed.value(),
            'healing_targets':self.healing_targets.value(),'continuous_attacks':self.continuous_attacks.isChecked(),
            'skill_rank':self.skill_rank_value(),
            'enemy_defense':self.defense.value(),'enemy_resistance':self.resistance.value(),
            'cooperative':self.cooperative.isChecked(),'preexisting_fragile':self.fragile.isChecked(),
            'charge_count':self.charge_count.value(),'shield_break_count':self.shield_breaks.value(),
            'activation_count':self.activation_count.value(),'companion_attack':self.companion_attack.value(),
            'deployment_stacks':self.stacks.value(),'relic_ids':ids}
        for owner,key,skills,widget in self.model_option_widgets:
            if owner==op and self.skill.currentData() in skills:
                if owner=='mechanist' and key=='mechanist_module_static_reference':
                    from rouge.engine.mechanist_module_reference import qualification
                    if not qualification(scenario)['qualified']:continue
                if owner=='char_133_mm' and key=='mei_module_static_reference':
                    from rouge.engine.mei_module_static_reference import qualification
                    if not qualification(scenario)['qualified']:continue
                if owner=='char_4202_haruka' and key=='haruka_module_target_static_reference':
                    from rouge.data_ref.haruka_target_static_reference import qualification
                    if not qualification(scenario)['qualified']:continue
                scenario[key]=widget.isChecked() if isinstance(widget,QCheckBox) else widget.value()
        state=self.current_operator_state()
        run_state=self.current_run_operator_state()
        scenario['recruitment_kind']=run_state.get('recruitment_kind') if run_state.get('scope')=='run' else None
        scenario['char_buff_ids']=run_state.get('char_buff_ids',[]) if run_state.get('scope')=='run' else []
        scenario['char_buffs_complete']=run_state.get('char_buffs_complete') is True if run_state.get('scope')=='run' else False
        scenario['char_buff_absent_ids']=list(run_state.get('char_buff_absent_ids',[])) if run_state.get('scope')=='run' else []
        scenario['char_buff_pending_ids']=list(run_state.get('char_buff_pending_ids',[])) if run_state.get('scope')=='run' else []
        if self.target_buff_test.isChecked():
            scenario['char_buff_ids']=list(dict.fromkeys(scenario['char_buff_ids']+[
                self.target_buff_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.target_buff_list.count())
                if self.target_buff_list.item(i).checkState()==Qt.CheckState.Checked]))
            scenario['char_buff_absent_ids']=[bid for bid in scenario['char_buff_absent_ids'] if bid not in scenario['char_buff_ids']]
            scenario['char_buff_pending_ids']=[bid for bid in scenario['char_buff_pending_ids'] if bid not in scenario['char_buff_ids']]
        fields=state.get('fields',{})
        scenario['unconfirmed_training']=[label for key,label in [('elite','精英阶段'),('trust','信赖'),
            ('potential','潜能'),('module_id','模组'),('module_level','模组阶段')] if key not in fields]
        known_ranks=state.get('skill_ranks',{})
        if self.skill_rank_selection()['manual_reference_applied']:
            scenario['unconfirmed_training'].append('所选技能等级（已选账号参考，局外模拟）')
        elif self.skill_rank_selection().get('common_reference_applied'):
            scenario['unconfirmed_training'].append('所选技能等级（已选本局公共等级来源参考，未直接读取）')
        elif str(self.skill.currentData()) not in known_ranks and self.skill.currentData() not in known_ranks:
            scenario['unconfirmed_training'].append('所选技能等级')
        if 'level' not in fields and not self.level_override:scenario['unconfirmed_training'].append('当前等级')
        if fields and state.get('scope')!='run':
            scenario['unconfirmed_training'].append('本局实际培养（当前为干员详情档案）')
        if state.get('scope')=='run':
            confirmed=state['run_confirmed_fields']
            scenario['unconfirmed_training'] += [label+'（账号参考）' for key,label in
                [('level','本局等级'),('elite','本局精英阶段'),('trust','本局信赖'),('potential','本局潜能'),
                 ('module_id','本局模组'),('module_level','本局模组阶段')] if key in fields and key not in confirmed]
        scenario['inventory_status']=self.run.inventory_status() if self.auto_relics.isChecked() else {
            'source':'manual_test','complete':True,'recognized':len(ids),'expected_count':None}
        if self.auto_relics.isChecked():scenario['relic_history_context']=self.run.relic_history_context()
        scenario['run_config']=self.run.state.get('config',{})if self.calculation_scope.currentData()=='run'else{}
        target=self.target_enemy.currentData()
        self.defense.setEnabled(target is None);self.resistance.setEnabled(target is None)
        if target:
            scenario['target_enemy']=dict(target)
            if target['enemy_id']=='enemy_2148_shorbb':scenario['target_enemy']['orb_mode']=self.orb_mode.currentData()
        if self.limit_window.isChecked():
            scenario['window_seconds'] = self.window_seconds.value()
        if self.operator.currentData()=='mechanist' and self.skill.currentData()==2 and self.shield_duration_known.isChecked():
            scenario['skill_duration_seconds']=self.shield_duration.value()
        try:
            profile=catalog()['operators'][op]
            needed=set()
            for rid in ids:
                for effect in active_effects(mechanics()['relics'][rid],rid):
                    if effect.get('target_enemy_id') and target and target['enemy_id']!=effect['target_enemy_id']:continue
                    if matches(effect,profile) or any(matches(effect,t,token=True) for t in profile.get('tokens',{}).values()):
                        if effect.get('condition') and effect['condition']!='emergency_hire':needed.add(effect['condition'])
                        if effect.get('recipient_condition'):needed.add(effect['recipient_condition'])
                        if effect.get('loss_pending_condition'):needed.add(effect['loss_pending_condition'])
                        if effect.get('unit_condition') and profile.get('tokens'):needed.add('token_conditions')
                        if effect.get('enemy_level'):needed.add('enemy_level_type')
            if op=='mechanist' and scenario.get('mechanist_module_static_reference'):
                needed.add('mechanist_target_blocker')
            if op=='char_133_mm' and scenario.get('mei_module_static_reference'):
                needed.add('mei_target_motion')
            self.damage_form.setRowVisible(self.relic_context,bool(needed))
            self.damage_form.labelForField(self.relic_context).setText('局外情景条件（测试）' if needed & {'mechanist_target_blocker','mei_target_motion'} else '当前藏品条件（测试）')
            examples={'mei_target_motion':'fly','mechanist_target_blocker':'own_token','gold':25,'parts_count':3,'empty_slots':4,'current_hp_ratio':.65,'deployed_casters':2,'adjacent_allies':1,
                'skill_cast_stacks':1,'altar_stacks':3,'chitin_recipient':1,'battle_start_shields':1,'blocked_enemies':1,
                'probe_stacks':2,'fire_rod_stacks':3,'deployment_hp_ratio':.65,'deployment_loss_unused':1,'enemy_level_type':'ELITE',
                'grudge_stacks':100,'deployed_seconds':80,'near_protection_point':1,'enemy_first_damage_unused':1,
                'entered_zone_count':2,'active_other_aura_sources':1,'mercenary_recipient':1,'mercenary_stacks':1,
                'token_conditions':{tid:{'blocked_enemies':1} for tid in profile.get('tokens',{})}}
            labels={'mechanist_target_blocker':'当前目标阻挡身份：self本体、own_token所属召唤物、other其他单位、none未阻挡、unknown未确认；不能用人数代替。此值仅来自手动局外声明。','parts_count':'当前零件箱实有零件数量（不是容量或估价）；悲伤的红计数上限99',
                'mei_target_motion':'fly声明当前目标满足原生FLY_ONLY；not_fly不满足；unknown未确认。只接受手动局外声明，不由敌人基础分类或浮空参数推断。',
                'altar_stacks':'圆石祭坛实际层数（非战斗次数，最多10）','chitin_recipient':'当前干员是否获得几丁质刺刃（0/1）',
                'battle_start_shields':'开战时的对局护盾值（不是屏障）','blocked_enemies':'本体实际阻挡敌人数（不是阻挡上限）',
                'probe_stacks':'探测先锋实际层数（最多99）','token_conditions':'各召唤物独立阻挡条件（不继承本体）'}
            labels.update(empty_slots='零件箱空栏数（容量减已持有数量，不能以零件数代替）',
                grudge_stacks='仇名录实际击杀叠层（独立乘算，最多999；不由战斗次数推断）',
                deployed_seconds='当前干员已在场秒数（局外条件，不读取实时站位）',
                near_protection_point='当前干员位于蓝色目标点周围八格（0/1，局外条件）',
                enemy_first_damage_unused='当前技能开始时，该干员对本目标的首次伤害尚未触发（0/1）',
                entered_zone_count='已累计进入的新区域计数（非当前主楼层；不能用楼层号替代）',
                active_other_aura_sources='犬植浆当前生效的其他干员光环数，已排除自身及阻挡失效条件（局外情景）',
                mercenary_recipient='当前干员是否为佣兵饰物的实际受益者（0/1）',
                mercenary_stacks='佣兵饰物当前总层数，包含初始1层，最多10层；不是额外完美作战次数',
                fire_rod_stacks='厄运火杆实际层数，0–99；不能由楼层或任意战斗胜利次数推断',
                deployment_hp_ratio='他缚本次部署损血事件前生命比例（0–1，独立局外参考，不读取实时生命）',
                deployment_loss_unused='本次部署他缚损血是否尚未触发（0/1）；重算不推进此状态，退场后新部署需重新确认情景')
            self.relic_context.setPlaceholderText('局外情景示例（不会自动套用）：'+json.dumps({k:examples.get(k,0) for k in sorted(needed)},ensure_ascii=False))
            self.relic_context.setToolTip('只使用当前适用藏品或已选模组参考的条件；留空保持未确认，测试值不写入本局记忆。\n'+
                '\n'.join(k+'：'+labels.get(k,'当前藏品所需的明确计算条件') for k in sorted(needed)))
            resources=self.run.calculation_resources()
            context={name:r['value'] for name,r in resources.items() if name in needed and name not in ('mechanist_target_blocker','mei_target_motion')}
            parts=resources.get('parts_count',{})
            if 'empty_slots' in needed and isinstance(parts.get('capacity'),int) and isinstance(parts.get('value'),int):
                context['empty_slots']=parts['capacity']-parts['value']
            if needed and self.relic_context.toPlainText().strip():
                preview=parse_preview_object(self.relic_context.toPlainText(),'藏品测试条件')
                context.update({k:v for k,v in preview.items() if k in needed})
            if 'enemy_level_type' in context:scenario['enemy_level_type']=context.pop('enemy_level_type')
            scenario['relic_context']=context
            scenario['relic_context_source']='本局最近确认的计数；测试条件仅用于预览'
            scenario['timing_mode']='frames' if self.frame_timing.isChecked() else 'continuous'
            if self.timing_scenario.toPlainText().strip():
                scenario['timing']=parse_preview_object(self.timing_scenario.toPlainText(),'战斗时序情景')
            if op=='char_1050_chen3' and self.chen_motion_orientation.currentData() is not None:
                scenario['chen_motion_orientation']=self.chen_motion_orientation.currentData()
            if self.frame_timing.isChecked():
                for field,widget in (('normal_animation_reference',self.normal_animation_reference),
                                     ('animation_reference',self.skill_animation_reference)):
                    if widget.currentData() is not None:
                        scenario.setdefault('timing',{})[field]=widget.currentData()
            result = calculate_damage(scenario)
            apply_relic_history_notice(scenario,result)
            if self.target_buff_test.isChecked():
                result['estimate']['notes'].insert(0,'当前启用个人强化测试；测试选项不代表从本局画面读取到的强化，也不写入记忆。')
            self.damage_result = {'scenario':scenario,'result':result}
            if self.calculation_scope.currentData()=='archive':self.damage_result['calculation_mode']='archive'
            for receive in self._scenario_receivers:receive(scenario)
            self.charge_timeline_button.setEnabled(op=='mechanist' and scenario['skill']==3)
            self.shield_timeline_button.setEnabled(op=='mechanist' and scenario['skill']==2)
            from rouge.engine.healing_budget import healing_sources
            self.healing_budget_button.setEnabled(bool(healing_sources(result)))
            self.skill_upgrade_button.setEnabled(True)
            self.enemy_comparison_button.setEnabled(True)
            self.scenario_library_button.setEnabled(True)
            from rouge.engine.damage_budget import damage_sources
            self.damage_budget_button.setEnabled(bool(damage_sources(result)))
            self.render_damage()
        except Exception as error:
            self.damage_result=None
            self.show_damage_text(str(error))

    def sync_animation_references(self,op,skill):
        from rouge.data_ref.animation_reference import choices as animation_choices, label as animation_label
        key=(op,skill)
        widgets=(self.normal_animation_reference,self.skill_animation_reference)
        if key!=self.animation_preview_key:
            if self.animation_preview_key is not None:
                self.animation_previews[self.animation_preview_key]=[w.currentData() for w in widgets]
            saved=self.animation_previews.get(key,[None,None])
            for index,widget in enumerate(widgets):
                widget.blockSignals(True);widget.clear();widget.addItem('沿用现有参考（未绑定动作）',None)
                for record in animation_choices(op,skill,normal=index==0) if op and skill else []:
                    widget.addItem(animation_label(record),record['id'])
                found=widget.findData(saved[index]);widget.setCurrentIndex(max(0,found))
                widget.blockSignals(False)
            self.animation_preview_key=key
        for widget in widgets:
            self.damage_form.setRowVisible(widget,self.frame_timing.isChecked() and widget.count()>1)
        if key!=self.chen_motion_preview_key:
            if self.chen_motion_preview_key is not None:
                self.chen_motion_previews[self.chen_motion_preview_key]=self.chen_motion_orientation.currentData()
            self.chen_motion_orientation.blockSignals(True)
            found=self.chen_motion_orientation.findData(self.chen_motion_previews.get(key))
            self.chen_motion_orientation.setCurrentIndex(max(0,found))
            self.chen_motion_orientation.blockSignals(False)
            self.chen_motion_preview_key=key
        self.damage_form.setRowVisible(self.chen_motion_orientation,op=='char_1050_chen3' and skill in (1,2,3))

    def sync_target_buffs(self,op):
        if self.target_preview_operator!=op:
            if self.target_preview_operator is not None:
                self.target_buff_previews[self.target_preview_operator]=[
                    self.target_buff_list.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.target_buff_list.count())
                    if self.target_buff_list.item(i).checkState()==Qt.CheckState.Checked]
            self.target_buff_list.blockSignals(True);self.target_buff_list.clear()
            profession=operator_profiles()[op]['profession'] if op in operator_profiles() else None
            for bid,buff in mechanics()['char_buffs'].items():
                active,_,pending,_=partition(buff,bid)
                if not profession or pending or not active:continue
                if buff['required_profession'] and profession not in buff['required_profession'].split('|'):continue
                item=QListWidgetItem(buff['name']);item.setData(Qt.ItemDataRole.UserRole,bid)
                item.setIcon(QIcon(str(ROOT/'rouge/data/relic-icons'/f'{buff["relic_id"]}.png')))
                item.setToolTip(buff['raw']['functionDesc']+'\n仅当前干员测试；未确认领取者时不自动套用。')
                item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked if bid in self.target_buff_previews.get(op,[]) else Qt.CheckState.Unchecked)
                self.target_buff_list.addItem(item)
            self.target_buff_list.blockSignals(False);self.target_preview_operator=op
        self.damage_form.setRowVisible(self.target_buff_list,self.target_buff_test.isChecked() and self.target_buff_list.count()>0)
        from rouge.ui.run_metadata_view import format_run_buff_status
        self.target_buff_status.setText(format_run_buff_status(self.current_run_operator_state(),mechanics()['char_buffs']))

    def render_damage(self):
        from rouge.engine.reporting import format_report
        if not self.damage_result:return
        if self.raw_damage.isChecked():
            self.show_damage_text(json.dumps(self.damage_result,ensure_ascii=False,indent=2))
        else:
            text=format_report(self.damage_result['result'],technical=self.damage_technical.isChecked())
            if self.damage_result.get('calculation_mode')=='archive':text='档案预览 · 未套用本局分队与难度\n'+text
            self.show_damage_text(text)

    def show_damage_text(self,text):
        target=self.target_enemy.currentData() or {}
        key=(self.operator.currentData(),self.skill.currentData(),self.raw_damage.isChecked(),self.calculation_scope.currentData(),
             self.damage_technical.isChecked(),
             self.target_stage.currentData(),target.get('enemy_id'),target.get('level'))
        keep=self.damage_detail_key==key;selected=self.damage_sections.currentText()if keep else '总览'
        changed=replace_text(self.damage_text,text,preserve=keep)
        if changed:
            with QSignalBlocker(self.damage_sections):
                self.damage_sections.clear();self.damage_sections.addItem('总览',None)
                block=self.damage_text.document().firstBlock()
                while block.isValid():
                    heading=block.text()
                    if heading.startswith('【')and heading.endswith('】'):
                        self.damage_sections.addItem(heading[1:-1],'mechanism-block-'+str(block.blockNumber()))
                    block=block.next()
                self.damage_sections.setCurrentIndex(max(0,self.damage_sections.findText(selected)))
        self.damage_detail_key=key


    def save_settings(self):
        try:
            profile = self.profile.text().strip()
            key = self.key.text()
            if key:
                save_key(profile, key)
                self.key.clear()
            data = {'profile':profile,'base_url':self.base_url.text().strip(),
                    'model':self.model.text().strip(),'protocol':self.protocol.currentData()}
            SETTINGS.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf-8')
            self.chat_status.setText('配置已保存；密钥由 Windows 凭据管理器保存。')
        except Exception:
            self.chat_status.setText('配置或凭据保存失败。')

    def load_settings(self):
        try:
            data = json.loads(SETTINGS.read_text(encoding='utf-8'))
            self.profile.setText(data.get('profile','default'))
            self.base_url.setText(data.get('base_url','https://api.deepseek.com'))
            self.model.setText(data.get('model',''))
            self.protocol.setCurrentIndex(max(0,self.protocol.findData(data.get('protocol','chat_completions'))))
        except (OSError,ValueError):
            pass


    def show_error(self, channel, message):
        if self.closing:
            return
        if channel=='capture':
            if self.session_recorder is not None:self.session_recorder.event('sample_failure',reason='capture_or_recognition',message=message)
            self.next_capture_attempt=time.monotonic()+1
            self.busy=bool(self.sample_jobs)
            self.recognition_mode.setEnabled(not self.busy)
            self.sample_button.setEnabled(not self.busy)
            self.connect_button.setEnabled(not self.busy)
            if self.vision.target and not win32gui.IsWindow(self.vision.target['hwnd']):
                self.vision.target=None
                self.invalidate_sampling()
                if self.vision.ready:self.vision.send(protocol.UnbindGameWindow(self.sample_epoch))
            stamp = time.strftime('%H:%M:%S',time.localtime(self.observation['captured_at'])) if self.observation else '无'
            status='地图已确认，其余信息尚未读完。' if (self.observation or {}).get('_sampling',{}).get('phase')=='map' else '未更新。'
            self.capture_status.setText(message+f' 上次观测时间：{stamp}；'+status+(' 自动采样继续监测。' if self.auto.isChecked() else ''))
        elif self.workspace is None:
            self.capture_status.setText(message)
            if self.compact_window is not None:
                self.compact_window.tray.showMessage('聊天连接',message)
        else:
            self.chat_status.setText(message)

    def _common_page_changed(self,*_):
        current=self.workspace.currentWidget()
        for panel in self.common_reference_panels.values():
            if panel is not current:panel.close_children()

    def reference_panel(self,category,*,activate=True):
        self.ensure_workspace()
        """Open the ordinary content page for an exact reference category."""
        if type(category)is not str or category not in self.common_reference_categories:return None
        panel=self.common_reference_panels[self.common_reference_categories[category]]
        index=panel.category.findData(category)
        if panel.category.currentIndex()!=index:panel.category.setCurrentIndex(index)
        panel.ensure_populated()
        if activate:
            for other in self.common_reference_panels.values():
                if other is not panel:other.close_children()
            self.workspace.setCurrentWidget(panel)
        return panel

    def closeEvent(self, event):
        if self._notes is not None:
            if self.player_notes.dirty and self.player_notes.autosave.isChecked():self.player_notes.save_pending()
            if self.player_notes.dirty:
                if self.diagnostic_layout:self.player_notes.show()
                else:self.show_compact();self.compact_window.open_saved_note(self.player_notes.content)
                self.player_notes.status.setText('笔记尚未保存，请保存或放弃后退出助手。');event.ignore();return
            self.player_notes.close()
        if self.public_statistics is not None:self.public_statistics.close()
        if self.public_archive is not None:self.public_archive.close()
        self.closing=True
        if self.compact_window is not None:self.compact_window.close()
        if self.workspace is not None:
            self.node_catalog._close_current_event_reference()
            self.node_catalog._close_shop_vault()
            for panel in self.common_reference_panels.values():panel.close_children()
        self.timer.stop()
        self.cancel_event.set()
        self.vision.close()
        self.desktop.close()
        event.accept()
        # The compact Tool window is not a Qt primary window. With the main
        # window hidden, accepting WM_CLOSE alone may leave its event loop alive.
        if self.compact_window is not None:QApplication.instance().quit()

def main(startup=None):
    backend = 'openvino-gpu' if '--gpu-ocr' in sys.argv[1:] else None
    app,dock=startup or prepare_dock()
    window=MainWindow(ocr_backend=backend,lazy=True,diagnostic_layout=True if '--diagnostic' in sys.argv else None)
    dock.attach(window,ROOT/'.local/player-shortcut.json')
    window.compact_window=dock
    dock.resources_refreshed.connect(window.reapply_sample_hud)
    dock.setEnabled(True)
    window.show_compact()
    def start_sampling():
        window.vision.start()
        window.auto.setChecked(True)
        # Prepare only the local renderer after the dock has painted.
        from rouge.ui.web_host.host import WebReferenceHost
        WebReferenceHost.shared(dock)
    QTimer.singleShot(0,start_sampling)
    sys.exit(app.exec())

if __name__=='__main__':
    main(startup)
