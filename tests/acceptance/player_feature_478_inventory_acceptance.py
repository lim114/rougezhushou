"""Observable inventory behavior using the player window and public catalogue."""

import time

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from rouge.data_ref.catalog import catalog
from rouge.ui.player_exchange_view import related_exchanges


def columns(grid):
    grid.doItemsLayout()
    first_row = grid.visualItemRect(grid.item(0)).top()
    return sum(grid.visualItemRect(grid.item(i)).top() == first_row for i in range(16))


def check(window, gui, require, screenshot=lambda *_: None):
    window.show_compact()
    dock = window.compact_window
    require(window.workspace is None, 'inventory_does_not_construct_workspace')
    require(dock.open_inventory(), 'inventory_opens')
    popup = dock.inventory_popup
    popup.window().resize(1150, 625)
    QTest.qWait(80)
    tabs = popup.navigation
    require([tabs.tabText(i).split()[0] for i in range(tabs.count())]
            == ['收藏品', '零件箱', '编队', '所有干员'], 'four_primary_tabs')
    require(len(popup.resources.chips) == 6, 'six_resource_pills')
    grid = popup.panel
    grid.held.setChecked(False)
    grid.icon_scale.setValue(grid.icon_scale.minimum())
    QTest.qWait(80)
    require(columns(grid.entries) == 3, 'left_endpoint_three_columns')
    require(grid.entries.shows_description, 'left_endpoint_effect_cards')
    left = grid.entries.iconSize().width()
    screenshot('inventory-cards', popup)
    grid.icon_scale.setValue(50)
    QTest.qWait(50)
    require(3 < columns(grid.entries) < 10, 'midpoint_intermediate_density')
    middle = grid.entries.iconSize().width()
    grid.icon_scale.setValue(grid.icon_scale.maximum())
    QTest.qWait(80)
    require(columns(grid.entries) == 10, 'right_endpoint_ten_columns')
    require(left > middle > grid.entries.iconSize().width(), 'icons_get_smaller_toward_right')
    screenshot('inventory-compact', popup)
    grid.usage_filter.setCurrentIndex(grid.usage_filter.findData('exchange'))
    require(bool(grid.rows) and all(related_exchanges(grid.source_index.data, grid.version.currentData(), identity)
                                   for identity in grid.rows), 'exchange_scope_uses_exact_associations')
    grid.usage_filter.setCurrentIndex(0)
    window.run.state['resources']['parts_count'] = {'value': 6, 'capacity': 9}
    tabs.setCurrentIndex(1)
    QTest.qWait(80)
    require(popup.pages.currentWidget() is popup.parts, 'parts_primary_navigation')
    require('6/9' in tabs.tabText(1), 'observed_parts_count_and_capacity')
    require('已读 6件' in popup.parts.summary.text() and '总估价待确认' in popup.parts.summary.text(),
            'count_without_members_has_no_total')
    require(columns(popup.parts.entries) == 4, 'parts_have_four_columns')
    popup.parts.sort.setCurrentIndex(1)
    QTest.qWait(50)
    values = [row['estimate'] for row in popup.parts.rows.values() if row['estimate'] is not None]
    require(bool(values) and values == sorted(values, reverse=True), 'parts_sort_by_verified_reference_estimate')
    screenshot('inventory-parts', popup)
    identity = next(iter(catalog()['operators']))
    window.run.state['operators'][identity] = {'present': True, 'scope': 'run', 'fields': {'elite': 0, 'level': 1}}
    tabs.setCurrentIndex(2)
    popup.crew.lists[None].setCurrentRow(0)
    require(popup.pages.currentWidget() is popup.crew and '等级：1' in popup.crew.detail.toPlainText(),
            'crew_reads_observed_training')
    screenshot('inventory-crew', popup)
    popup.crew.calculate.click()
    gui.processEvents()
    require(dock.dps_popup is not None and dock.dps_popup.isVisible()
            and dock.dps_popup.panel.operator == identity, 'crew_opens_exact_dps_reader')
    dock.open_inventory()
    observed_only_on_account=next(key for key in catalog()['operators'] if key!=identity)
    window.account_cache.observe({'id':observed_only_on_account,'scope':'account',
                                  'fields':{'elite':0,'level':7}},time.time())
    tabs.setCurrentIndex(3)
    QTest.qWait(80)
    require(popup.pages.currentWidget() is popup.operators and popup.operators.entries.count() > 100,
            'all_operators_show_fixed_directory')
    require(any('本局未读' in popup.operators.entries.item(i).text()
                for i in range(popup.operators.entries.count())), 'directory_separates_unread_run_facts')
    roster=popup.operators
    account_entry=next(roster.entries.item(i) for i in range(roster.entries.count())
                       if roster.entries.item(i).data(Qt.ItemDataRole.UserRole)==observed_only_on_account)
    roster.entries.setCurrentItem(account_entry)
    text=roster.detail.toPlainText()
    require('本局培养与招募状态：未读' in text and '本机账号缓存' in text and '等级 7' in text,
            'account_reference_does_not_fill_unread_run_fields')
    screenshot('inventory-operators', popup)
    popup.tools_button.click()
    require(popup.pages.currentWidget() is popup.tools, 'tools_secondary_button')
    popup.shop_button.click()
    require(popup.pages.currentWidget() is popup.shop, 'shop_text_secondary_button')
    QTest.mouseClick(tabs, Qt.MouseButton.LeftButton,
                     pos=tabs.tabRect(3).center())
    require(popup.pages.currentWidget() is popup.operators, 'selected_primary_tab_restores_from_secondary')
