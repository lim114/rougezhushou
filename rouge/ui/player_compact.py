"""Video-style floating toolbar, with persistent read-only panels opened on demand."""
from functools import cached_property
from rouge.core.resources import PROJECT as PACKAGE_PROJECT_ROOT
from rouge.ui.control_cards import CARD_STYLE, card
from PySide6.QtCore import Qt,QPoint,Signal
from PySide6.QtGui import QRegion
from PySide6.QtWidgets import QDialog,QWidget,QSizePolicy,QVBoxLayout,QHBoxLayout,QGridLayout,QLabel,QPushButton,QCheckBox,QToolButton,QApplication,QPlainTextEdit,QComboBox,QTabWidget,QTabBar,QScrollArea




class CompactAssistant(QDialog):
    resources_refreshed = Signal()

    def __init__(self,owner=None,hotkey_path=None):
        super().__init__(owner,Qt.WindowType.Tool|Qt.WindowType.FramelessWindowHint)
        self.owner=owner;self.active_popup=None;self.inventory_popup=None;self.map_popup=None;self.setWindowTitle('黑流树海助手')
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground,True);self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating,True)
        self.buttons={};self.tool_buttons=[];self._dock_positioned=False;self.archive_popup=None;self.statistics_popup=None;self.workspace_popup=None
        self.enemy_strip=None
        self.chat_capsule=None
        self.battle_cache=None
        actions=[('当前作战','battle',lambda:self.open_current_battle()),('节点与事件','event',self.open_current_event),('地图与节点','map',self.open_map),('本局藏品','bag',self.open_inventory),('场景笔记','note',self.open_recent_notes),('干员与技能','calc',self.open_operators),('工具设置','settings',lambda:self.present(self.settings_popup))]
        from rouge.ui.player_toolbar import DockButton,ORDER,NAMES
        by_name={name:(glyph,callback)for name,glyph,callback in actions}
        for name,label in zip(ORDER,NAMES):
            glyph,callback=by_name[name];button=DockButton(label,glyph,self)
            button.setAccessibleName(name);button.clicked.connect(callback)
            button.hoverChanged.connect(self._hover_tool);button.dragged.connect(lambda delta:self._move_dock(self.pos()+delta))
            self.buttons[name]=button;self.tool_buttons.append(button)
        self.actions_by_name=by_name
        self._layout_dock()
        self.set_pinned(True)
        if owner is None:
            self.setEnabled(False)
        else:
            self.attach(owner,hotkey_path)

    def attach(self,owner,hotkey_path):
        from rouge.ui.player_overview import overview_facts
        if self.owner is None:
            self.owner=owner
            self.setParent(owner,self.windowFlags())
        by_name=self.actions_by_name
        self._reference_window=None
        self.overlay_web_pages={}
        overview = QWidget()
        overview_layout = QVBoxLayout(overview)
        overview_stats = card(overview_layout, '本局状态')
        self.context = QLabel()
        self.context.setWordWrap(True)
        overview_stats.addWidget(self.context)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(8)
        self.cards = {}
        for i, name in enumerate(overview_facts(owner.run.state)):
            value = QLabel()
            value.setWordWrap(True)
            value.setObjectName('controlValue')
            self.cards[name] = value
            grid.addWidget(QLabel(name), i // 2 * 2, i % 2)
            grid.addWidget(value, i // 2 * 2 + 1, i % 2)
        overview_stats.addLayout(grid)
        overview_actions = card(overview_layout, '对局资料')
        self.scene_button = QPushButton('最近节点 · 事件、关卡与敌人资料')
        self.scene_button.clicked.connect(self.open_scene_battle)
        overview_actions.addWidget(self.scene_button)
        self.replay_button = QPushButton('查看本局读取记录')
        self.replay_button.clicked.connect(self.open_replay)
        overview_actions.addWidget(self.replay_button)
        self.team_button = QPushButton('本局队伍 · 职业与培养')
        self.team_button.clicked.connect(self.open_team)
        overview_actions.addWidget(self.team_button)
        self.scene_popup = self.exchange_popup = self.replay_popup = self.dps_popup = self.team_popup = None
        self.overview_content = overview

        settings = QWidget()
        settings_layout = QVBoxLayout(settings)
        settings_layout.setSpacing(10)
        navigation = card(settings_layout, '资料与连接')
        self.session_controls = None
        for name, callback in [('本局概况', lambda: self.present(self.overview_popup)),
                               ('对局记录复盘', self.open_replay), ('聊天分析', self.open_chat)]:
            button = QPushButton(name)
            button.clicked.connect(callback)
            navigation.addWidget(button)
            self.buttons[name] = button
        layout = card(settings_layout, '窗口与快捷键')
        self.pin = QCheckBox('保持置顶')
        self.pin.setChecked(True)
        self.pin.toggled.connect(self.set_pinned)
        layout.addWidget(self.pin)
        from rouge.ui.player_hotkey import GlobalHotkey,load_preferences,DEFAULT
        self.hotkey_path=hotkey_path;self.hidden_windows=None;self.hotkey=GlobalHotkey(self)
        self.hotkey.triggered.connect(self.toggle_visibility)
        self.hotkey_preferences,load_warning=load_preferences(hotkey_path)if hotkey_path is not None else({'enabled':False,'shortcut':DEFAULT,'allow_single':False},'')
        self.hotkey_enabled=QCheckBox('启用全局呼出 / 收起');self.hotkey_enabled.setChecked(self.hotkey_preferences['enabled']);layout.addWidget(self.hotkey_enabled)
        self.hotkey_keys=QComboBox();self.hotkey_keys.setEditable(True);self.hotkey_keys.addItems([DEFAULT,'Ctrl+Shift+F10','Alt+Space','Tab']);self.hotkey_keys.setCurrentText(self.hotkey_preferences['shortcut']);layout.addWidget(self.hotkey_keys)
        self.hotkey_single=QCheckBox('允许占用单独按键（例如 Tab）');self.hotkey_single.setChecked(self.hotkey_preferences['allow_single']);layout.addWidget(self.hotkey_single)
        warning=QLabel('单独 Tab 会影响其他程序的切换或游戏按键。\n建议使用 Ctrl+Alt+Space；收起不会关闭笔记或清空本局。');warning.setWordWrap(True);layout.addWidget(warning)
        self.hotkey_apply=QPushButton('应用快捷键');self.hotkey_apply.clicked.connect(self.apply_hotkey);layout.addWidget(self.hotkey_apply)
        self.hotkey_status=QLabel();self.hotkey_status.setWordWrap(True);layout.addWidget(self.hotkey_status)
        self.hide_button=QPushButton('收起助手（用快捷键恢复）');self.hide_button.clicked.connect(self.toggle_visibility);layout.addWidget(self.hide_button)
        ok,message=self.hotkey.configure(**self.hotkey_preferences);self.hotkey_status.setText((load_warning+'\n'if load_warning else'')+message);self.hide_button.setEnabled(ok and self.hotkey.binding is not None)
        layout = card(settings_layout, '游戏窗口与提示')
        self.binding_enabled=QCheckBox('玩家小窗跟随明日方舟窗口');self.binding_enabled.setChecked(True);layout.addWidget(self.binding_enabled)
        self.game_hover_enabled=QCheckBox('在游戏藏品上停留5秒后读取资料');self.game_hover_enabled.setChecked(True);layout.addWidget(self.game_hover_enabled)
        self.binding_status=QLabel('尚未找到游戏；可先独立查阅。');self.binding_status.setWordWrap(True);layout.addWidget(self.binding_status)
        public=QPushButton('路标资料：藏品池与节点事件');public.clicked.connect(self.open_archive);navigation.addWidget(public)
        stat=QPushButton('节点历史统计');stat.clicked.connect(self.open_statistics);navigation.addWidget(stat)
        self.note_library=None;self.note_library_page=None;self.note_library_button=QPushButton('查找本机场景笔记');self.note_library_button.clicked.connect(self.open_note_library);navigation.addWidget(self.note_library_button)
        self.settings_scroll=QScrollArea(self);self.settings_scroll.hide();self.settings_scroll.setWidgetResizable(True);self.settings_scroll.setWidget(settings)
        self.recent_notes_popup=None
        # Retain programmatic shortcut compatibility; statistics lives in the settings menu.
        self.buttons['节点统计']=stat
        from rouge.ui.player_game_binding import GameWindowBinding
        self.game_binding=GameWindowBinding(self,owner);self.binding_enabled.toggled.connect(self.game_binding.set_enabled)
        from rouge.ui.player_game_hover import GameHover
        self.game_hover=GameHover(self,owner);self.game_hover_enabled.toggled.connect(self.game_hover.set_enabled)
        from pathlib import Path
        from rouge.ui.player_overlay_settings import OverlayPreferences
        self.overlay_preferences=OverlayPreferences(Path(hotkey_path).with_name('player-map-overlay.json')if hotkey_path is not None else None)
        self._game_overlay=None
        self.map_overlay_enabled=QCheckBox('游戏地图显示所选节点类型（只读）');layout.addWidget(self.map_overlay_enabled)
        self.map_overlay_enabled.setChecked(self.overlay_preferences.enabled)
        self.map_overlay_enabled.setToolTip(self.overlay_preferences.warning or '自动保存开关；仅在已确认的当前游戏地图显示。')
        self.map_overlay_enabled.toggled.connect(self.set_map_overlay_enabled)
        from rouge.ui.enemy_avatar_strip import EnemyAvatarStrip
        self.enemy_enabled=QCheckBox('确认作战节点时显示本关敌人头像条')
        layout.addWidget(self.enemy_enabled)
        maintenance = card(settings_layout, '维护')
        self.expand = QPushButton('展开完整诊断工作区')
        self.expand.clicked.connect(self.open_full)
        maintenance.addWidget(self.expand)
        close = QPushButton('退出助手')
        close.clicked.connect(self.exit_application)
        maintenance.addWidget(close)
        self.enemy_enabled.setChecked(self.overlay_preferences.data.get('enemy_avatars',True) is True)
        self.enemy_strip=EnemyAvatarStrip(self)
        self.enemy_enabled.toggled.connect(self.set_enemy_enabled)
        self.game_binding.timer.timeout.connect(self.enemy_strip.refresh)
        from rouge.ui.hidden_notice import HiddenNotice
        self.hidden_notice = HiddenNotice(self)
        self.game_binding.timer.timeout.connect(self.hidden_notice.refresh)
        from rouge.ui.player_chat_capsule import ChatCapsule
        self.chat_capsule=ChatCapsule(self)
        self.game_binding.timer.timeout.connect(self.chat_capsule.place)
        self.refresh()
        from PySide6.QtWidgets import QSystemTrayIcon,QMenu
        self.tray=QSystemTrayIcon(self.tool_buttons[0].normal_icon,self);self.tray.setToolTip('黑流树海助手')
        self.tray_menu=QMenu(self)
        from rouge.ui.player_toolbar import ORDER
        for label in ORDER:
            action=by_name[label][1]
            self.tray_menu.addAction(label).triggered.connect(lambda _checked=False,callback=action:self._open_from_tray(callback))
        self.tray_menu.addSeparator()
        for label in ('本局概况','聊天分析','节点统计','对局记录复盘'):
            self.tray_menu.addAction(label).triggered.connect(
                lambda _checked=False,key=label:self._open_from_tray(self.buttons[key].click))
        self.tray_menu.addSeparator();self.tray_menu.addAction('退出助手').triggered.connect(self.exit_application)
        self.tray.setContextMenu(self.tray_menu)
        self.tray.activated.connect(lambda reason:self._open_from_tray(self.buttons['本局概况'].click)if reason==QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()

    @property
    def reference_window(self):
        if self._reference_window is None:
            from rouge.ui.player_reference_window import ReferenceWindow
            self._reference_window = ReferenceWindow(self)
        return self._reference_window

    @cached_property
    def overview_popup(self):
        from rouge.ui.player_reference_window import ToolPage
        page = ToolPage('本局概况', self.overview_content, self, on_show=self.refresh, extra_style=CARD_STYLE)
        page.resize(460, 350)
        return page

    @cached_property
    def settings_popup(self):
        from rouge.ui.player_reference_window import ToolPage
        page = ToolPage('工具设置', self.settings_scroll, self, on_show=self.refresh, extra_style=CARD_STYLE)
        page.resize(420, 570)
        return page

    def install_session_controls(self):
        if self.session_controls is None:
            from rouge.ui.player_session_controls import SessionControls

            self.session_controls = SessionControls(self.owner)
            self.settings_scroll.widget().layout().insertWidget(0, self.session_controls)

    def confirm_new_run(self):
        self.session_controls.confirm_new_run()

    @property
    def game_overlay(self):
        # First sampling configuration or first map interaction needs the overlay.
        if self._game_overlay is None:
            from rouge.ui.player_game_map import GameMapOverlay
            self._game_overlay=GameMapOverlay(self,self.owner,statistics_source=self.owner.node_statistics_source())
            self._game_overlay.selectedNodeChanged.connect(self.enemy_strip.refresh)
            self._game_overlay.set_enabled(self.map_overlay_enabled.isChecked())
        return self._game_overlay

    def set_map_overlay_enabled(self,value):
        self.game_overlay.set_enabled(value)
        warning=self.overlay_preferences.save(value)
        self.map_overlay_enabled.setToolTip(warning or '自动保存开关；仅在已确认的当前游戏地图显示。')

    def set_enemy_enabled(self,value):
        self.enemy_strip.refresh()
        warning=self.overlay_preferences.save(self.map_overlay_enabled.isChecked(),enemy_avatars=value)
        self.enemy_enabled.setToolTip(warning)

    @cached_property
    def battle_directory(self):
        from rouge.ui.toolbar_readers import BattleDirectory,directory_page
        return directory_page(self,'关卡目录',BattleDirectory(self))

    @cached_property
    def event_directory(self):
        from rouge.ui.current_event_directory_view import CurrentEventDirectoryPanel
        from rouge.ui.toolbar_readers import directory_page
        return directory_page(self,'事件目录',CurrentEventDirectoryPanel())

    def confirmed_battle(self):
        from rouge.ui.toolbar_readers import confirmed_battle
        return confirmed_battle(self)

    def open_current_battle(self,expected=None,enemy=None):
        stage=self.confirmed_battle()
        if expected is not None and expected is not stage:
            self.enemy_strip.refresh()
            return False
        page=self.battle_directory
        if stage and page.prepare() and page.panel.open_stage(stage['id'],enemy):
            return True
        return self.present(page)

    def open_current_event(self):
        from rouge.ui.toolbar_readers import open_event
        return open_event(self)

    def _open_from_tray(self,callback):
        if self.hidden_windows is not None:self.toggle_visibility()
        return callback()
    def _layout_dock(self):
        from rouge.ui.player_toolbar import DIAMETER,GAP
        right=self.x()+self.width();x=2;region=QRegion()
        for button in self.tool_buttons:
            button.move(x,2)
            # Leave antialiased edge pixels intact; only the spaces between tools
            # are removed from the native input region.
            region=region.united(QRegion(button.geometry()));x+=button.width()+GAP
        self.setFixedSize(x-GAP+2,DIAMETER+4);self.setMask(region)
        if self._dock_positioned:self._move_dock(QPoint(right-self.width(),self.y()))
    def _move_dock(self,position):
        screen=QApplication.screenAt(position+self.rect().center())or self.screen();area=screen.availableGeometry()
        binding=getattr(self,'game_binding',None)
        if binding is not None and binding.enabled and binding.snapshot is not None and binding.snapshot['active']:
            from rouge.ui.player_game_binding import outside_position
            position=outside_position(binding.snapshot['logical_client'],area,self.size(),position)
            if position is None:return
        self.move(max(area.left(),min(position.x(),area.right()-self.width()+1)),max(area.top(),min(position.y(),area.bottom()-self.height()+1)))
    def _hover_tool(self,button):
        for item in self.tool_buttons:item.set_expanded(item is button)
        from PySide6.QtWidgets import QToolTip
        if button is None:QToolTip.hideText()
        else:QToolTip.showText(button.mapToGlobal(QPoint(0,button.height()+8)),button.label,button)
    def showEvent(self,event):
        super().showEvent(event)
        if not self._dock_positioned:
            area=self.screen().availableGeometry();self._dock_positioned=True
            self._move_dock(QPoint(area.right()-self.width()-15,area.bottom()-self.height()-11))
        if self.enemy_strip:self.enemy_strip.refresh()
        if self.chat_capsule:self.chat_capsule.place()
    def moveEvent(self,event):
        super().moveEvent(event)
        if self.enemy_strip:self.enemy_strip.place()
        if self.chat_capsule:self.chat_capsule.place()

    def hideEvent(self,event):
        if self.enemy_strip:self.enemy_strip.hide()
        if self.chat_capsule:self.chat_capsule.hide_companions()
        from PySide6.QtWidgets import QToolTip
        QToolTip.hideText()
        for button in self.tool_buttons:button.set_expanded(False,animate=False)
        super().hideEvent(event)
    def apply_hotkey(self):
        from rouge.ui.player_hotkey import save_preferences
        desired={'enabled':self.hotkey_enabled.isChecked(),'shortcut':self.hotkey_keys.currentText(),'allow_single':self.hotkey_single.isChecked()}
        try:
            ok,message=self.hotkey.configure(**desired)
        except ValueError as error:self.hotkey_status.setText(str(error));return
        if ok:
            desired['shortcut']=self.hotkey.shortcut
            self.hotkey_preferences=desired;self.hotkey_keys.setCurrentText(self.hotkey.shortcut)
            try:
                if self.hotkey_path is not None:save_preferences(self.hotkey_path,desired)
            except OSError as error:message+='\n'+str(error)+' 本次仍可用，重启后不会保留。'
        self.hotkey_status.setText(message);self.hide_button.setEnabled(self.hotkey.binding is not None)
    def toggle_visibility(self):
        if self.owner.closing:return
        app=QApplication.instance()
        if app.activeModalWidget()is not None:return
        if self.hidden_windows is None:
            self.game_hover.invalidate()
            if self.map_popup is not None:
                self.map_popup.panel.hover_timer.stop();self.map_popup.panel.leave_timer.stop()
            from rouge.ui.player_game_binding import parent_chain
            found=[];managed=set(self.game_binding.surfaces())
            for widget in app.topLevelWidgets():
                chain=parent_chain(widget)
                if self.owner in chain and widget.isVisible()and widget not in managed:found.append((len(chain),widget))
            self.hidden_windows=[widget for _,widget in sorted(found,key=lambda row:row[0])]
            for widget in self.hidden_windows:widget.setProperty('playerSuspended',True)
            self.game_binding.apply(self.game_binding.snapshot)
            for widget in self.hidden_windows:widget.hide()
        else:
            from shiboken6 import isValid
            from rouge.ui.player_game_binding import retained_window
            while self.hidden_windows:
                widget=self.hidden_windows.pop(0)
                if isValid(widget):
                    if retained_window(widget):widget.show();widget.raise_()
                    widget.setProperty('playerSuspended',False)
            self.hidden_windows=None;self.game_binding.apply(self.game_binding.snapshot)
            if self.chat_capsule:self.chat_capsule.place()
    def set_pinned(self,value):
        visible=self.isVisible();self.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,value)
        if self.enemy_strip:
            self.enemy_strip.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,value)
        if self.chat_capsule:self.chat_capsule.set_pinned(value)
        if visible:self.show()
    def present(self,popup):
        host=self.reference_window;visible=host.isVisible();page_visible=popup.isVisible()
        if bool(host.windowFlags()&Qt.WindowType.WindowStaysOnTopHint)!=self.pin.isChecked():host.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,self.pin.isChecked())
        if not host.present(popup):return False
        self.active_popup=popup
        if page_visible and popup.on_show is not None:self.refresh()
        if not visible:
            screen=self.screen().availableGeometry();size=host.size();x=max(screen.left(),min(self.x(),screen.right()-size.width()+1));y=self.y()-size.height()-8
            if y<screen.top():y=min(self.y()+self.height()+8,screen.bottom()-size.height()+1)
            snapshot=self.game_binding.snapshot if self.game_binding.enabled else None
            if snapshot and snapshot['active']:
                from rouge.ui.player_game_binding import outside_position
                client=snapshot['logical_client'];position=outside_position(client,screen,size)
                if position is None:
                    x=screen.right()-size.width()+1 if screen.right()-client.right()>=client.left()-screen.left()else screen.left()
                    y=max(screen.top(),min(client.top(),screen.bottom()-size.height()+1));position=QPoint(x,y)
                host.move(position)
            else:host.move(x,max(screen.top(),y))
        return True
    def visible_current_resource_strips(self):
        strips = []
        if self.inventory_popup and self.inventory_popup.resources.isVisible():
            strips.append(self.inventory_popup.resources)
        if self.map_popup:
            panel = self.map_popup.panel
            if panel.resources.isVisible() and not (panel.view.graph and panel.view.historical):
                strips.append(panel.resources)
        return strips

    def update_current_hud(self, resources):
        from rouge.ui.player_resource_facts import hud_rows
        rows = {row['key']: row for row in hud_rows(resources)}
        for strip in self.visible_current_resource_strips():
            strip.set_rows([rows.get(row['key'], row) for row in strip.rows])

    def refresh(self):
        from rouge.ui.player_overview import overview_facts
        from rouge.ui.player_context import recent_content
        title=recent_content(self.owner.run.state);self.context.setText('最近读取：'+title if title else'本局信息 · 等待读取节点详情')
        from rouge.ui.player_resource_facts import inventory_summary, resource_rows
        state = self.owner.run.state
        inventory = inventory_summary(state)
        for key,value in overview_facts(state, inventory=inventory).items():self.cards[key].setText(value)
        self.buttons['场景笔记'].setEnabled(True);self.setToolTip(self.context.text())
        if self.recent_notes_popup and self.recent_notes_popup.isVisible():self.recent_notes_popup.panel.refresh()
        if self.inventory_popup and self.inventory_popup.isVisible():
            rows = resource_rows(state, inventory=inventory)
            facts = {r['key']: r for r in rows}
            popup = self.inventory_popup
            popup.resources.set_rows([r for r in rows if r['key']not in('items','parts','crew','valuation')])
            popup.navigation.setTabText(0,'收藏品 '+(''if inventory['complete']else'已读')+str(inventory['relics']))
            popup.navigation.setTabToolTip(0,facts['items']['note'])
            popup.navigation.setTabText(1,'零件箱 '+facts['parts']['value'])
            popup.navigation.setTabToolTip(1,facts['parts']['note'])
            popup.navigation.setTabText(2,'编队 '+facts['crew']['value'])
            popup.navigation.setTabToolTip(2,facts['crew']['note'])
            popup.navigation.setTabText(3,f'所有干员 {popup.operators.total}')
            popup.tools_button.setText(f"战术道具 {inventory['tools']}")
            current = popup.pages.currentWidget()
            if current is popup.parts:
                popup.panel.reload_sources()
            current.refresh()
            if current is popup.parts:popup.parts.refresh_exchange()
            if current is popup.operators:popup.navigation.setTabText(3,f'所有干员 {popup.operators.total}')
            # Independently open source cards still need current source data.
            if current is not popup.panel and popup.panel.hover_card.isVisible():popup.panel.refresh()
            if current is not popup.shop and popup.shop.source_card.isVisible():popup.shop.refresh()
        for popup in (self.map_popup,self.scene_popup,self.team_popup,self.replay_popup):
            if popup and popup.isVisible():popup.panel.refresh()
        if self.archive_popup is not None and self.archive_popup.isVisible():self.archive_popup.panel.reload_local()
        if self._reference_window is not None and self._reference_window.isVisible():
            page=self._reference_window.pages.currentWidget()
            if page is not None and (page.source_parent is not None or page in (self.__dict__.get('battle_directory'),self.__dict__.get('event_directory'))):page.prepare()
            elif self.map_popup is not None and not self.map_popup.isVisible() and self.map_popup.panel.reference_popup is not None:self.map_popup.panel.refresh()
        if self.exchange_popup and self.exchange_popup.isVisible():
            source=self.inventory_popup.panel;source.reload_sources()
            self.exchange_popup.panel.refresh_source(source.source_index.data if source.source_index else None,source.source_signature)
        self.enemy_strip.refresh()
        self.resources_refreshed.emit()

    def open_exchange(self,version,identity):
        from rouge.ui.player_reference_window import ToolPage
        if self.inventory_popup is None:self.open_inventory()
        source=self.inventory_popup.panel;source.reload_sources()
        if self.exchange_popup is None:
            from rouge.ui.player_exchange_view import ExchangePanel
            panel=ExchangePanel();panel.openPool.connect(self.open_archive_pool)
            self.exchange_popup=ToolPage('失与得 · 提供物与换入候选',panel,self,on_show=self.refresh);self.exchange_popup.panel=panel;self.exchange_popup.resize(830,670)
        self.exchange_popup.panel.bind(source.source_index.data if source.source_index else None,version,identity,source.source_signature)
        return self.present(self.exchange_popup)
    @cached_property
    def inventory_reader(self):
        from rouge.ui.player_inventory import InventoryPanel
        return InventoryPanel(self.owner.run,self.owner.inventory_cache)

    def open_replay(self):
        from rouge.ui.player_reference_notes import open_note
        from rouge.ui.player_replay import HISTORY_STYLE, ReplayPanel
        from rouge.ui.player_reference_window import ToolPage
        if self.replay_popup is None:
            panel=ReplayPanel(self.owner.run,source_panel=self.inventory_reader)
            panel.noteRequested.connect(lambda content:open_note(self.owner,content));self.replay_popup=ToolPage('对局记录',panel,self,on_show=self.refresh,theme='light',extra_style=HISTORY_STYLE,object_name='historyWindow');self.replay_popup.panel=panel
            panel.tabs.setCurrentWidget(panel.archive_page)
            new_run=QPushButton('开始新局');new_run.clicked.connect(self.confirm_new_run)
            self.replay_popup.header_bar.addWidget(new_run)
            self.replay_popup.resize(640,650)
        return self.present(self.replay_popup)
    def open_team(self):
        from rouge.ui.player_reference_window import ToolPage
        if self.team_popup is None:
            from rouge.ui.player_team import TeamPanel
            panel=TeamPanel(self.owner.run)
            panel.openOperator.connect(lambda identity:self.open_operators(identity=identity))
            self.team_popup=ToolPage('本局队伍 · 已招募干员',panel,self,on_show=self.refresh);self.team_popup.panel=panel;self.team_popup.resize(830,690)
        return self.present(self.team_popup)
    def open_note_library(self):
        from rouge.ui.player_note_library import NoteLibraryPanel
        from rouge.ui.player_reference_notes import open_reference
        from rouge.ui.player_reference_window import ToolPage
        if self.note_library is None:
            from rouge.ui.player_note_style import NOTE_STYLE
            self.note_library=NoteLibraryPanel(self.owner.player_notes.store.folder,defer_population=True)
            self.note_library_page=ToolPage('笔记目录',self.note_library,self,theme='light',extra_style=NOTE_STYLE,object_name='sceneNotesLibrary')
            self.note_library_page.panel=self.note_library;self.note_library_page.prepare=self.note_library.refresh;self.note_library_page.resize(800,430)
            refresh=QPushButton('刷新目录');refresh.setAutoDefault(False);refresh.clicked.connect(self.note_library.refresh);self.note_library_page.header_bar.addWidget(refresh)
            self.note_library.openContext.connect(lambda content:self.open_saved_note(content,allow_archived=True))
            self.note_library.openReference.connect(lambda content:open_reference(self.owner,content))
        return self.present(self.note_library_page)
    def open_saved_note(self,content,*,allow_archived=False):
        popup=self.notes_popup();ready=popup.panel.open_for_context(content,allow_archived=allow_archived)
        shown=self.present(popup)
        return ready and shown
    def notes_popup(self):
        from rouge.ui.player_reference_window import NotesPage
        if self.recent_notes_popup is None:
            from rouge.ui.player_inline_notes import InlineNotesPanel
            from rouge.ui.player_note_style import NOTE_STYLE
            panel=InlineNotesPanel(self.owner.run,self.owner.player_notes)
            self.recent_notes_popup=NotesPage('备忘录',panel,self,on_show=self.refresh,theme='light',extra_style=NOTE_STYLE,object_name='sceneNotesWindow');self.recent_notes_popup.panel=panel
            library=QPushButton('笔记目录');library.setAutoDefault(False);library.clicked.connect(self.open_note_library);self.recent_notes_popup.header_bar.addWidget(library)
            self.recent_notes_popup.resize(900,360)
        return self.recent_notes_popup
    def open_recent_notes(self):
        self.notes_popup()
        self.recent_notes_popup.panel.refresh(force=True);return self.present(self.recent_notes_popup)
    def open_scene_battle(self):
        from rouge.ui.player_reference_notes import open_note
        from rouge.ui.player_reference_window import ToolPage
        if self.scene_popup is None:
            from rouge.ui.player_recent_scene import RecentScenePanel
            panel=RecentScenePanel(self.owner.run);panel.noteRequested.connect(lambda content:open_note(self.owner,content));self.scene_popup=ToolPage('最近节点资料',panel,self,on_show=self.refresh);self.scene_popup.panel=panel;self.scene_popup.resize(760,600)
        return self.present(self.scene_popup)
    def open_inventory(self):
        from rouge.ui.player_shop_memory import ShopMemoryPanel
        from rouge.ui.player_reference_window import ToolPage
        if self.inventory_popup is None:
            panel=self.inventory_reader;panel.openReference.connect(self.open_inventory_reference)
            panel.openPoolReference.connect(self.open_archive_pool)
            from rouge.ui.player_parts import PartsPanel
            from rouge.ui.player_tools import ToolsPanel
            pages=QTabWidget()
            pages.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored)
            parts=PartsPanel(self.owner.run);tools=ToolsPanel(self.owner.run)
            from rouge.ui.player_exchange_view import related_exchanges
            panel.openExchangeReference.connect(self.open_exchange)
            parts.exchange_lookup=lambda identity:bool(panel.source_index and related_exchanges(panel.source_index.data,panel.version.currentData(),identity))
            parts.exchangeRequested.connect(lambda identity:self.open_exchange(panel.version.currentData(),identity))
            pages.addTab(panel,'收藏品');pages.addTab(tools,'战术道具');pages.addTab(parts,'零件箱资料')
            shop=ShopMemoryPanel(self.owner.run,panel);pages.addTab(shop,'商店记录')
            from rouge.ui.player_team import TeamPanel, AllOperatorsPanel
            crew=TeamPanel(self.owner.run)
            operators=AllOperatorsPanel(self.owner.run,self.owner.account_cache)
            for roster in (crew,operators):
                roster.openOperator.connect(lambda identity:self.open_operators(identity=identity))
            pages.addTab(crew,'编队')
            pages.addTab(operators,'所有干员')
            primary=(panel,parts,crew,operators)
            navigation=QTabBar();navigation.setExpanding(False);navigation.setDrawBase(False);navigation.setUsesScrollButtons(True);navigation.setElideMode(Qt.TextElideMode.ElideNone)
            for page in primary:
                navigation.addTab(pages.tabText(pages.indexOf(page)))
            def select_primary(index):
                if index>=0:
                    pages.setCurrentWidget(primary[index])
            navigation.tabBarClicked.connect(select_primary)
            navigation.currentChanged.connect(select_primary)
            pages.tabBar().hide()
            tools_button=QPushButton('战术道具')
            tools_button.clicked.connect(lambda:pages.setCurrentWidget(tools))
            shop_button=QPushButton('商店标价')
            shop_button.clicked.connect(lambda:pages.setCurrentWidget(shop))
            tools_button.setCheckable(True)
            shop_button.setCheckable(True)

            def sync_navigation(_index):
                current=pages.currentWidget()
                tools_button.setChecked(current is tools)
                shop_button.setChecked(current is shop)
                if current in primary:
                    blocked=navigation.blockSignals(True)
                    navigation.setCurrentIndex(primary.index(current))
                    navigation.blockSignals(blocked)
            pages.currentChanged.connect(sync_navigation)
            subnav=QHBoxLayout()
            subnav.addStretch()
            subnav.addWidget(tools_button)
            subnav.addWidget(shop_button)
            from rouge.ui.player_resource_strip import ResourceStrip
            bundle=QWidget();body=QVBoxLayout(bundle);body.setContentsMargins(0,0,0,0)
            resources=ResourceStrip(self.owner.run.state,dark=True,leading=(navigation,));resources.requested.connect(self.open_resource)
            body.addLayout(subnav)
            body.addWidget(pages,1)
            from rouge.ui.player_catalog_grid import INVENTORY_STYLE
            self.inventory_popup=ToolPage('收藏品、战术道具与零件',bundle,self,on_show=self.refresh,theme='dark',extra_style=INVENTORY_STYLE,object_name='inventoryWindow',scroll_content=False)
            self.inventory_popup.title_label.hide();self.inventory_popup.header_bar.insertWidget(0,resources,1)
            self.inventory_popup.navigation=navigation
            self.inventory_popup.tools_button=tools_button;self.inventory_popup.shop_button=shop_button
            self.inventory_popup.crew=crew;self.inventory_popup.operators=operators
            self.inventory_popup.finished.connect(lambda _result:panel.hover_card.dismiss())
            self.inventory_popup.resources=resources
            self.inventory_popup.panel=panel;self.inventory_popup.pages=pages;self.inventory_popup.parts=parts;self.inventory_popup.tools=tools;self.inventory_popup.shop=shop
            pages.currentChanged.connect(lambda _: self.refresh())
            area=self.screen().availableGeometry();self.inventory_popup.resize(min(1200,area.width()-40),min(540,area.height()-60))
        return self.present(self.inventory_popup)
    def open_map(self):
        from rouge.ui.player_map import MapPanel
        from rouge.ui.player_reference_window import ToolPage
        if self.map_popup is None:
            panel=MapPanel(self.owner,statistics_source=self.owner.node_statistics_source(),page_owner=self);self.map_popup=ToolPage('地图',panel,self,on_show=self.refresh,theme='light',object_name='videoMapWindow',extra_style='#videoMapWindow QPushButton#popoverCloseButton{color:#303139;font-size:12pt;}');self.map_popup.panel=panel;self.map_popup.resize(1200,560)
            self.map_popup.header_bar.insertWidget(0,panel.previous_page)
            self.map_popup.header_bar.addWidget(panel.next_page)
            new_run=QPushButton('开始新局');new_run.clicked.connect(self.confirm_new_run)
            self.map_popup.header_bar.addWidget(new_run)
            panel.resources.requested.connect(self.open_resource)
            panel.statisticsRequested.connect(self.open_map_statistics)
        return self.present(self.map_popup)

    def open_resource(self,kind):
        if kind=='crew':return self.open_team()
        if kind in ('items','parts'):
            if self.open_inventory() is False:return False
            self.inventory_popup.pages.setCurrentWidget(self.inventory_popup.parts if kind=='parts' else self.inventory_popup.panel)
            return True
    def open_inventory_reference(self,identity):
        if not self.owner.open_item_reference(identity):return False
        self.inventory_popup.close();self.open_full();return True
    def archive_reader(self):
        from rouge.ui.chrome.reference_style import REFERENCE_STYLE
        from rouge.ui.player_reference_window import ToolPage
        if self.archive_popup is None:
            from pathlib import Path
            from rouge.ui.public_archive_view import ArchivePanel
            panel=ArchivePanel(PACKAGE_PROJECT_ROOT/'.local/public-reference/archive.json')
            panel.openReference.connect(self.open_archive_event);self.owner.public_archive=panel
            self.archive_popup=ToolPage('路标资料 · 藏品池与事件',panel,self,object_name='mapReferenceWindow',extra_style=REFERENCE_STYLE);self.archive_popup.panel=panel
            self.archive_popup.prepare=panel.reload_local;self.archive_popup.resize(850,600)
        return self.archive_popup
    def open_archive(self):return self.present(self.archive_reader())
    def open_archive_pool(self,version,identity):
        page=self.archive_reader();page.panel.reload_local();selected=page.panel.select_exact_pool(version,identity)
        return self.present(page)and selected
    def open_archive_event(self,category,identity):
        from rouge.data_ref.note_targets import note_for
        from rouge.ui.chrome.reference_style import REFERENCE_STYLE
        from rouge.ui.player_reference_window import ToolPage
        from rouge.ui.documented_readers import reader_plan,make_flow_reader
        from rouge.ui.player_note_reference import NoteScenePanel
        panel=self.archive_reader().panel;canonical=note_for(category,identity)
        if category!='scenes'or canonical is None:
            panel.status.setText('暂无对应事件原文');return False
        def context():
            current=panel.reference_context()
            return {'archive':current,'reference':canonical}if current and current['event']['id'].split(':',1)[-1]==identity and note_for(category,identity)==canonical else None
        plan=reader_plan(category,identity)
        def create(owner):
            if plan is not None:return make_flow_reader(plan,panel,page_owner=owner)
            reader=NoteScenePanel(identity)
            if reader.result is None:reader.deleteLater();return None
            page=ToolPage('事件情景 · '+canonical['title'],reader,owner,object_name='mapReferenceWindow',extra_style=REFERENCE_STYLE)
            page.panel=reader;page.resize(760,300);return page
        return self.reference_window.open_reference(panel,('archive-event',identity,plan[0]if plan else'original'),context,create)
    def statistics_reader(self):
        from rouge.ui.chrome.reference_style import REFERENCE_STYLE
        from rouge.ui.player_reference_window import ToolPage
        if self.statistics_popup is None:
            from pathlib import Path
            from rouge.ui.public_node_statistics_view import StatisticsPanel
            source=self.owner.node_statistics_source();panel=StatisticsPanel(PACKAGE_PROJECT_ROOT/'.local/public-statistics/nodes.json',source=source);self.owner.public_statistics=panel
            self.statistics_popup=ToolPage('节点历史统计',panel,self,object_name='mapReferenceWindow',extra_style=REFERENCE_STYLE);self.statistics_popup.panel=panel;self.statistics_popup.prepare=panel.render;self.statistics_popup.resize(760,520)
        return self.statistics_popup
    def open_statistics(self):return self.present(self.statistics_reader())
    def open_map_statistics(self,graph,node_id):
        page=self.statistics_reader();page.panel.set_map_node(graph,node_id);return self.present(page)
    def open_full(self,page=None,*,group=None):
        from rouge.ui.chrome.reference_style import REFERENCE_STYLE
        from rouge.ui.player_reference_window import ToolPage
        self.owner.ensure_workspace()
        workspace=self.owner.workspace
        if self.owner.diagnostic_layout:
            if page is not None and not isinstance(page,bool):workspace.setCurrentWidget(page)
            self.owner.show();self.owner.raise_();self.owner.activateWindow();return True
        if self.workspace_popup is None:
            self.workspace_popup=ToolPage('完整助手',self.owner.takeCentralWidget(),self,object_name='mapReferenceWindow',extra_style=REFERENCE_STYLE)
            self.workspace_popup.panel=workspace;self.workspace_popup.resize(1040,720)
            from PySide6.QtWidgets import QSizePolicy
            def fit_workspace(page):
                workspace.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Ignored if page is self.owner.chat_page else QSizePolicy.Policy.Preferred)
            workspace.activePageChanged.connect(fit_workspace);fit_workspace(workspace.currentWidget())
            back=QPushButton('上一栏目');back.setEnabled(bool(workspace._history));back.clicked.connect(workspace.go_back)
            workspace.backAvailable.connect(back.setEnabled);self.workspace_popup.header_bar.addWidget(back)
        if not self.present(self.workspace_popup):return False
        if group is not None:workspace.setCurrentWidget(workspace.groups[group])
        elif page is not None and not isinstance(page,bool):workspace.setCurrentWidget(page)
        self.owner.hide();return True
    def open_operators(self, *, identity=None):
        from rouge.ui.dps_reader import open_dps
        return open_dps(self, identity)
    def open_chat(self):
        return self.open_chat_settings()
    @cached_property
    def chat_settings_popup(self):
        from rouge.ui.player_chat_settings import ChatSettings, provider_path
        from rouge.ui.player_reference_window import ToolPage
        page = ToolPage('聊天连接设置', ChatSettings(provider_path()), self, theme='light', extra_style=CARD_STYLE)
        page.resize(480, 440)
        return page
    def open_chat_settings(self):
        return self.present(self.chat_settings_popup)
    def exit_application(self):
        self.owner.close()
        if self.owner.closing:QApplication.instance().quit()
    def closeEvent(self,event):
        if self.owner is None:
            event.accept()
            return
        if self.owner.closing:self.tray.hide();self.tray_menu.close();self.hotkey.close();self.game_binding.close();self.game_hover.close()
        if self.owner.closing and self.chat_capsule is not None:self.chat_capsule.shutdown()
        if self.owner.closing and self._game_overlay is not None:self._game_overlay.close()
        if not self.owner.closing:self.open_full()
        elif self._reference_window is not None:self._reference_window.close()
        event.accept()
