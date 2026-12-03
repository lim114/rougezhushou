import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_encounters as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_encounters_view import CurrentEncountersPanel
from rouge.ui.current_event_battles_view import CurrentEventBattlesPanel
from rouge.ui.expansion_view import ExpansionUpdatePanel
from tests import event_document_checks as evt
from tests.test_current_encounters_327 import by_original, clone


class CurrentEncountersView327Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def panel(self, title, original=None):
        target = model.locate("choices", original) if original else None
        p = CurrentEncountersPanel(
            title, target["scene_id"] if target else None, target["choice_id"] if target else None
        )
        p.resize(960, 550)
        p.show()
        self.addCleanup(evt.dispose, p)
        self.qt.processEvents()
        return p

    def select(self, p, cid):
        for i in range(len(p.choice_ids())):
            if p.choice_ids()[i] == cid:
                p.select_choice(p.choice_ids()[i])
                return
        self.fail("Missing " + cid)

    def test_all_23_scenes_25_groups_and_only_black_has_controller_control(self):
        for title in model.packet()["data"]["events"]:
            p = self.panel(title)
            self.assertEqual(hasattr(p, "controller"), title == "黑诞")
            for sid, s in p.result["scenes"].items():
                p.select_scene(sid)
                self.assertEqual(len(p.choice_ids()), len(s["choice_ids"]))
                for cid in s["choice_ids"]:
                    self.select(p, cid)
                    c = p.result["choices"][cid]
                    self.assertIn(c["title"], evt.text(p, False))
                    self.assertEqual("battle" in p.links, c["has_documented_battle_link"])

    def test_required_controller_false_blocks_only_its_branch_same_choice_kept(self):
        p = self.panel("黑诞", "choice_ro6_normal2_1")
        selected = p.choice_id
        for value in (None, False, True, None):
            p.controller.setCurrentIndex(p.controller.findData(value))
            self.assertEqual(p.choice_id, selected)
            self.assertEqual(bool(p.document and p.document.allows("next")), value is not False)
            if value is False:
                self.assertFalse(p.follow_scene())
        self.select(p, by_original(p.result, "choice_ro6_normal2_2")["id"])
        p.controller.setCurrentIndex(p.controller.findData(False))
        self.assertTrue(p.document and p.document.allows("battle"))
        self.assertTrue(p.open_battle())
        self.assertEqual(p.battle_dialog.panel.choice_id, "choice_ro6_normal2_2")

    def test_setup_only_follows_narrative_then_exact_emergency_config_browser(self):
        p = self.panel("鸭托邦", "choice_ro6_bat3_2")
        self.assertFalse("battle" in p.links)
        self.assertFalse(p.open_battle())
        self.assertTrue(p.follow_scene())
        cid = by_original(p.result, "choice_ro6_bat3_5")["id"]
        self.select(p, cid)
        self.assertTrue(p.open_battle())
        child = p.battle_dialog
        self.assertEqual(child.panel.stages.itemData(1), "ro6_e_t_3")
        self.assertEqual(child.panel.stages.count(), 2)
        self.assertIsNone(child.panel.stages.currentData())
        p.go_start()
        self.assertFalse(child.isVisible())

    def test_two_nonzero_readers_controller_and_child_state_preserved_refresh(self):
        p = self.panel("黑诞", "choice_ro6_normal2_2")
        p.resize(850, 440)
        p.controller.setCurrentIndex(p.controller.findData(False))
        evt.check_refresh(p)
        p.open_battle()
        child = p.battle_dialog
        child.panel.stages.setCurrentIndex(child.panel.stages.findData("ro6_t_13"))
        evt.check_refresh(p)
        self.assertEqual(child.panel.stages.currentData(), "ro6_t_13")
        self.assertTrue(child.isVisible())

    @source_validation()
    def test_optional_battle_source_failure_keeps_flow_and_actual_core_damage_clears(self):
        p = self.panel("鸭托邦", "choice_ro6_bat3_5")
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
                f.write_bytes(raw)
                self.assertTrue(p.refresh_reference())
                self.assertIsNone(p.scene_id)
                self.assertIsNone(p.choice_id)

    def test_battle_browser_full_dialog_exact_parent_preserves_refresh_and_closes(self):
        p = CurrentEventBattlesPanel("鸭托邦", "choice_ro6_bat3_5")
        p.show()
        self.addCleanup(evt.dispose, p)
        self.assertTrue(p.flow_button.isVisible())
        self.assertTrue(p.open_full_flow())
        child = p.flow_dialog
        self.assertEqual(child.panel.scene_id, "scene_ro6_bat3_2")
        self.assertEqual(child.panel.choice_id, model.locate("choices", "choice_ro6_bat3_5")["choice_id"])
        self.assertTrue(p.refresh_reference())
        self.assertTrue(child.isVisible())
        self.assertTrue(p.open_full_flow())
        self.assertFalse(child.isVisible())
        child = p.flow_dialog
        p.close()
        self.assertFalse(child.isVisible())

    def test_actual_update_all_original_variants_and_scenes_have_exact_full_flow_entry(self):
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
                target = model.locate(cat, key)
                self.assertEqual(child.panel.scene_id, target["scene_id"])
                self.assertEqual(child.panel.choice_id, target["choice_id"])
                self.assertTrue(p.refresh_reference())
                self.assertTrue(child.isVisible())
        p._unavailable()
        self.assertFalse(child.isVisible())


if __name__ == "__main__":
    unittest.main()
