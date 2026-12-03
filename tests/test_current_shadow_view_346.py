import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_shadow as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_shadow_view import CurrentShadowDialog
from rouge.ui.expansion_view import ExpansionUpdatePanel
from rouge.ui.node_catalog_view import NodeCatalogPanel
from tests import event_document_checks as evt
from tests.test_current_shadow_346 import clone


class CurrentShadowView346Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def dialog(self, target=None):
        d = CurrentShadowDialog(target)
        d.show()
        self.qt.processEvents()
        self.addCleanup(evt.dispose, d)
        return d

    def choose(self, p, cid):
        p.select_scene(p.result["choices"][cid]["scene_id"])
        p.select_choice(cid)
        self.qt.processEvents()

    def test_default_no_assumed_choice_no_unrelated_conditions(self):
        p = self.dialog().panel
        self.assertEqual(p.scene_id, "node-1")
        self.assertIsNone(p.choice_id)
        self.assertEqual(len(p.choice_ids()), 2)
        self.assertFalse(evt.pictures(p))
        self.assertFalse(
            any(
                (
                    hasattr(p, k)
                    for k in ("gold", "life", "naturals", "difficulty", "operator", "action_points")
                )
            )
        )

    def test_all49_document_steps_and_random_cards_follow_own_target(self):
        p = self.dialog().panel
        for c in p.result["choices"].values():
            self.choose(p, c["id"])
            self.assertTrue(p.follow_scene(), c["id"])
            self.assertEqual(p.scene_id, c["next_scene_id"])
        p.select_scene("node-18")
        self.assertEqual(len(p.choice_ids()), 0)
        self.assertFalse(p.follow_scene())

    def test_eighth_action_point_loop_remains_manual_separate_from_named_reward(self):
        p = self.dialog().panel
        for _ in range(2):
            self.choose(p, "node-15:option:0")
            self.assertIn("消耗3目标生命值", evt.text(p, False))
            self.assertTrue(p.follow_scene())
            self.choose(p, "node-15:option:0:result:0")
            self.assertIn("不是可以自行挑选", evt.text(p, False))
            p.follow_scene()
            self.choose(p, "node-16:option:0")
            self.assertIn("不能由此认定无限次数", evt.text(p, False))
            p.follow_scene()
            self.assertEqual(p.scene_id, "node-15")
        self.choose(p, "node-17:option:0")
        self.assertTrue(evt.pictures(p))
        self.assertTrue(evt.pictures(p) and evt.pictures(p)[0].image)
        self.assertTrue(p.follow_scene())
        self.assertEqual(p.scene_id, "node-18")
        self.assertFalse(evt.pictures(p))

    def test_raw_choice_no_next_or_inferred_menu_and_explicit_alternate(self):
        p = self.dialog(model.locate("choices", "choice_ro6_normal4_25")).panel
        self.assertEqual(p.choice_id, "source-choice")
        self.assertFalse(p.follow_scene())
        self.assertIn("不根据相同消耗猜", evt.text(p, False))
        p = self.dialog(model.locate("choices", "choice_ro6_normal4_28")).panel
        self.assertTrue(p.follow_scene())
        self.assertEqual(p.result["scenes"][p.scene_id]["source_scene_ids"], ["scene_ro6_normal4_26"])
        self.assertEqual(len(p.choice_ids()), 0)

    def test_parent_refresh_preserves_two_nonzero_readings_choice_and_tab(self):
        d = self.dialog()
        d.resize(850, 440)
        p = d.panel
        self.choose(p, "node-17:option:0")
        evt.check_refresh(p)

    @source_validation()
    def test_bad_picture_keeps_text_broken_source_clears_manual_recovery(self):
        p = self.dialog(model.locate("relics", "rogue_6_relic_artifact_4")).panel
        self.assertTrue(evt.pictures(p))
        with TemporaryDirectory() as f:
            root = Path(f)
            clone(root)
            with patch.object(model, "ROOT", root):
                pic = root / p.result["data"]["icon_reference"]["file"]
                pic.write_bytes(pic.read_bytes() + b"x")
                text = evt.text(p, False)
                self.assertTrue(p.refresh_reference())
                self.assertEqual(evt.text(p, False), text)
                self.assertIn("图片暂缺", evt.pictures(p)[0].text if evt.pictures(p) else "")
                file = root / model.DATA
                raw = file.read_bytes()
                file.write_bytes(raw + b" ")
                self.assertFalse(p.refresh_reference())
                self.assertEqual(evt.text(p, True), "")
                self.assertFalse(evt.pictures(p))
                self.assertFalse(evt.pictures(p) and evt.pictures(p)[0].image)
                file.write_bytes(raw)
                self.assertTrue(p.refresh_reference())
                self.assertIsNone(p.scene_id)
                self.assertIsNone(p.choice_id)

    def test_version_original_and_relic_acquisition_entrances_close_on_loss(self):
        p = ExpansionUpdatePanel()
        self.addCleanup(evt.dispose, p)
        p.show()
        p.scope.setCurrentIndex(p.scope.findData(False))
        p.category.setCurrentIndex(p.category.findData("relics"))
        key = "rogue_6_relic_artifact_4"
        p.entries.setCurrentRow(
            next(
                (
                    i
                    for i in range(p.entries.count())
                    if p.entries.item(i).data(Qt.ItemDataRole.UserRole) == key
                )
            )
        )
        self.qt.processEvents()
        self.assertTrue(p.open_documented_flow())
        d = p.flow_dialog
        self.assertTrue(evt.pictures(d.panel))
        self.assertTrue(p.refresh_reference())
        self.assertTrue(d.isVisible())
        self.assertTrue(p.open_documented_flow())
        self.assertFalse(d.isVisible())
        d = p.flow_dialog
        p._unavailable()
        self.assertFalse(d.isVisible())

    def test_node_banner_default_parent_refresh_and_close(self):
        p = NodeCatalogPanel()
        self.addCleanup(evt.dispose, p)
        p.show()
        p.list.setCurrentRow(
            next(i for i, e in enumerate(p.entries) if e["key"] == "event:community_group_010")
        )
        self.qt.processEvents()
        self.assertTrue(p.open_current_event_reference())
        d = p.current_reference_window
        self.assertIsNone(d.panel.choice_id)
        self.assertEqual(d.node_reference_banner.text(), "节点资料")
        self.choose(d.panel, "node-20:option:0")
        p.refresh()
        self.assertTrue(d.isVisible())
        self.assertEqual(d.panel.choice_id, "node-20:option:0")
        p.close()
        self.qt.processEvents()
        self.assertFalse(d.isVisible())


if __name__ == "__main__":
    unittest.main()
