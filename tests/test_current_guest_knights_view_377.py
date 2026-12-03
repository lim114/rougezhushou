from shiboken6 import delete
from tests.battle_document_assertions import section_text
import json,unittest
from unittest.mock import patch
from PySide6.QtWidgets import QApplication
from rouge.data_ref import current_guest_knights as model
from rouge.ui.guest_mechanism_view import CurrentGuestKnightsPanel,CurrentGuestKnightsDialog
class GuestBossView377Tests(unittest.TestCase):
 @classmethod
 def setUpClass(cls):cls.app=QApplication.instance()or QApplication([])
 def make(self,key=None):
  panel=CurrentGuestKnightsPanel(model.STAGES[0],key);self.addCleanup(delete,panel);self.addCleanup(panel.close);return panel
 def test_unselected_default_and_explicit_exact_selection(self):
  p=self.make();self.assertIsNone(p.selected_key);self.assertIsNotNone(p.result)
  key=p.result['rows'][0]['key'];self.assertTrue(p.entities.select_value(key))
  self.assertEqual(p.selected_key,key);self.assertIn(model.entity(p.result,key)['enemy']['name'],section_text(p.reader, "reading"))
 def test_related_controls_not_other_enemy_special_options(self):
  p=self.make();key=p.result['rows'][0]['key'];p.entities.select_value(key)
  self.assertEqual(p.topic.count()-1,len(model.topics(p.result,key)))
  self.assertEqual(p.related.count()-1,len(model.related_entities(p.result,key)))
  self.assertEqual(p.related_button.isEnabled(),len(p.result['rows'])>1)
 def test_selected_card_and_complete_sources_remain_separate(self):
  p=self.make();key=p.result['rows'][0]['key'];p.entities.select_value(key)
  topic=model.topics(p.result,key)[0][0];p.topic.setCurrentIndex(p.topic.findData(topic))
  actual=json.loads(section_text(p.reader, "source"));self.assertEqual(actual['documentation_limits_original'],p.result['data']['limits']);self.assertEqual(actual['complete_original_enemy_database'],p.result['data']['originals']['enemy_definitions'][model.entity(p.result,key)['entity_id']]);self.assertIn('duration=4',actual['timing_interpretation_note']);self.assertIn('未证明',actual['timing_interpretation_note']);self.assertEqual(actual['selected_document_card'],model.selected_card(p.result,key,topic))
  self.assertIsNone(actual['actual_skill_time']);self.assertFalse(actual['numeric_model_added'])
 def test_same_source_refresh_preserves_selection_topic_and_tab(self):
  p=self.make();key=p.result['rows'][0]['key'];p.entities.select_value(key);p.topic.setCurrentIndex(1);p.reader.reading["expanded"]=["source"]
  before=(p.selected_key,p.topic.currentData(),p.reader.reading["expanded"],section_text(p.reader, "reading"),section_text(p.reader, "source"))
  self.assertTrue(p.refresh_reference());self.assertEqual(before,(p.selected_key,p.topic.currentData(),p.reader.reading["expanded"],section_text(p.reader, "reading"),section_text(p.reader, "source")))
 def test_source_loss_clears_all_then_recovery_requires_manual_choice(self):
  p=self.make();p.entities.select_value(p.result['rows'][0]['key'])
  with patch.object(model,'reference',return_value=None):self.assertFalse(p.refresh_reference())
  self.assertIsNone(p.result);self.assertIsNone(p.selected_key);self.assertEqual(p.topic.count(),0);self.assertEqual(p.related.count(),0)
  self.assertIsNone(p.reader.document);self.assertEqual(section_text(p.reader, "source"),'');self.assertTrue(p.portrait.isHidden())
  self.assertFalse(p.map_button.isEnabled());self.assertTrue(p.refresh_reference());self.assertIsNone(p.selected_key)
 def test_related_forgery_clears_current_source(self):
  p=self.make();p.entities.select_value(p.result['rows'][0]['key'])
  p.related.addItem('forged',{'enemy_key':'999'});p.related.setCurrentIndex(p.related.count()-1)
  self.assertFalse(p.follow_related());self.assertIsNone(p.result)
 def test_dialog_close_and_escape_clear_actual_source(self):
  d=CurrentGuestKnightsDialog(model.STAGES[0]);self.addCleanup(delete,d);self.addCleanup(d.close);d.show();self.app.processEvents();d.close();self.app.processEvents();self.assertIsNone(d.panel.result)
  e=CurrentGuestKnightsDialog(model.STAGES[0]);self.addCleanup(delete,e);self.addCleanup(e.close);e.reject();self.assertIsNone(e.panel.result)
if __name__=='__main__':unittest.main()
