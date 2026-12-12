"""Hidden inventory tabs must not block delivery of newly recognized pages."""
import unittest
from contextlib import ExitStack
from unittest.mock import patch

from tests import test_sampling_flow as fixtures


class InventoryTabRefreshTests(unittest.TestCase):
    setUpClass = classmethod(fixtures.SamplingFlowTests.setUpClass.__func__)
    setUp = fixtures.SamplingFlowTests.setUp

    def inventory(self):
        self.window.show_compact()
        compact = self.window.compact_window
        compact.open_inventory()
        self.qt.processEvents()
        return compact, compact.inventory_popup

    def test_first_open_and_sampling_only_create_requested_tabs(self):
        from rouge.ui.player_parts import PartsPanel
        from rouge.ui.player_shop_memory import ShopMemoryPanel
        from rouge.ui.player_team import AllOperatorsPanel, TeamPanel
        from rouge.ui.player_tools import ToolsPanel

        compact, popup = self.inventory()
        compact.refresh()
        self.assertEqual(popup.pages.count(), 6)
        self.assertIs(popup.pages.currentWidget(), popup.panel)
        for kind in (ToolsPanel, PartsPanel, ShopMemoryPanel, TeamPanel, AllOperatorsPanel):
            self.assertFalse(popup.pages.findChildren(kind), kind.__name__)

        popup.pages.setCurrentIndex(2)
        self.assertIsInstance(popup.pages.currentWidget(), PartsPanel)
        self.assertEqual(popup.navigation.currentIndex(), 1)
        parts = popup.pages.currentWidget()
        parts.search.setText('保留搜索')
        popup.shop_button.click()
        self.assertIsInstance(popup.pages.currentWidget(), ShopMemoryPanel)
        self.assertTrue(popup.shop_button.isChecked())
        popup.navigation.tabBarClicked.emit(1)
        self.assertIs(popup.pages.currentWidget(), parts)
        self.assertEqual(parts.search.text(), '保留搜索')
        self.assertFalse(popup.shop_button.isChecked())
        self.assertFalse(popup.pages.findChildren(TeamPanel))
        self.assertEqual(popup.pages.count(), 6)

    def test_reopen_distinguishes_saved_items_from_an_uncommitted_preview(self):
        from copy import deepcopy
        from PySide6.QtCore import Qt
        from rouge.data_ref.held_cards import held_item_index

        compact, popup = self.inventory()
        panel = popup.panel
        compact.reference_window.hide()
        identities = held_item_index()[1]
        saved, incoming = (identities[name][0] for name in ('薄行囊', '竞技场贵宾券'))
        state = self.window.run.state
        state['relics'][saved] = {'held': True, 'captured_at': 1}
        before = deepcopy(state)
        compact.open_inventory()
        self.qt.processEvents()
        self.assertEqual(set(panel.rows), {saved})
        self.assertIn('本局记录', panel.summary.text())

        panel.preview_ids = {saved, incoming}
        panel.refresh()
        self.assertTrue(panel.rows[saved]['held'])
        self.assertFalse(panel.rows[incoming]['held'])
        self.assertEqual(state, before)
        panel.search.setText('竞技场')
        self.assertEqual(panel.entries.count(), 1)
        entry = panel.entries.item(0)
        self.assertIn('本页预读', entry.toolTip())
        self.assertNotIn('本局已确认', entry.toolTip())
        self.assertEqual(entry.data(Qt.UserRole + 3), '本页预读')
        panel.entries.setCurrentItem(entry)
        self.assertIn('本页预读', panel.detail.toPlainText())

        state['relics'][incoming] = {'held': True, 'captured_at': 2}
        panel.preview_ids.clear()
        panel.refresh()
        current = panel.entries.currentItem()
        self.assertEqual(current.data(Qt.UserRole), incoming)
        self.assertIn('本局已确认', current.toolTip())
        self.assertIsNone(current.data(Qt.UserRole + 3))
        self.assertNotIn('本页预读', panel.detail.toPlainText())
        self.assertEqual(panel.search.text(), '竞技场')
        state['relics'][incoming]['held'] = False
        panel.refresh()
        self.assertEqual(panel.entries.count(), 0)

    def test_sample_refresh_only_rebuilds_the_current_tab(self):
        compact, popup = self.inventory()
        with ExitStack() as stack:
            readers = [popup.panel, popup.tools, popup.parts, popup.shop]
            refreshes = [stack.enter_context(patch.object(panel, 'refresh', wraps=panel.refresh))
                         for panel in readers]
            compact.refresh()
            self.assertEqual([call.call_count for call in refreshes], [1, 0, 0, 0])

    def test_switch_reads_latest_tools_and_preserves_search(self):
        from rouge.ui.player_tools import tool_rows
        compact, popup = self.inventory()
        item = tool_rows({}, held_only=False)[0]
        self.window.run.state['tactical_tools'][item['id']] = {'held': True, 'captured_at': 1}
        popup.tools.search.setText(item['name'])
        # A later observation arrives while the tool tab is hidden.
        self.window.run.state['tactical_tools'][item['id']]['held'] = False
        with patch.object(popup.tools, 'refresh', wraps=popup.tools.refresh) as refresh:
            compact.refresh()
            self.assertEqual(refresh.call_count, 0)
            popup.pages.setCurrentWidget(popup.tools)
            self.assertGreaterEqual(refresh.call_count, 1)
        self.assertNotIn(item['id'], popup.tools.rows)
        self.assertEqual(popup.tools.search.text(), item['name'])

    def test_switch_revalidates_sources_before_showing_parts(self):
        compact, popup = self.inventory()
        self.assertTrue(popup.parts.rows)
        with patch('rouge.ui.player_parts.source.packet', return_value=None):
            popup.pages.setCurrentWidget(popup.parts)
        self.assertEqual(popup.parts.rows, {})
        self.assertIn('暂不可用', popup.parts.summary.text())

    def test_visible_parts_reload_exchange_source_and_current_count(self):
        compact, popup = self.inventory()
        popup.pages.setCurrentWidget(popup.parts)
        self.window.run.state['resources']['parts_count'] = {'value': 7}
        with patch.object(popup.panel, 'reload_sources', wraps=popup.panel.reload_sources) as reload:
            compact.refresh()
            self.assertGreaterEqual(reload.call_count, 1)
        self.assertIn('7件', popup.parts.summary.text())

    def test_visible_shop_source_card_still_refreshes_when_another_tab_is_selected(self):
        compact, popup = self.inventory()
        with patch.object(popup.shop.source_card, 'isVisible', return_value=True), \
                patch.object(popup.shop, 'refresh', wraps=popup.shop.refresh) as refresh:
            compact.refresh()
            self.assertEqual(refresh.call_count, 1)

    def test_switch_to_shop_refreshes_even_without_a_new_sample(self):
        compact, popup = self.inventory()
        with patch.object(popup.shop, 'refresh', wraps=popup.shop.refresh) as refresh:
            popup.pages.setCurrentWidget(popup.shop)
            self.assertGreaterEqual(refresh.call_count, 1)
        self.assertEqual(popup.shop.signature[0], self.window.run.state['id'])

    def test_open_inventory_source_card_remains_current_on_another_tab(self):
        compact, popup = self.inventory()
        popup.pages.setCurrentWidget(popup.tools)
        with patch.object(popup.panel.hover_card, 'isVisible', return_value=True), \
                patch.object(popup.panel, 'refresh', wraps=popup.panel.refresh) as refresh:
            compact.refresh()
            self.assertEqual(refresh.call_count, 1)


if __name__ == '__main__':unittest.main()
