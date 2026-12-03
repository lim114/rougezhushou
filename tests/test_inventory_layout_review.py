"""Compact inventory keeps its source limits, selected reading and held evidence."""
from rouge.data_ref.knowledge_store import source_validation
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from rouge.ui.player_inventory import InventoryPanel
from rouge.data_ref import expansion_reference as reference

class InventoryLayoutReview(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.gui=QApplication.instance()or QApplication([])
 def panel(self):
  run=SimpleNamespace(state={});p=InventoryPanel(run);self.addCleanup(p.close);p.held.setChecked(False);p.resize(980,540);p.show();self.gui.processEvents();return p,run
 def test_scope_is_accessible_without_losing_filter_or_reading(self):
  p,run=self.panel();p.search.setText('攻击');p.entries.setCurrentRow(0);self.gui.processEvents();identity=p.entries.currentItem().data(Qt.ItemDataRole.UserRole)
  self.assertFalse(p.status.isVisible());self.assertIn('持有清单待核对',p.summary.text());p.scope.click();self.assertTrue(p.status.isVisible());self.assertIn('目录按所选资料范围显示',p.status.text())
  p.refresh();self.assertTrue(p.scope.isChecked());self.assertEqual(p.search.text(),'攻击');self.assertEqual(p.entries.currentItem().data(Qt.ItemDataRole.UserRole),identity)
 def test_source_loss_remains_visible_and_recovery_does_not_reselect(self):
  p,run=self.panel();p.entries.setCurrentRow(0);self.assertTrue(p.reader.isVisible())
  with patch('rouge.ui.player_inventory.reference.packet',return_value=None):p.refresh()
  self.assertFalse(p.status.isVisible());self.assertIn('暂无收藏品资料',p.summary.text());self.assertFalse(p.reader.isVisible());self.assertEqual(p.entries.count(),0)
  p.refresh();self.assertGreater(p.entries.count(),0);self.assertIsNone(p.entries.currentItem());self.assertFalse(p.source_button.isVisible())
 @source_validation()
 def test_reused_catalog_checks_current_bytes_even_when_file_size_matches(self):
  panel,_ = self.panel()
  original = panel.catalog_rows
  panel.refresh()
  self.assertIs(panel.catalog_rows, original)
  with TemporaryDirectory() as directory:
   name = reference.PACK + '/sources.json'
   resolve = reference._file
   changed = Path(directory) / 'sources.json'
   raw = resolve(name).read_bytes()
   changed.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
   with patch.object(reference, '_file', side_effect=lambda path: changed if path == name else resolve(path)):
    panel.refresh()
    self.assertEqual(panel.entries.count(), 0)
    self.assertIsNone(panel.catalog_rows)
  panel.refresh()
  self.assertGreater(panel.entries.count(), 0)
  self.assertIsNot(panel.catalog_rows, original)
 def test_complete_claim_uses_quantities_and_members_not_a_flag_alone(self):
  p,run=self.panel();identity=next(iter(p.rows));run.state={'inventory_verified':True,'relic_count':2,'relics':{identity:{}}};before=deepcopy(run.state);p.refresh()
  self.assertIn('持有清单待核对',p.summary.text());self.assertNotIn('本局收藏品已核对完整',p.status.text());self.assertEqual(run.state,before)
  run.state['relic_count']=1;p.refresh();self.assertIn('持有清单已核对完整',p.summary.text())
  run.state['relics'][identity]['held']=None;p.refresh();self.assertIn('持有清单待核对',p.summary.text())
  run.state['relics'][identity]['held']=True;p.refresh();self.assertIn('持有清单已核对完整',p.summary.text())
 def test_item_actions_follow_the_selected_reader_and_survive_refresh(self):
  p,run=self.panel();self.assertFalse(p.source_button.isVisible());p.entries.setCurrentRow(0);self.gui.processEvents();self.assertTrue(p.source_button.isVisible());self.assertTrue(p.reference_button.isVisible())
  selected=p.entries.currentItem();text=p.detail.toPlainText();p.hide_reader.click();p.refresh();self.assertFalse(p.reader.isVisible());self.assertIs(p.entries.currentItem(),selected);self.assertEqual(p.detail.toPlainText(),text)

if __name__=='__main__':unittest.main()
