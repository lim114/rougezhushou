import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QApplication, QWidget
from rouge.ui.player_compact import CompactAssistant
from rouge.ui.player_overlay_settings import OverlayPreferences


class Destinations(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gui = QApplication.instance() or QApplication([])

    def setUp(self):
        self.owner = QWidget()
        self.owner.run = SimpleNamespace(state={'id':'one', 'started_at':10})
        self.owner.player_notes = self.owner.public_archive = self.owner.public_statistics = None
        self.owner.closing = False
        self.owner.map_overlay_reference = None
        self.owner.session_recorder = None
        self.bar = CompactAssistant(self.owner)
        self.bar.game_binding.timer.stop()
        self.bar.show()
        self.gui.processEvents()
        self.addCleanup(self.owner.deleteLater)
        self.addCleanup(self.bar.close)
        self.addCleanup(setattr,self.owner,"closing",True)

    def battle(self):
        self.owner.run.state['last_node_content'] = dict(kind='battle', title='猎犬病原', stage_id='ro6_n_1_1')
        self.bar.refresh()
        self.gui.processEvents()
        return self.bar.enemy_strip

    def test_exact_stage_strip_geometry_and_retirement(self):
        strip = self.battle()
        self.assertTrue(strip.isVisible())
        self.assertIn(strip,self.bar.game_binding.surfaces())
        self.assertTrue(strip.isWindow())
        self.assertTrue(strip.testAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating))
        self.assertEqual(self.bar.height(),36)
        self.assertEqual(strip.y()-self.bar.geometry().bottom()-1,7)
        self.assertFalse(strip.mask().contains(QPoint(36,16)))
        self.assertTrue(strip.mask().contains(QPoint(16,16)))
        self.assertEqual(len(strip.buttons),10)
        image=strip.grab().toImage()
        self.assertEqual(image.pixelColor(0,0).alpha(),0)
        self.assertGreater(image.pixelColor(round(16*image.devicePixelRatio()),round(16*image.devicePixelRatio())).alpha(),0)
        self.bar.set_pinned(False)
        self.assertFalse(strip.windowFlags() & Qt.WindowType.WindowStaysOnTopHint)
        self.bar.toggle_visibility()
        self.assertFalse(strip.isVisible())
        self.bar.toggle_visibility()
        self.assertTrue(strip.isVisible())
        self.bar.enemy_enabled.setChecked(False)
        self.assertFalse(strip.isVisible())
        self.assertEqual(strip.buttons,[])
        self.bar.enemy_enabled.setChecked(True)
        self.assertTrue(strip.isVisible())
        self.owner.run.state.clear()
        self.bar.refresh()
        self.assertFalse(strip.isVisible())
        self.assertIsNone(strip.stage)

    def test_selected_position_beats_last_battle_and_never_borrows_another_node(self):
        strip = self.battle()
        node = dict(id='a')
        graph = dict(status='matched',selected_node='a',nodes=[node])
        self.owner.map_overlay_reference = dict(captured_at=12,observation=dict(map=graph))
        self.bar.refresh()
        self.assertFalse(strip.isVisible())
        node['content'] = dict(kind='battle',variant_id='ro6_e_1_1',title='猎犬病原',source='same_frame_selected_node')
        self.bar.refresh()
        self.assertEqual(strip.stage['id'],'ro6_e_1_1')
        node['content']['title']='其它关卡'
        self.bar.refresh()
        self.assertFalse(strip.isVisible())
        self.owner.map_overlay_reference['captured_at']=8
        self.assertEqual(self.bar.confirmed_battle()['id'],'ro6_n_1_1')

    def test_source_loss_clears_cached_portraits_and_missing_image_keeps_name(self):
        with patch('rouge.data_ref.current_battle_reference.picture_for_enemy',return_value=None):
            strip=self.battle()
        self.assertEqual(strip.buttons[0].text(),strip.stage['enemies'][0]['name'][0])
        with patch('rouge.data_ref.knowledge_store.KnowledgeStore.refresh_reference',return_value=None):
            strip.refresh()
            self.assertFalse(strip.isVisible())
            self.assertEqual(strip.buttons,[])
        strip.refresh()
        self.assertTrue(strip.isVisible())

    def test_settings_round_trip_independent_switches(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'player-map-overlay.json'
            path.write_text('{"enabled":false,"other":42}')
            self.bar.overlay_preferences=OverlayPreferences(path)
            self.bar.map_overlay_enabled.blockSignals(True)
            self.bar.map_overlay_enabled.setChecked(False)
            self.bar.enemy_enabled.setChecked(False)
            self.assertEqual(json.loads(path.read_bytes()),dict(enabled=False,enemy_avatars=False,other=42))
            self.bar.overlay_preferences.save(True)
            self.assertIs(OverlayPreferences(path).data['enemy_avatars'],False)

    def test_no_confirmed_stage_opens_local_catalogue_then_exact_enemy(self):
        self.bar.buttons['当前作战'].click()
        host=self.bar.reference_window
        self.assertIs(host.pages.currentWidget(),self.bar.battle_directory)
        self.assertTrue(self.bar.battle_directory.panel.document.allows('ro6_n_1_1'))
        strip=self.battle()
        strip.buttons[1].click()
        panel=host.pages.currentWidget().panel
        self.assertEqual(panel.stage_id,'ro6_n_1_1')
        self.assertEqual(panel.enemy_key,strip.stage['enemies'][1]['key'])

    def test_ambiguous_event_stays_in_directory_and_exact_scene_opens(self):
        state=self.owner.run.state
        state['last_node_content']=dict(kind='event',title='桑尼的邀请',scene_candidates=['scene_ro6_res1_enter','scene_ro6_res1_1'])
        self.bar.buttons['节点与事件'].click()
        host=self.bar.reference_window
        self.assertIs(host.pages.currentWidget(),self.bar.event_directory)
        state['last_node_content']['scene_candidates']=['scene_ro6_res1_enter']
        self.bar.buttons['节点与事件'].click()
        self.assertEqual(host.pages.currentWidget().panel.scene_id,'scene_ro6_res1_enter')
        self.assertFalse(self.owner.isVisible())
