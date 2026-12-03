import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_scout as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_scout_view import CurrentScoutDialog
from rouge.ui.expansion_view import ExpansionUpdatePanel
from rouge.ui.node_catalog_view import NodeCatalogPanel
from tests import event_document_checks as evt
from tests.test_current_scout_342 import clone


class CurrentScoutView342Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def dialog(self, *args):
        d = CurrentScoutDialog(*args)
        d.show()
        self.qt.processEvents()
        self.addCleanup(evt.dispose, d)
        return d

    def choose(self, p, key):
        p.select_scene(p.result["choices"][key]["scene_id"])
        p.select_choice(key)
        self.qt.processEvents()

    def test_default_no_item_or_irrelevant_inputs(self):
        p = self.dialog().panel
        self.assertIsNone(p.choice_id)
        self.assertFalse(evt.pictures(p))
        self.assertEqual(len(p.choice_ids()), 3)
        self.assertFalse(
            any(
                (hasattr(p, n) for n in ("offer", "gold", "difficulty", "parts", "operator", "action_points"))
            )
        )

    def test_source_confirmation_image_and_no_fifth_explanatory_button(self):
        p = self.dialog("scene_ro6_scout_enter", "choice_ro6_scout_3").panel
        self.assertTrue(evt.pictures(p))
        self.assertTrue(evt.pictures(p) and evt.pictures(p)[0].image)
        self.assertTrue(p.follow_scene())
        self.assertEqual(len(p.choice_ids()), 1)
        self.choose(p, "choice_ro6_scout_4")
        self.assertTrue(evt.pictures(p))
        self.assertFalse(p.follow_scene())
        self.assertFalse("battle" in p.links)
        self.assertIn("不作为另一个可点击", evt.text(p, False))

    def test_inside_and_rest_hide_source_item_and_never_borrow_return_rewards(self):
        p = self.dialog("scene_ro6_scout_enter", "choice_ro6_scout_3").panel
        for key in ("choice_ro6_scout_1", "choice_ro6_scout_2"):
            self.choose(p, key)
            self.assertFalse(evt.pictures(p))
            self.assertFalse(evt.pictures(p) and evt.pictures(p)[0].image)
            self.assertTrue(p.follow_scene())
            self.assertEqual(len(p.choice_ids()), 0)
            self.assertFalse(p.follow_scene())

    def test_two_nonzero_reading_states_keep_choice_and_tab_on_refresh(self):
        d = self.dialog("scene_ro6_scout_enter", "choice_ro6_scout_3")
        d.resize(850, 440)
        p = d.panel
        evt.check_refresh(p)

    @source_validation()
    def test_bad_image_only_fallback_source_failure_clears_and_manual_recovery(self):
        p = self.dialog("scene_ro6_scout_enter", "choice_ro6_scout_3").panel
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clone(root)
            with patch.object(model, "ROOT", root):
                pic = root / p.result["data"]["icon_reference"]["file"]
                raw = pic.read_bytes()
                pic.write_bytes(raw + b"x")
                text = evt.text(p, False)
                self.assertTrue(p.refresh_reference())
                self.assertEqual(evt.text(p, False), text)
                self.assertIn("图片暂缺", evt.pictures(p)[0].text if evt.pictures(p) else "")
                pic.write_bytes(raw)
                f = root / model.DATA
                raw = f.read_bytes()
                f.write_bytes(raw + b" ")
                self.assertFalse(p.refresh_reference())
                self.assertIsNone(p.result)
                self.assertFalse(evt.pictures(p))
                self.assertEqual(evt.text(p, True), "")
                f.write_bytes(raw)
                self.assertTrue(p.refresh_reference())
                self.assertIsNone(p.scene_id)
                self.assertIsNone(p.choice_id)

    def test_version_parent_all_eight_entries_and_refresh_ownership(self):
        p = ExpansionUpdatePanel()
        self.addCleanup(evt.dispose, p)
        p.show()
        p.scope.setCurrentIndex(p.scope.findData(False))
        r = model.reference()
        old = None
        for category in ("scenes", "choices"):
            p.category.setCurrentIndex(p.category.findData(category))
            for key in r["data"]["originals"][category]:
                p.entries.setCurrentRow(
                    next(
                        i
                        for i in range(p.entries.count())
                        if p.entries.item(i).data(Qt.ItemDataRole.UserRole) == key
                    )
                )
                self.qt.processEvents()
                self.assertTrue(p.open_documented_flow())
                d = p.flow_dialog
                target = model.locate(category, key)
                self.assertEqual(
                    (d.panel.scene_id, d.panel.choice_id), (target["scene_id"], target["choice_id"])
                )
                if old:
                    self.assertFalse(old.isVisible())
                old = d
        self.assertTrue(p.refresh_reference())
        self.assertTrue(old.isVisible())
        p._unavailable()
        self.assertFalse(old.isVisible())

    def test_catalogue_current_reader_defaults_and_parent_close(self):
        p = NodeCatalogPanel()
        self.addCleanup(evt.dispose, p)
        p.show()
        p.list.setCurrentRow(
            next((i for i, e in enumerate(p.entries) if e["key"] == "event:community_group_024"))
        )
        self.qt.processEvents()
        self.assertTrue(p.open_current_event_reference())
        d = p.current_reference_window
        self.assertIsNone(d.panel.choice_id)
        self.assertFalse(evt.pictures(d.panel))
        self.assertEqual(d.node_reference_banner.text(), "节点资料")
        p.refresh()
        self.assertTrue(d.isVisible())
        p.close()
        self.qt.processEvents()
        self.assertFalse(d.isVisible())


if __name__ == "__main__":
    unittest.main()
