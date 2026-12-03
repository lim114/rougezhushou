import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_resource_events as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_resource_events_view import CurrentResourceEventsPanel
from rouge.ui.expansion_view import ExpansionUpdatePanel
from tests import event_document_checks as evt
from tests.test_current_resource_events_329 import by_original, clone


class CurrentResourceEventsView329Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def panel(self, title, key=None):
        t = model.locate("choices", key) if key else None
        p = CurrentResourceEventsPanel(title, t["scene_id"] if t else None, t["choice_id"] if t else None)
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

    def test_all32_scenes24_actions_gold_control_only_fixed_cost_events(self):
        count = 0
        for title in model.packet()["data"]["events"]:
            p = self.panel(title)
            self.assertEqual(hasattr(p, "gold"), title in model.GOLD_EVENTS)
            for sid, s in p.result["scenes"].items():
                p.select_scene(sid)
                self.assertEqual(len(p.choice_ids()), len(s["choice_ids"]))
                for key in s["choice_ids"]:
                    self.select(p, key)
                    count += 1
                    self.assertIn(p.result["choices"][key]["title"], evt.text(p, False))
                    self.assertFalse("battle" in p.links)
                    self.assertTrue(p.document and p.document.allows("next"))
        self.assertEqual(count, 24)

    def test_fixed_cost_boundaries_disable_only_unpaid_choice_and_preserve_selection(self):
        p = self.panel("敲动杠杆", "choice_ro6_res5_2")
        selected = p.choice_id
        for gold in (-1, 0, 9, 10):
            p.gold.setValue(gold)
            self.assertEqual(p.choice_id, selected)
            self.assertEqual(bool(p.document and p.document.allows("next")), gold == -1 or gold >= 10)
            if gold == 9:
                self.assertFalse(p.follow_scene())
                self.assertIn("不足以支付", evt.text(p, False))
        p.gold.setValue(3)
        self.select(p, by_original(p.result, "choice_ro6_res5_3")["id"])
        self.assertTrue(p.follow_scene())
        self.assertEqual(p.scene_id, "scene_ro6_res5_3")

    def test_each_random_part_category_keeps_unknown_pool_and_exact_follow(self):
        p = self.panel("货从口出")
        for n, kind in enumerate(("加工品", "概念体", "自然物"), 1):
            p.go_start()
            self.select(p, by_original(p.result, "choice_ro6_res3_" + str(n))["id"])
            self.assertIn("1件" + kind, evt.text(p, False))
            p.gold.setValue(3)
            self.assertFalse(p.follow_scene())
            p.gold.setValue(4)
            self.assertTrue(p.follow_scene())
            self.assertEqual(p.scene_id, "scene_ro6_res3_" + str(n))

    def test_two_nonzero_readers_gold_phase_choice_survive_refresh(self):
        p = self.panel("敲动杠杆", "choice_ro6_res5_2")
        p.gold.setValue(10)
        evt.check_refresh(p)

    @source_validation()
    def test_actual_public_damage_clears_and_recovery_requires_manual_scene(self):
        p = self.panel("货从口出", "choice_ro6_res3_1")
        p.gold.setValue(4)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clone(root)
            f = root / model.DATA
            raw = f.read_bytes()
            with patch.object(model, "ROOT", root):
                f.write_bytes(raw + b" ")
                self.assertFalse(p.refresh_reference())
                self.assertIsNone(p.result)
                self.assertEqual(evt.text(p, True), "")
                f.write_bytes(raw)
                self.assertTrue(p.refresh_reference())
                self.assertIsNone(p.scene_id)
                self.assertIsNone(p.choice_id)
                self.assertEqual(p.gold.value(), 4)

    def test_all56_version_entries_exact_and_parent_refresh_owns_window(self):
        p = ExpansionUpdatePanel()
        p.show()
        self.addCleanup(evt.dispose, p)
        p.scope.setCurrentIndex(p.scope.findData(False))
        d = model.packet()["data"]
        for cat, keys in (("scenes", d["originals"]["scenes"]), ("choices", d["originals"]["choices"])):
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
                self.assertEqual(
                    (child.panel.scene_id, child.panel.choice_id), (t["scene_id"], t["choice_id"])
                )
                self.assertTrue(p.refresh_reference())
                self.assertTrue(child.isVisible())
        old = child
        self.assertTrue(p.open_documented_flow())
        self.assertFalse(old.isVisible())
        child = p.flow_dialog
        p._unavailable()
        self.assertFalse(child.isVisible())


if __name__ == "__main__":
    unittest.main()
