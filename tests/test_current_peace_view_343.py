import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_peace as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_peace_view import CurrentPeaceDialog
from rouge.ui.expansion_view import ExpansionUpdatePanel
from rouge.ui.node_catalog_view import NodeCatalogPanel
from tests import event_document_checks as evt
from tests.test_current_peace_343 import clone


class CurrentPeaceView343Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def dialog(self, *args):
        d = CurrentPeaceDialog(*args)
        d.show()
        self.qt.processEvents()
        self.addCleanup(evt.dispose, d)
        return d

    def choose(self, p, key):
        p.select_scene(p.result["choices"][key]["scene_id"])
        p.select_choice(key)
        self.qt.processEvents()

    def test_default_no_reward_no_condition_or_resource_input(self):
        p = self.dialog().panel
        self.assertIsNone(p.choice_id)
        self.assertFalse(evt.pictures(p))
        self.assertTrue(p.completion_controls.isHidden())
        self.assertIsNone(p.completed.currentData())
        self.assertEqual(len(p.choice_ids()), 2)
        self.assertFalse(
            any(
                (hasattr(p, n) for n in ("offer", "gold", "difficulty", "parts", "operator", "action_points"))
            )
        )

    def test_join_has_exact_image_and_followup_two_distinct_options(self):
        p = self.dialog("scene_ro6_task1_enter", "choice_ro6_task1_1").panel
        self.assertTrue(evt.pictures(p))
        self.assertTrue(evt.pictures(p) and evt.pictures(p)[0].image)
        self.assertTrue(p.completion_controls.isHidden())
        self.assertTrue(p.follow_scene())
        self.assertEqual(len(p.choice_ids()), 2)
        self.assertIsNone(p.choice_id)

    def test_completion_control_only_move_and_no_map_or_inverse(self):
        p = self.dialog("scene_ro6_task1_1", "choice_ro6_task1_3").panel
        self.assertTrue(p.completion_controls.isVisible())
        self.assertFalse("battle" in p.links)
        self.assertFalse(p.follow_scene())
        for value in (True, False, None):
            p.completed.setCurrentIndex(p.completed.findData(value))
            self.assertEqual(p.choice_id, "choice_ro6_task1_3")
            self.assertIsNone(p.result["actual_moved"])
            self.assertIn("未完成并不保证一定移动", evt.text(p, False))
        self.choose(p, "choice_ro6_task1_4")
        self.assertTrue(p.completion_controls.isHidden())
        self.assertIn("【仅作标记】", evt.text(p, False))
        self.assertNotIn("【仅本页条件对照】", evt.text(p, False))

    def test_leave_clears_reward_and_move_specific_conditions(self):
        p = self.dialog("scene_ro6_task1_1", "choice_ro6_task1_3").panel
        p.completed.setCurrentIndex(p.completed.findData(True))
        self.choose(p, "choice_ro6_task1_2")
        self.assertFalse(evt.pictures(p))
        self.assertFalse(evt.pictures(p) and evt.pictures(p)[0].image)
        self.assertTrue(p.completion_controls.isHidden())
        self.assertTrue(p.follow_scene())
        self.assertEqual(len(p.choice_ids()), 0)

    def test_two_nonzero_readings_choice_condition_and_tab_preserved(self):
        d = self.dialog("scene_ro6_task1_1", "choice_ro6_task1_3")
        d.resize(850, 440)
        p = d.panel
        p.completed.setCurrentIndex(p.completed.findData(False))
        evt.check_refresh(p)

    @source_validation()
    def test_bad_picture_fallback_source_loss_clear_and_manual_recovery(self):
        p = self.dialog("scene_ro6_task1_1", "choice_ro6_task1_3").panel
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
                self.assertFalse(evt.pictures(p))
                self.assertTrue(p.completion_controls.isHidden())
                self.assertEqual(evt.text(p, True), "")
                f.write_bytes(raw)
                self.assertTrue(p.refresh_reference())
                self.assertIsNone(p.scene_id)
                self.assertIsNone(p.choice_id)

    def test_all_seven_version_entries_refresh_and_owned_child_cleanup(self):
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
                t = model.locate(category, key)
                self.assertEqual((d.panel.scene_id, d.panel.choice_id), (t["scene_id"], t["choice_id"]))
                if old:
                    self.assertFalse(old.isVisible())
                old = d
        self.assertTrue(p.refresh_reference())
        self.assertTrue(old.isVisible())
        p._unavailable()
        self.assertFalse(old.isVisible())

    def test_node_current_reader_default_version_notice_and_parent_close(self):
        p = NodeCatalogPanel()
        self.addCleanup(evt.dispose, p)
        p.show()
        p.list.setCurrentRow(
            next((i for i, e in enumerate(p.entries) if e["key"] == "event:community_group_019"))
        )
        self.qt.processEvents()
        self.assertTrue(p.open_current_event_reference())
        d = p.current_reference_window
        self.assertIsNone(d.panel.choice_id)
        self.assertIsNone(d.panel.completed.currentData())
        self.assertFalse(evt.pictures(d.panel))
        self.assertEqual(d.node_reference_banner.text(), "节点资料")
        p.refresh()
        self.assertTrue(d.isVisible())
        p.close()
        self.qt.processEvents()
        self.assertFalse(d.isVisible())


if __name__ == "__main__":
    unittest.main()
