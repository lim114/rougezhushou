import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from rouge.data_ref import current_exchange_reference as offers
from rouge.data_ref import current_reconstruction as model
from rouge.data_ref.knowledge_store import source_validation
from rouge.ui.current_reconstruction_view import CurrentReconstructionDialog
from rouge.ui.expansion_view import ExpansionUpdatePanel
from rouge.ui.node_catalog_view import NodeCatalogPanel
from tests import event_document_checks as evt
from tests.test_current_exchange_reference_323 import clone as clone_offers
from tests.test_current_reconstruction_344 import clone


class CurrentReconstructionView344Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt = QApplication.instance() or QApplication([])

    def dialog(self, target=None):
        d = CurrentReconstructionDialog(target)
        d.show()
        self.qt.processEvents()
        self.addCleanup(evt.dispose, d)
        return d

    def choose(self, p, cid):
        p.select_scene(p.result["choices"][cid]["scene_id"])
        p.select_choice(cid)
        self.qt.processEvents()

    def test_default_four_document_options_no_assumed_inventory_or_irrelevant_controls(self):
        p = self.dialog().panel
        self.assertIsNone(p.choice_id)
        self.assertEqual(len(p.choice_ids()), 4)
        self.assertEqual(p.naturals.value(), -1)
        self.assertTrue(p.natural_controls.isHidden())
        self.assertFalse(evt.pictures(p))
        self.assertTrue("catalogue" not in p.links)
        self.assertFalse(
            any((hasattr(p, k) for k in ("gold", "offer", "difficulty", "operator", "action_points")))
        )

    def test_natural_controls_only_restore_and_count_boundary_blocks_followup(self):
        p = self.dialog().panel
        self.choose(p, "doc-choice:10")
        self.assertTrue(p.natural_controls.isVisible())
        for value in (0, 1):
            p.naturals.setValue(value)
            self.assertFalse(p.follow_scene())
        p.naturals.setValue(2)
        self.assertTrue(p.follow_scene())
        self.assertTrue(p.natural_controls.isHidden())
        self.choose(p, "doc-choice:12")
        self.assertTrue(evt.pictures(p))
        self.assertTrue(evt.pictures(p) and evt.pictures(p)[0].image)
        self.assertIn("不再次消耗2件自然物", evt.text(p, False))
        self.assertTrue(p.follow_scene())
        self.assertEqual(len(p.choice_ids()), 0)

    def test_all_six_document_paths_stop_at_own_terminal_and_do_not_sum_rewards(self):
        p = self.dialog().panel
        for path, end in [
            ([2, 4, 16, 18], "doc:19"),
            ([6, 8, 22, 24], "doc:25"),
            ([2, 4, 20], "doc:21"),
            ([6, 8, 26], "doc:27"),
            ([10, 12], "doc:13"),
            ([14], "doc:15"),
        ]:
            p.go_start()
            for row in path:
                self.choose(p, "doc-choice:" + str(row))
                self.assertTrue(p.follow_scene())
            self.assertEqual(p.scene_id, end)
            self.assertEqual(len(p.choice_ids()), 0)
            self.assertFalse(p.follow_scene())
            self.assertTrue("catalogue" not in p.links)

    def test_offer_directory_only_known_relic_offerings_not_reward_or_parts(self):
        p = self.dialog().panel
        for cid in ("doc-choice:2", "doc-choice:16"):
            self.choose(p, cid)
            self.assertTrue("catalogue" in p.links)
            self.assertTrue(p.open_catalogue())
            child = p.catalogue_dialog
            self.assertIsNone(child.panel.item_id)
            self.assertEqual(child.panel.count.text(), "当前筛选284件 · 目录共284件")
            self.assertEqual(child.panel.items.count(), 284)
        for cid in (
            "doc-choice:4",
            "doc-choice:6",
            "doc-choice:8",
            "doc-choice:22",
            "doc-choice:24",
            "doc-choice:12",
        ):
            self.choose(p, cid)
            self.assertTrue("catalogue" not in p.links)
            self.assertFalse(p.open_catalogue())
            self.assertFalse(child.isVisible())

    def test_raw_continue_has_no_doc_next_or_relic_directory_and_raw_scene_no_menu(self):
        p = self.dialog(model.locate("choices", "choice_ro6_sacrifice1_6")).panel
        self.assertEqual(p.choice_id, "source-choice")
        self.assertFalse(p.follow_scene())
        self.assertTrue("catalogue" not in p.links)
        self.assertIn("不按编号指定类型", evt.text(p, False))
        p = self.dialog(model.locate("scenes", "scene_ro6_sacrifice1_enter")).panel
        self.assertEqual(len(p.choice_ids()), 0)
        self.assertEqual(p.scene_id, "source-scene")

    def test_parent_refresh_preserves_two_nonzero_readings_and_natural_condition(self):
        d = self.dialog()
        d.resize(850, 440)
        p = d.panel
        self.choose(p, "doc-choice:10")
        p.naturals.setValue(2)
        evt.check_refresh(p)

    def test_owned_offer_directory_state_survives_refresh_and_switch_closes_it(self):
        p = self.dialog().panel
        self.choose(p, "doc-choice:2")
        self.assertTrue(p.open_catalogue())
        child = p.catalogue_dialog
        op = child.panel
        op.offer.setCurrentIndex(op.offer.findData(False))
        op.search.setText("焚毁")
        op.items.setCurrentRow(0)
        self.qt.processEvents()
        selected = op.item_id
        self.assertIsNotNone(selected)
        self.assertTrue(p.refresh_reference())
        self.assertIs(p.catalogue_dialog, child)
        self.assertEqual((op.item_id, op.search.text(), op.offer.currentData()), (selected, "焚毁", False))
        self.choose(p, "doc-choice:6")
        self.assertFalse(child.isVisible())

    @source_validation()
    def test_optional_offer_source_loss_closes_only_child_not_verified_event(self):
        p = self.dialog().panel
        self.choose(p, "doc-choice:2")
        self.assertTrue(p.open_catalogue())
        child = p.catalogue_dialog
        text = evt.text(p, False)
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clone_offers(root)
            f = root / offers.DATA
            f.write_bytes(f.read_bytes() + b" ")
            with patch.object(offers, "ROOT", root):
                self.assertTrue(p.refresh_reference())
                self.assertFalse(child.isVisible())
                self.assertTrue("catalogue" not in p.links)
                self.assertEqual(evt.text(p, False), text)
                self.assertFalse(p.open_catalogue())
        self.assertTrue(p.refresh_reference())
        self.assertTrue("catalogue" in p.links)
        self.assertIsNone(p.catalogue_dialog)

    @source_validation()
    def test_bad_reward_picture_keeps_text_whole_source_loss_clears_and_recovers_manually(self):
        p = self.dialog().panel
        self.choose(p, "doc-choice:12")
        with TemporaryDirectory() as folder:
            root = Path(folder)
            clone(root)
            with patch.object(model, "ROOT", root):
                pic = root / p.result["data"]["icon_reference"]["file"]
                raw = pic.read_bytes()
                pic.write_bytes(raw + b"x")
                text = evt.text(p, False)
                self.assertTrue(p.refresh_reference())
                self.assertIn("图片暂缺", evt.pictures(p)[0].text if evt.pictures(p) else "")
                self.assertEqual(evt.text(p, False), text)
                pic.write_bytes(raw)
                f = root / model.DATA
                raw = f.read_bytes()
                f.write_bytes(raw + b" ")
                self.assertFalse(p.refresh_reference())
                self.assertFalse(evt.pictures(p))
                self.assertEqual(evt.text(p, True), "")
                f.write_bytes(raw)
                self.assertTrue(p.refresh_reference())
                self.assertIsNone(p.scene_id)
                self.assertIsNone(p.choice_id)

    def test_exact_version_entry_default_original_does_not_autoconnnect_document(self):
        p = ExpansionUpdatePanel()
        self.addCleanup(evt.dispose, p)
        p.show()
        p.scope.setCurrentIndex(p.scope.findData(False))
        p.category.setCurrentIndex(p.category.findData("choices"))
        key = "choice_ro6_sacrifice1_1"
        p.entries.setCurrentRow(
            next(
                i for i in range(p.entries.count()) if p.entries.item(i).data(Qt.ItemDataRole.UserRole) == key
            )
        )
        self.qt.processEvents()
        self.assertTrue(p.open_documented_flow())
        d = p.flow_dialog
        self.assertEqual(d.panel.result["requested_original"]["id"], key)
        self.assertFalse(d.panel.follow_scene())
        self.assertTrue(p.refresh_reference())
        self.assertTrue(d.isVisible())
        p._unavailable()
        self.assertFalse(d.isVisible())

    def test_node_default_and_parent_closes_event_and_owned_catalogue(self):
        p = NodeCatalogPanel()
        self.addCleanup(evt.dispose, p)
        p.show()
        p.list.setCurrentRow(
            next(i for i, e in enumerate(p.entries) if e["key"] == "event:community_group_025")
        )
        self.qt.processEvents()
        self.assertTrue(p.open_current_event_reference())
        d = p.current_reference_window
        self.assertEqual(d.panel.scene_id, "doc:1")
        self.assertIsNone(d.panel.choice_id)
        self.assertEqual(d.node_reference_banner.text(), "节点资料")
        self.choose(d.panel, "doc-choice:2")
        self.assertTrue(d.panel.open_catalogue())
        child = d.panel.catalogue_dialog
        p.refresh()
        self.assertTrue(child.isVisible())
        p.close()
        self.qt.processEvents()
        self.assertFalse(d.isVisible())
        self.assertFalse(child.isVisible())


if __name__ == "__main__":
    unittest.main()
