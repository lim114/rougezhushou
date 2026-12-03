import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_sand_reference as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_sand_view import CurrentSandPanel
from rouge.ui.expansion_view import ExpansionUpdatePanel
from tests import event_document_checks as evt
from tests.test_current_sand_reference_325 import GOOD, clone


class CurrentSandView325Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def panel(self, event="curiosity", sid=None, cid="choice_ro6_end1_1"):
        p = CurrentSandPanel(event, sid, cid)
        p.resize(1050, 620)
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

    def values(self, p, v):
        for key, value in v.items():
            if key == "gold":
                p.gold.setValue(-1 if value is None else value)
            else:
                p.controls[key].setCurrentIndex(p.controls[key].findData(value))

    def test_all_document_choices_scenes_and_no_immediate_battle(self):
        for event in ("informer", "curiosity"):
            p = self.panel(event, cid=None)
            for sid, s in p.result["scenes"].items():
                p.select_scene(sid)
                self.assertEqual(len(p.choice_ids()), len(s["choice_ids"]))
                for cid in s["choice_ids"]:
                    self.select(p, cid)
                    self.assertFalse("battle" in p.links)
                    self.assertFalse(p.open_battle())
                    self.assertIn(p.result["data"]["originals"]["choices"][cid]["title"], evt.text(p, False))

    def test_gold_marker_and_history_allow_reading_but_not_unmet_next(self):
        p = self.panel()
        self.values(p, GOOD)
        self.assertEqual(p.choice_id, "choice_ro6_end1_1")
        self.assertTrue(p.document and p.document.allows("next"))
        self.values(p, {"gold": 49})
        self.assertFalse(p.document and p.document.allows("next"))
        self.assertFalse(p.follow_scene())
        self.assertIn("已知不符", evt.text(p, False))
        self.values(p, {"gold": 50, "target_marked": True})
        self.assertFalse(p.document and p.document.allows("next"))
        self.select(p, "choice_ro6_end1_2")
        self.assertTrue(p.document and p.document.allows("next"))
        self.select(p, "choice_ro6_end1_1")
        self.values(p, {"scope": "history"})
        self.assertTrue(p.document and p.document.allows("next"))
        self.assertTrue(p.follow_scene())
        self.assertEqual(p.scene_id, "scene_ro6_end1_1")
        self.assertEqual(len(p.choice_ids()), 0)

    def test_related_box_preserves_own_covenant_unknown_and_closes_on_context_change(self):
        p = self.panel()
        self.assertTrue(p.open_related())
        child = p.related_dialog
        self.assertEqual(child.panel.scene_id, "scene_ro6_end2_enter")
        self.assertIsNone(child.panel.covenant.currentData())
        self.assertTrue(p.refresh_reference())
        self.assertTrue(child.isVisible())
        self.values(p, {"gold": 0})
        self.assertFalse(child.isVisible())
        self.assertTrue(p.open_related())
        child = p.related_dialog
        with patch("rouge.data_ref.box_event_reference.locate", return_value=None):
            self.assertFalse(p.open_related())
            self.assertFalse(child.isVisible())
            self.assertIsNotNone(p.result)

    def test_same_source_context_and_two_nonzero_readers_kept_on_parent_refresh(self):
        p = self.panel()
        self.values(p, GOOD)
        p.resize(950, 510)
        evt.check_refresh(p)
        p.open_related()
        child = p.related_dialog
        evt.check_refresh(p)
        self.assertTrue(child.isVisible())

    @source_validation()
    def test_actual_corruption_clears_and_recovery_manual_no_private_reset(self):
        p = self.panel()
        p.open_related()
        child = p.related_dialog
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clone(root)
            f = root / model.DATA
            raw = f.read_bytes()
            with patch.object(model, "ROOT", root):
                f.write_bytes(raw + b" ")
                self.assertFalse(p.refresh_reference())
                self.assertIsNone(p.result)
                self.assertFalse(child.isVisible())
                self.assertEqual(evt.text(p, True), "")
                self.assertFalse("related" in p.links)
                f.write_bytes(raw)
                self.assertTrue(p.refresh_reference())
                self.assertIsNone(p.scene_id)
                self.assertIsNone(p.choice_id)

    def test_update_entry_all_seven_five_two_relics_refresh_and_close(self):
        p = ExpansionUpdatePanel()
        p.show()
        self.addCleanup(evt.dispose, p)
        p.scope.setCurrentIndex(p.scope.findData(False))
        d = model.packet()["data"]
        for cat, keys in (
            ("scenes", d["scenes"]),
            ("choices", d["choices"]),
            ("relics", ["rogue_6_relic_final_1", "rogue_6_relic_final_2"]),
        ):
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
                target = model.locate(cat, key)
                self.assertEqual(child.panel.scene_id, target["scene_id"])
                self.assertEqual(child.panel.choice_id, target["choice_id"])
                self.assertIsNone(child.panel.result["context"]["has_alpha"])
                self.assertTrue(p.refresh_reference())
                self.assertTrue(child.isVisible())
        child.panel.open_related()
        box = child.panel.related_dialog
        self.assertTrue(p.open_documented_flow())
        self.assertFalse(child.isVisible())
        self.assertFalse(box.isVisible())
        child = p.flow_dialog
        p.close()
        self.assertFalse(child.isVisible())


if __name__ == "__main__":
    unittest.main()
