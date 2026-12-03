from tests.catalog_reading import player_text, source_text, mark_reading
from rouge.data_ref.knowledge_store import source_validation
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import json,shutil,unittest
from PySide6.QtWidgets import QApplication
from rouge.data_ref import current_settlement_reference as model
from rouge.ui.current_settlement_view import CurrentSettlementPanel
from rouge.ui.current_battle_view import CurrentBattlePanel
ROOT=Path(__file__).resolve().parents[1]

class CurrentSettlementView318Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.qt=QApplication.instance()or QApplication([])
    def panel(self,sid='ro6_n_1_2'):
        p=CurrentSettlementPanel(sid);p.resize(850,430);p.show();self.addCleanup(p.close);self.qt.processEvents();return p
    def test_default_unknown_and_explicit_gold_no_experience1013(self):
        p=self.panel();self.assertIsNone(p.result['conditional_base_gold']);p.entry.setCurrentIndex(p.entry.findData('map'));self.assertEqual(p.result['conditional_base_gold'],{'minimum':1,'maximum':1});self.assertIn('旧版经验',player_text(p.reader));self.assertNotIn('1013',player_text(p.reader));self.assertNotIn('433770',player_text(p.reader));self.assertNotIn('未闭合',player_text(p.reader));self.assertEqual(json.loads(source_text(p.reader)),p.result)
    def test_same_name_special_vs_pursuit_and_regional_switch_no_stale_numbers(self):
        ref=model.packet();sid=next(sid for sid,r in ref['directory']['data']['rows'].items()if r['name']=='“闹乐”'and r['original_stage']['difficulty']=='NORMAL');p=self.panel(sid)
        for key,expected in [('event',{'minimum':3,'maximum':3}),('pursuit',{'minimum':0,'maximum':0}),('unknown',None)]:p.entry.setCurrentIndex(p.entry.findData(key));self.assertEqual(p.result['conditional_base_gold'],expected)
        p.region.setCurrentIndex(p.region.findData('side_path'));self.assertIsNone(p.result['conditional_base_gold'])
    def test_nonzero_both_readers_preserve_context_tab_scroll_selection_on_refresh(self):
        p=self.panel();p.entry.setCurrentIndex(p.entry.findData('map'));p.region.setCurrentIndex(p.region.findData('portal'));p.resize(850,300)
        before = mark_reading(p.reader), (p.entry.currentData(),p.region.currentData())
        self.assertTrue(p.refresh_reference())
        self.assertEqual(before, ((p.reader.document, p.reader.reading), (p.entry.currentData(),p.region.currentData())))
    @source_validation()
    def test_actual_source_damage_clears_numeric_and_historical_reference_manual_recheck(self):
        p=self.panel();p.entry.setCurrentIndex(p.entry.findData('map'));manifest=json.loads((ROOT/model.MANIFEST).read_bytes())
        with TemporaryDirectory()as folder:
            root=Path(folder)
            for name in(model.MANIFEST,*manifest['files']):
                dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(ROOT/name,dest)
            with patch.object(model,'ROOT',root):
                file=root/model.DATA;raw=file.read_bytes();file.write_bytes(raw+b' ');self.assertFalse(p.refresh_reference());self.assertIsNone(p.result);self.assertEqual(source_text(p.reader),'');self.assertNotIn('10',player_text(p.reader));file.write_bytes(raw);self.assertTrue(p.refresh_reference());self.assertEqual(p.result['conditional_base_gold'],{'minimum':1,'maximum':1})
    def test_grouped_reward_entries_and_parent_loss_clears_base_subpanel(self):
        p=CurrentBattlePanel('ro6_n_1_2');self.addCleanup(p.close)
        self.assertEqual([p.tabs.tabText(i)for i in range(p.tabs.count())],['地图与关卡','敌人和机制','出怪与条件','奖励与条件'])
        self.assertEqual([p.rewards.sections.tabText(i)for i in range(2)],['可能获得','通关收入'])
        self.assertIs(p.rewards.sections.widget(1),p.settlement)
        p.settlement.entry.setCurrentIndex(p.settlement.entry.findData('map'));p._clear();self.assertIsNone(p.settlement.result);self.assertEqual(source_text(p.settlement.reader),'')
    @source_validation()
    def test_only_base_source_failure_does_not_claim_other_evidence_failed(self):
        p=CurrentBattlePanel('ro6_n_1_2');self.addCleanup(p.close)
        with patch.object(model,'packet',return_value=None):self.assertTrue(p.refresh_reference());self.assertIsNone(p.settlement.result);self.assertIsNotNone(p.result);self.assertIsNotNone(p.rewards.result);self.assertTrue(any(card.image for section in p.overview.document.sections for card in section.cards))

if __name__=='__main__':unittest.main()
