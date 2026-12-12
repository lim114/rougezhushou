"""Keep inventory tab positions stable while building readers on first use."""
from PySide6.QtCore import QSignalBlocker, Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QPushButton, QSizePolicy, QTabBar, QTabWidget, QVBoxLayout, QWidget,
)

from rouge.data_ref.catalog import operator_profiles
from rouge.ui.player_catalog_grid import INVENTORY_STYLE
from rouge.ui.player_reference_window import ToolPage
from rouge.ui.player_resource_facts import resource_rows
from rouge.ui.player_resource_strip import ResourceStrip


class InventoryPage(ToolPage):
    COLLECTION, TOOLS, PARTS, SHOP, CREW, OPERATORS = range(6)
    PRIMARY = (COLLECTION, PARTS, CREW, OPERATORS)

    def __init__(self, dock):
        bundle = QWidget()
        super().__init__('收藏品、战术道具与零件', bundle, dock, on_show=dock.refresh,
                         theme='dark', extra_style=INVENTORY_STYLE,
                         object_name='inventoryWindow', scroll_content=False)
        self.dock = dock
        self.panel = dock.inventory_reader
        self.panel.openReference.connect(dock.open_inventory_reference)
        self.panel.openPoolReference.connect(dock.open_archive_pool)
        self.panel.openExchangeReference.connect(dock.open_exchange)
        self.finished.connect(lambda _: self.panel.hover_card.dismiss())
        self.pages = QTabWidget(bundle)
        self.pages.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored)
        self.pages.tabBar().hide()
        self.pages.addTab(self.panel, '收藏品')
        for name in ('战术道具', '零件箱资料', '商店记录', '编队', '所有干员'):
            self.pages.addTab(QWidget(), name)
        self._readers = {self.COLLECTION: self.panel}

        self.navigation = QTabBar()
        self.navigation.setExpanding(False)
        self.navigation.setDrawBase(False)
        self.navigation.setUsesScrollButtons(True)
        self.navigation.setElideMode(Qt.TextElideMode.ElideNone)
        for index in self.PRIMARY:
            self.navigation.addTab(self.pages.tabText(index))
        self.navigation.tabBarClicked.connect(self._select_primary)
        self.navigation.currentChanged.connect(self._select_primary)
        self.resources = ResourceStrip(parent=self.header, dark=True, leading=(self.navigation,),
                                       defer_initial=True)
        self.resources.requested.connect(dock.open_resource)
        self.title_label.hide()
        self.header_bar.insertWidget(0, self.resources, 1)

        self.tools_button = QPushButton('战术道具', bundle)
        self.shop_button = QPushButton('商店标价', bundle)
        self.tools_button.clicked.connect(lambda: self.pages.setCurrentIndex(self.TOOLS))
        self.shop_button.clicked.connect(lambda: self.pages.setCurrentIndex(self.SHOP))
        subnav = QHBoxLayout()
        subnav.addStretch()
        for button in (self.tools_button, self.shop_button):
            button.setCheckable(True)
            subnav.addWidget(button)
        body = QVBoxLayout(bundle)
        body.setContentsMargins(0, 0, 0, 0)
        body.addLayout(subnav)
        body.addWidget(self.pages, 1)
        self.pages.currentChanged.connect(self._selected)
        area = dock.screen().availableGeometry()
        self.resize(min(1200, area.width() - 40), min(540, area.height() - 60))

    def _build(self, index):
        run = self.dock.owner.run
        if index == self.TOOLS:
            from rouge.ui.player_tools import ToolsPanel
            return ToolsPanel(run)
        if index == self.PARTS:
            from rouge.ui.player_exchange_view import related_exchanges
            from rouge.ui.player_parts import PartsPanel
            parts = PartsPanel(run)
            panel = self.panel
            parts.exchange_lookup = lambda identity: bool(panel.source_index and related_exchanges(
                panel.source_index.data, panel.version.currentData(), identity))
            parts.exchangeRequested.connect(
                lambda identity: self.dock.open_exchange(panel.version.currentData(), identity))
            return parts
        if index == self.SHOP:
            from rouge.ui.player_shop_memory import ShopMemoryPanel
            return ShopMemoryPanel(run, self.panel)
        from rouge.ui.player_team import AllOperatorsPanel, TeamPanel
        roster = TeamPanel(run) if index == self.CREW else AllOperatorsPanel(run, self.dock.owner.account_cache)
        roster.openOperator.connect(lambda identity: self.dock.open_operators(identity=identity))
        return roster

    def _reader(self, index):
        if index not in self._readers:
            reader = self._build(index)
            placeholder = self.pages.widget(index)
            # Insert after the slot so removing the selected placeholder selects
            # its replacement without exposing a neighbouring page to refresh.
            with QSignalBlocker(self.pages):
                self.pages.insertTab(index + 1, reader, self.pages.tabText(index))
                self.pages.removeTab(index)
            placeholder.deleteLater()
            self._readers[index] = reader
        return self._readers[index]

    tools = property(lambda self: self._reader(self.TOOLS))
    parts = property(lambda self: self._reader(self.PARTS))
    shop = property(lambda self: self._reader(self.SHOP))
    crew = property(lambda self: self._reader(self.CREW))
    operators = property(lambda self: self._reader(self.OPERATORS))

    def _select_primary(self, index):
        if index >= 0:
            self.pages.setCurrentIndex(self.PRIMARY[index])

    def _selected(self, index):
        self._reader(index)
        self.tools_button.setChecked(index == self.TOOLS)
        self.shop_button.setChecked(index == self.SHOP)
        if index in self.PRIMARY:
            with QSignalBlocker(self.navigation):
                self.navigation.setCurrentIndex(self.PRIMARY.index(index))
        self.dock.refresh()

    def refresh(self, inventory):
        rows = resource_rows(self.dock.owner.run.state, inventory=inventory)
        facts = {row['key']: row for row in rows}
        self.resources.set_rows([row for row in rows if row['key'] not in ('items', 'parts', 'crew', 'valuation')])
        prefix = '' if inventory['complete'] else '已读'
        self.navigation.setTabText(0, f"收藏品 {prefix}{inventory['relics']}")
        self.navigation.setTabToolTip(0, facts['items']['note'])
        self.navigation.setTabText(1, '零件箱 ' + facts['parts']['value'])
        self.navigation.setTabToolTip(1, facts['parts']['note'])
        self.navigation.setTabText(2, '编队 ' + facts['crew']['value'])
        self.navigation.setTabToolTip(2, facts['crew']['note'])
        self.tools_button.setText(f"战术道具 {inventory['tools']}")
        index = self.pages.currentIndex()
        current = self._readers[index]
        if index == self.PARTS:
            self.panel.reload_sources()
        current.refresh()
        if index == self.PARTS:
            current.refresh_exchange()
        operators = self._readers.get(self.OPERATORS)
        total = operators.total if operators is not None else len(operator_profiles())
        self.navigation.setTabText(3, f'所有干员 {total}')
        # Pinned source cards can remain visible after their tab is left.
        if current is not self.panel and self.panel.hover_card.isVisible():
            self.panel.refresh()
        shop = self._readers.get(self.SHOP)
        if shop is not None and current is not shop and shop.source_card.isVisible():
            shop.refresh()
