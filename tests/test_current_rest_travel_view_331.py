import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_rest_travel as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_rest_travel_view import CurrentRestTravelPanel
from rouge.ui.expansion_view import ExpansionUpdatePanel
from tests import event_document_checks as evt
from tests.test_current_rest_travel_331 import by_original, clone


class CurrentRestTravelView331Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def panel(self, title, key=None):
        t = model.locate("choices", key) if key else None
        p = CurrentRestTravelPanel(title, t)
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

    def test_all11_document_scenes10_choice_groups_no_resource_inputs_or_false_battle(self):
        count = 0
        for title in ("金色凝滞", "三重身"):
            p = self.panel(title)
            self.assertFalse(hasattr(p, "gold"))
            self.assertFalse(hasattr(p, "fossil"))
            for sid, s in p.result["scenes"].items():
                p.select_scene(sid)
                self.assertEqual(len(p.choice_ids()), len(s["choice_ids"]))
                for key in s["choice_ids"]:
                    self.select(p, key)
                    count += 1
                    self.assertIn(p.result["choices"][key]["title"], evt.text(p, False))
                    self.assertFalse("battle" in p.links)
        self.assertEqual(count, 10)

    def test_rest_all_seven_reference_choices_notice_preserved_exact_followups(self):
        p = self.panel("金色凝滞")
        for n in range(1, 8):
            p.go_start()
            c = by_original(p.result, "choice_ro6_rest_" + str(n))
            self.select(p, c["id"])
            self.assertIn("原注写“随机3个”", evt.text(p, False))
            self.assertIsNone(p.result["actual_menu"])
            self.assertTrue(p.follow_scene())
            self.assertEqual(p.scene_id, c["next_scene_id"])
            self.assertEqual(len(p.choice_ids()), 0)

    def test_triple_accept_is_prose_not_zone_end_decline_has_exact_exit_never_moves(self):
        p = self.panel("三重身", "choice_ro6_evacuate3_3")
        self.assertEqual(p.result["source_request"]["key"], "choice_ro6_evacuate3_3")
        self.assertIn("展示标记不能证明额外生命奖励", evt.text(p, False))
        self.assertTrue(p.follow_scene())
        self.assertEqual(len(p.choice_ids()), 0)
        self.assertFalse(p.follow_scene())
        p.go_start()
        self.select(p, by_original(p.result, "choice_ro6_evacuate_2")["id"])
        self.assertTrue(p.follow_scene())
        exit = by_original(p.result, "choice_ro6_evacuate_4")
        self.select(p, exit["id"])
        self.assertFalse(p.document and p.document.allows("next"))
        self.assertFalse(p.follow_scene())
        self.assertIsNone(p.result["actual_departed"])

    def test_two_nonzero_readers_keep_source_scene_and_option_refresh(self):
        p = self.panel("三重身", "choice_ro6_evacuate3_3")
        source = p.source_request.copy()
        evt.check_refresh(p)
        self.assertEqual(p.source_request, source)

    @source_validation()
    def test_actual_public_damage_clears_source_and_requires_manual_recovery(self):
        p = self.panel("金色凝滞", "choice_ro6_rest_7")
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
                self.assertIsNone(p.source_request)

    def test_all36_version_entries_keep_original_request_and_parent_owned_refresh_close(self):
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
                    (child.panel.scene_id, child.panel.choice_id, child.panel.source_request),
                    (t["scene_id"], t["choice_id"], t["source_request"]),
                )
                self.assertTrue(p.refresh_reference())
                self.assertTrue(child.isVisible())
        old = child
        p.open_documented_flow()
        self.assertFalse(old.isVisible())
        child = p.flow_dialog
        p._unavailable()
        self.assertFalse(child.isVisible())


if __name__ == "__main__":
    unittest.main()
