"""Player-readable, read-only views of actual local observations."""

from rouge.ui.chrome.popover import ToolPopover
from rouge.ui.player_floor_resources import FloorResourcesPage
from rouge.ui.player_resource_history import ResourceHistoryPage
from rouge.storage.replay_history import event_text, history_rows
HISTORY_STYLE='''
#historyWindow{background:#f5f5f7;border:1px solid #c9cdd0;border-radius:12px;}
#historyWindow QLabel,#historyWindow QCheckBox{color:#303139;background:transparent;}
#historyWindow QPushButton,#historyWindow QComboBox{color:#303139;background:#e6e6eb;border:0;border-radius:10px;padding:6px 10px;}
#historyWindow QPushButton:hover{background:#d6e5e9;}
#historyWindow QPushButton:disabled{color:#92929b;}
#historyWindow QComboBox QAbstractItemView{background:white;color:#303139;selection-background-color:#cde5eb;selection-color:#25262b;}
#historyWindow QTabWidget::pane{background:white;border:0;border-radius:12px;}
#historyWindow QTabBar::tab{color:#484952;background:#e6e6eb;border:0;border-radius:12px;padding:6px 10px;margin:2px;}
#historyWindow QTabBar::tab:selected{background:#303438;color:white;}
#historyWindow QPlainTextEdit,#historyWindow QListWidget,#historyWindow QTableWidget{color:#28332e;background:white;border:1px solid #d2d9d5;border-radius:10px;selection-background-color:#cde5eb;selection-color:#25262b;}
#historyWindow QListWidget::item{padding:5px;}
#historyWindow QListWidget::item:selected{background:#cde5eb;color:#25262b;border-radius:5px;}
#historyWindow QHeaderView::section{color:#303139;background:#e6e6eb;border:0;padding:6px;}
'''


from PySide6.QtCore import Qt,Signal
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLabel, QComboBox, QListWidget, QListWidgetItem, QPlainTextEdit, QTabWidget

class ReplayPanel(QWidget):
    noteRequested=Signal(object)
    def __init__(self, run, parent=None,source_panel=None):
        super().__init__(parent)
        self.run = run
        self.snapshot = None
        self.rows = {}
        self.key = None
        self.scene_popup=None;self.scene_binding=None
        body = QVBoxLayout(self)
        self.notice = QLabel('仅查看本机已读记录，不改变本局，不上传。')
        self.notice.setWordWrap(True)
        body.addWidget(self.notice)
        self.sessions = QComboBox()
        self.sessions.addItem('当前对局 · 最近读取', 'current')
        body.addWidget(self.sessions)
        self.tabs = QTabWidget()
        body.addWidget(self.tabs, 1)
        page = QWidget()
        layout = QVBoxLayout(page)
        self.entries = QListWidget()
        layout.addWidget(self.entries, 1)
        self.detail = QPlainTextEdit()
        self.detail.setReadOnly(True)
        layout.addWidget(self.detail, 1)
        from PySide6.QtWidgets import QPushButton
        self.shop_button=QPushButton('查看这次读到的商店清单');layout.addWidget(self.shop_button);self.shop_button.hide();self.shop_button.clicked.connect(self.open_selected_shop)
        self.scene_button=QPushButton('查看这条记录的事件或关卡资料');layout.addWidget(self.scene_button);self.scene_button.hide();self.scene_button.clicked.connect(self.open_selected_scene)
        self.tabs.addTab(page, '读取记录')
        from rouge.ui.player_replay_nodes import NodeReplayPage
        self.nodes=NodeReplayPage();self.tabs.addTab(self.nodes,'逐层节点')
        self.resources=ResourceHistoryPage();self.tabs.addTab(self.resources,'资源变化')
        self.floor_resources=FloorResourcesPage();self.tabs.addTab(self.floor_resources,'各层资源记录')
        from rouge.ui.player_evidence_history import EvidenceHistoryPage
        self.evidence=EvidenceHistoryPage();self.tabs.addTab(self.evidence,'藏品与队伍变化')
        from rouge.ui.player_shop_replay import ShopReplayPage
        self.shop=ShopReplayPage(source_panel);self.tabs.addTab(self.shop,'商店货物')
        self.entries.currentItemChanged.connect(self.selected)
        self.share_inventory = QPlainTextEdit()
        self.share_inventory.setReadOnly(True)
        from rouge.ui.player_replay_archive import attach_history
        attach_history(self,body)
        self.tabs.addTab(self.share_inventory, '分享摘要')
        self.tabs.setTabVisible(self.tabs.indexOf(self.share_inventory), False)
        self.refresh()

    def refresh(self):
        from rouge.ui.player_replay_archive import (
            imported_inventory_text, refresh_cards, refresh_reading_header, selected_state,
        )
        refresh_cards(self)
        state = selected_state(self)
        external = self.sessions.currentData() == 'external'
        share_index = self.tabs.indexOf(self.share_inventory)
        if self.tabs.isTabVisible(share_index) != external:
            self.tabs.setTabVisible(share_index, external)
        if external:
            text = imported_inventory_text(self.imported_share)
            if self.share_inventory.toPlainText() != text:
                self.share_inventory.setPlainText(text)
        elif not self.share_inventory.document().isEmpty():
            self.share_inventory.clear()
        refresh_reading_header(self)
        self.evidence.refresh(state)
        self.shop.refresh(state)
        key = repr((state.get('id'),state.get('started_at'),state.get('history')))
        if key == self.key:
            self.snapshot=state
            item = self.entries.currentItem()
            context = self.sync_scene_button(item.data(Qt.ItemDataRole.UserRole) if item else None)
            if self.scene_popup is not None and self.scene_popup.isVisible():self.scene_popup.panel.refresh()
            return context
        self.key = key
        self.nodes.refresh(state)
        self.resources.refresh(state)
        self.floor_resources.refresh(state)
        changed_run = self.snapshot is not None and self.snapshot.get('id') != state.get('id')
        self.snapshot = state
        old = self.entries.currentItem()
        identity = old.data(Qt.ItemDataRole.UserRole) if old and not changed_run else None
        offset = self.entries.verticalScrollBar().value() if not changed_run else 0
        self.rows = {row['index']: row for row in history_rows(state)}
        self.entries.blockSignals(True)
        self.entries.clear()
        for row in self.rows.values():
            item = QListWidgetItem(row['time'] + ' · ' + row['label'])
            item.setData(Qt.ItemDataRole.UserRole, row['index'])
            self.entries.addItem(item)
            if row['index'] == identity:
                self.entries.setCurrentItem(item)
        self.entries.verticalScrollBar().setValue(offset)
        self.entries.blockSignals(False)
        context = self.selected()
        if self.scene_popup is not None and self.scene_popup.isVisible():self.scene_popup.panel.refresh()
        from rouge.ui.player_replay_archive import snapshot_notice
        self.notice.setText(snapshot_notice(self,len(self.rows),state))
        return context

    def selected(self, *_):
        item = self.entries.currentItem()
        row = self.rows.get(item.data(Qt.ItemDataRole.UserRole)) if item else None
        from rouge.storage.shop_memory import recorded_shops
        self.shop_button.setVisible(bool(row and row['event'].get('kind')=='shop_items_read'
            and any(index==row['index'] for index,_ in recorded_shops(self.snapshot or {}))))
        context = self.sync_scene_button(row['index'] if row else None)
        text = event_text(row) if row else '选择一条记录查看；读取时间不等于游戏动作发生时间。'
        if self.detail.toPlainText() != text:
            self.detail.setPlainText(text)

        return context

    def sync_scene_button(self, index):
        from rouge.ui.player_recorded_scene import recorded_context
        context = recorded_context(self.snapshot, index) if index is not None else None
        self.scene_button.setVisible(context is not None)
        binding = (self.sessions.currentData(), index, repr(context)) if context else None
        if binding != self.scene_binding:self.close_scene()
        return context

    def open_selected_shop(self):
        self.refresh();item=self.entries.currentItem();index=item.data(Qt.ItemDataRole.UserRole)if item else None
        if self.shop.select_observation(index):self.tabs.setCurrentWidget(self.shop);return True
        return False

    def close_scene(self):
        if self.scene_popup is not None:self.scene_popup.close();self.scene_popup=None
        self.scene_binding=None

    def open_selected_scene(self):
        context = self.refresh()
        if context is None:return False
        index = self.entries.currentItem().data(Qt.ItemDataRole.UserRole)
        self.close_scene()
        from types import SimpleNamespace
        from rouge.ui.player_recent_scene import RecentScenePanel
        reading=SimpleNamespace(state={'id':self.snapshot.get('id'),'last_node_content':context})
        panel=RecentScenePanel(reading,historical=True);panel.noteRequested.connect(self.noteRequested)
        self.scene_popup=ToolPopover('这条历史记录的节点资料',panel,self);self.scene_popup.panel=panel;self.scene_popup.resize(760,600)
        self.scene_binding=(self.sessions.currentData(),index,repr(context));self.scene_popup.show();return True

    def hideEvent(self,event):
        if not self.window().property('playerSuspended'):self.close_scene()
        super().hideEvent(event)

    def closeEvent(self,event):
        self.close_scene();super().closeEvent(event)
