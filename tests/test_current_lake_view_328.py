import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_lake as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_lake_view import CurrentLakePanel
from rouge.ui.expansion_view import ExpansionUpdatePanel
from tests import event_document_checks as evt
from tests.test_current_lake_328 import cid, clone, sid


class CurrentLakeView328Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def panel(self, n=None):
        p = CurrentLakePanel(model.locate("choices", cid(n)) if n else None)
        p.resize(850, 440)
        p.show()
        self.addCleanup(evt.dispose, p)
        self.qt.processEvents()
        return p

    def select(self, p, key):
        for i in range(len(p.choice_ids())):
            if p.choice_ids()[i] == key:
                p.select_choice(p.choice_ids()[i])
                return
        self.fail("Missing " + key)

    def test_all_ten_scenes_fourteen_action_contexts_no_extra_choices(self):
        p = self.panel()
        total = 0
        for key, s in p.result["scenes"].items():
            p.select_scene(key)
            self.assertEqual(len(p.choice_ids()), len(s["choice_ids"]))
            for c in s["choice_ids"]:
                self.select(p, c)
                total += 1
                self.assertIn(p.result["choices"][c]["title"], evt.text(p, False))
                self.assertEqual("battle" in p.links, c in (cid(5), cid(9)))
        self.assertEqual(total, 14)

    def test_shared_choice_waits_for_phase_preserves_prompt_then_focuses_exact_action(self):
        for n in (4, 6):
            p = self.panel(n)
            self.assertIsNone(p.scene_id)
            self.assertIsNone(p.choice_id)
            self.assertIn("请先从上方选择", evt.text(p, False))
            self.assertTrue(p.refresh_reference())
            self.assertIn("请先从上方选择", evt.text(p, False))
            for s in (1, 5, 6):
                p.select_scene(sid(s))
                self.assertEqual(p.choice_id, cid(n))

    def test_repeated_action_reaches_watch_random_ordinary_follow_disabled_two_results_separate(self):
        p = self.panel(7)
        self.assertEqual(p.scene_id, sid(5))
        self.assertTrue(p.follow_scene())
        self.assertEqual(p.scene_id, sid(6))
        self.select(p, cid(8))
        self.assertFalse(p.follow_scene())
        self.assertFalse(p.document and p.document.allows("next"))
        self.assertTrue(len(evt.actions(p, "outcome:")) == 2)
        self.assertFalse(p.open_documented_outcome(sid(9)))
        for s in (7, 8):
            p.select_scene(sid(6))
            self.select(p, cid(8))
            self.assertTrue(p.open_documented_outcome(sid(s)))
            self.assertEqual(p.scene_id, sid(s))
            self.assertIsNone(p.result["actual_outcome"])
            self.assertFalse(evt.actions(p, "outcome:"))
            self.assertFalse(p.open_documented_outcome(sid(7)))

    def test_normal_urgent_readers_exact_no_default_version_and_back_to_same_phase(self):
        for n, s, stage_count in ((5, 3, 3), (9, 7, 2)):
            p = self.panel(n)
            self.assertTrue(p.open_battle())
            child = p.battle_dialog
            self.assertEqual(child.panel.choice_id, cid(n))
            self.assertEqual(child.panel.stages.count(), stage_count)
            self.assertIsNone(child.panel.stages.currentData())
            self.assertTrue(child.panel.open_full_flow())
            full = child.panel.flow_dialog
            self.assertEqual((full.panel.scene_id, full.panel.choice_id), (sid(s), cid(n)))
            self.assertTrue(p.refresh_reference())
            self.assertTrue(child.isVisible())
            self.assertTrue(full.isVisible())
            p.go_start()
            self.assertFalse(child.isVisible())
            self.assertFalse(full.isVisible())

    def test_two_nonzero_readers_parent_refresh_keeps_phase_choice_and_nested_map(self):
        p = self.panel(9)
        p.resize(850, 360)
        evt.check_refresh(p)
        self.assertTrue(p.open_battle())
        child = p.battle_dialog
        child.panel.stages.setCurrentIndex(child.panel.stages.findData("ro6_e_t_5"))
        self.assertTrue(child.panel.open_battle())
        battle = child.panel.battle_dialog
        evt.check_refresh(p)
        self.assertEqual(child.panel.stages.currentData(), "ro6_e_t_5")
        self.assertTrue(child.isVisible())
        self.assertTrue(battle.isVisible())

    @source_validation()
    def test_optional_map_loss_core_damage_and_manual_recovery_close_children(self):
        p = self.panel(5)
        p.open_battle()
        child = p.battle_dialog
        with patch("rouge.data_ref.current_event_battles.locate", return_value=None):
            self.assertTrue(p.refresh_reference())
            self.assertIsNotNone(p.result)
            self.assertFalse(p.document and p.document.allows("battle"))
            self.assertFalse(child.isVisible())
            self.assertFalse(p.open_battle())
        p.refresh_reference()
        self.assertTrue(p.open_battle())
        child = p.battle_dialog
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clone(root)
            f = root / model.DATA
            raw = f.read_bytes()
            with patch.object(model, "ROOT", root):
                f.write_bytes(raw + b" ")
                self.assertFalse(p.refresh_reference())
                self.assertFalse(child.isVisible())
                self.assertIsNone(p.result)
                self.assertEqual(evt.text(p, True), "")
                self.assertFalse(evt.actions(p, "outcome:"))
                f.write_bytes(raw)
                self.assertTrue(p.refresh_reference())
                self.assertIsNone(p.scene_id)
                self.assertIsNone(p.choice_id)

    def test_version_reader_all_original_scene_and_choice_entries_exact_or_require_phase(self):
        p = ExpansionUpdatePanel()
        p.show()
        self.addCleanup(evt.dispose, p)
        p.scope.setCurrentIndex(p.scope.findData(False))
        r = model.reference()
        for cat, keys in (("scenes", r["scenes"]), ("choices", r["choices"])):
            p.category.setCurrentIndex(p.category.findData(cat))
            for key in keys:
                i = next(
                    i
                    for i in range(p.entries.count())
                    if p.entries.item(i).data(Qt.ItemDataRole.UserRole) == key
                )
                p.entries.setCurrentRow(i)
                self.assertTrue(p.flow_button.isVisible())
                self.assertTrue(p.open_documented_flow())
                child = p.flow_dialog
                t = model.locate(cat, key)
                self.assertEqual(child.panel.scene_id, t["scene_id"])
                self.assertEqual(child.panel.choice_id, None if t["phase_needed"] else t["choice_id"])
                self.assertTrue(p.refresh_reference())
                self.assertTrue(child.isVisible())
        p._unavailable()
        self.assertFalse(child.isVisible())


if __name__ == "__main__":
    unittest.main()
