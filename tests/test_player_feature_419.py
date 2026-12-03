import unittest,tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from rouge.ui.player_note_selector import catalogue_snapshot,SceneNoteSelector
from rouge.data_ref.note_targets import reference_target
from rouge.storage.note_store import NoteStore,content_key
from rouge.ui.player_recent_notes import RecentNotesPanel
class SelectorTests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.gui=QApplication.instance()or QApplication([]);cls.rows=catalogue_snapshot()['rows']
 def test_current_catalogue_contexts_resolve_exactly(self):
  self.assertTrue(self.rows)
  for row in self.rows[::max(1,len(self.rows)//12)]:self.assertIsNotNone(reference_target(row['context']))
  self.assertEqual(len({content_key(r['context'])for r in self.rows}),len(self.rows))
 def test_filter_is_intersection_and_unknown_not_every_floor(self):
  rows=[{'floors':['floor1'],'nodes':['作战']},{'floors':['unknown'],'nodes':['作战']},{'floors':['floor1'],'nodes':['不期而遇']}]
  for i,row in enumerate(rows):row.update(label=str(i),context={'kind':'reference-stage','title':str(i),'variant_id':'["test-source","'+str(i)+'"]'})
  with patch('rouge.ui.player_note_selector.catalogue_snapshot',return_value={'rows':rows,'unavailable':[]}):widget=SceneNoteSelector()
  self.addCleanup(widget.close)
  widget.floor.setCurrentIndex(widget.floor.findData('floor1'));widget.node.setCurrentIndex(widget.node.findData('作战'))
  self.assertEqual([widget.scene.itemData(i)for i in range(1,widget.scene.count())],[rows[0]['context']])
  widget.floor.setCurrentIndex(widget.floor.findData('unknown'));widget.node.setCurrentIndex(widget.node.findData(None))
  self.assertEqual([widget.scene.itemData(i)for i in range(1,widget.scene.count())],[rows[1]['context']])
 def test_manual_selection_pauses_follow_without_run_write(self):
  with tempfile.TemporaryDirectory()as d:
   state={'id':'one','last_node_content':{'kind':'event','title':'原场景'}};run=SimpleNamespace(state=state.copy());panel=RecentNotesPanel(run,NoteStore(d));target=self.rows[0]['context']
   try:
    panel.select_context(target);self.assertFalse(panel.follow.isChecked());self.assertEqual(panel.context,target);self.assertIn('手选固定资料',panel.scene.text());self.assertEqual(run.state,state);self.assertFalse(list(Path(d).iterdir()))
    panel.refresh();self.assertEqual(panel.context,target)
   finally:panel.close()
 def test_selection_preserved_and_source_loss_clears_picker(self):
  with patch('rouge.ui.player_note_selector.catalogue_snapshot',return_value={'rows':self.rows[:3],'unavailable':[]}):
   widget=SceneNoteSelector();widget.scene.setCurrentIndex(1);old=widget.scene.currentData();widget.reload();self.assertEqual(widget.scene.currentData(),old)
  with patch('rouge.ui.player_note_selector.catalogue_snapshot',return_value={'rows':[],'unavailable':['固定资料']}):widget.reload();self.assertEqual(widget.scene.count(),0);self.assertIsNone(widget.scene.currentData())
  widget.close()
