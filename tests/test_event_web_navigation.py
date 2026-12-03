"""Exercise actual event documents, related pages and source invalidation in one browser."""

from unittest import TestCase
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QWidget

from rouge.ui.current_event_directory_view import CurrentEventDirectoryPanel
from rouge.ui.current_reconstruction_view import CurrentReconstructionPanel
from rouge.ui.current_resting_view import CurrentRestingPanel
from rouge.ui.current_sand_view import CurrentSandPanel
from rouge.ui.player_reference_window import ReferenceWindow, ToolPage
from tests.event_document_checks import dispose, js, wait


class EventNavigation(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.owner = QWidget()
        self.host = self.owner.reference_window = ReferenceWindow(self.owner)
        self.owner.present = self.host.present
        self.addCleanup(dispose, self.owner)
        self.addCleanup(self.host.close)

    def present(self, panel):
        root = ToolPage("事件", panel, self.owner)
        root.panel = panel
        root.prepare = panel.refresh_reference
        self.assertTrue(self.host.present(root))
        return root

    def test_directory_click_through_and_invalid_parent_withdraws_child(self):
        panel = CurrentEventDirectoryPanel()
        root = self.present(panel)
        host = self.host.web_host
        browser = host.web_view
        page = host.local_page
        panel.query.setText("愈创之心")
        wait(
            self.app,
            lambda: js(
                self.app, page, "document.querySelector('article button')?.textContent.includes('愈创之心')"
            ),
        )
        js(self.app, page, "document.querySelector('article button').click()")
        wait(self.app, lambda: panel.event_id == "memory336:memorytree")
        self.assertIsNone(panel.entry_key)
        wait(self.app, lambda: js(self.app, page, f"revision==='{host.bridge.revision}'"))
        js(
            self.app,
            page,
            "Array.from(document.querySelectorAll('article button')).find(b=>b.textContent.startsWith('打开这份事件')).click()",
        )
        wait(self.app, lambda: self.host.pages.currentWidget() is not root)
        child = self.host.pages.currentWidget()
        self.assertIs(child.source_parent, root)
        self.assertIs(host.web_view, browser)
        self.assertIs(host.bridge.route, child.panel)
        changed = dict(panel.result, source_identity=("different",))
        with patch("rouge.data_ref.current_event_directory.reference", return_value=changed):
            self.assertFalse(panel.refresh_reference())
        self.assertIsNone(panel.document)
        self.assertNotIn(child, self.host.history)
        self.assertIs(self.host.pages.currentWidget(), root)
        self.assertEqual(panel.query.text(), "愈创之心")

    def test_related_box_borrows_the_event_window(self):
        panel = CurrentSandPanel()
        root = self.present(panel)
        self.assertTrue(panel.activate("related"))
        child = self.host.pages.currentWidget()
        self.assertIs(child.source_parent, root)
        self.assertEqual(child.panel.scene_id, "scene_ro6_end2_enter")
        self.assertIsNone(panel.related_dialog)
        self.assertTrue(self.host.present(root))
        panel.gold.setValue(12)
        self.assertFalse(self.host.present(child))
        self.assertNotIn(child, self.host.history)

    def test_original_keeps_exact_parent_and_disallows_recursion(self):
        panel = CurrentRestingPanel()
        root = self.present(panel)
        key = "reward:gold99"
        self.assertTrue(panel.select_scene(panel.result["choices"][key]["scene_id"], key))
        self.assertTrue(panel.activate("original"))
        child = self.host.pages.currentWidget()
        self.assertIs(child.source_parent, root)
        self.assertFalse(child.panel.allow_original_popup)
        self.assertTrue(self.host.present(root))
        key = "reward:observe"
        self.assertTrue(panel.select_scene(panel.result["choices"][key]["scene_id"], key))
        self.assertFalse(self.host.present(child))
        self.assertNotIn(child, self.host.history)

    def test_exchange_catalogue_stays_under_reconstruction(self):
        panel = CurrentReconstructionPanel()
        root = self.present(panel)
        key = "doc-choice:2"
        self.assertTrue(panel.select_scene(panel.result["choices"][key]["scene_id"], key))
        self.assertTrue(panel.activate("catalogue"))
        child = self.host.pages.currentWidget()
        self.assertIs(child.source_parent, root)
        self.assertIsNotNone(child.panel.result)
        self.assertIsNone(panel.catalogue_dialog)
