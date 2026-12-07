"""Fixed relic effects stay scoped to qualified previews and matching enemies."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from rouge.data_ref.current_battle_reference import stage_reference
from rouge.data_ref import expansion_reference
from rouge.engine.current_enemy_forecast import forecasts


class CurrentEnemyRelics489Tests(unittest.TestCase):
    config = {'difficulty': {'value': 4}}

    def forecast_enemy(self, stage_id, enemy_id, held=()):
        stage = stage_reference(stage_id)
        enemy = next(row for row in stage['enemies'] if row['id'] == enemy_id)
        return forecasts(stage, self.config, held_relics=held)[enemy['key']]

    def test_grade_eight_and_zone_scale_with_one_and_two_relics(self):
        stage = stage_reference('ro6_n_2_6')
        duck = next(row for row in stage['enemies'] if row['id'] == 'enemy_2001_duckmi')
        config = {'difficulty': {'value': 8}, 'zone': {'id': 'zone_1'}}
        # 18,000 HP and 100 ATK gain the grade bonuses (30% / 15%)
        # and first-zone growth (5%). Great Silence scales HP by 0.7;
        # the starting relic scales both HP and ATK by 1.3.
        cases = (
            ((), 24570, 120.75),
            (('rogue_6_relic_legacy_88',), 17199, 120.75),
            (('rogue_6_relic_legacy_88', 'rogue_6_start_4'), 22358.7, 156.975),
        )
        for held, hp, atk in cases:
            with self.subTest(held=held):
                stats = forecasts(stage, config, held_relics=held)[duck['key']]['environment_component']
                self.assertAlmostEqual(stats['maxHp'], hp)
                self.assertAlmostEqual(stats['atk'], atk)
                self.assertEqual((stats['def'], stats['magicResistance']), (200, 30))

    def test_same_duck_uses_independent_final_scalers_on_both_source_paths(self):
        held = ('rogue_6_relic_legacy_84', 'rogue_6_relic_legacy_85',
                'rogue_6_relic_fight_26', 'rogue_6_start_4', 'rogue_6_relic_final_10',
                'rogue_6_relic_legacy_84')
        for stage_id, scope in (
            ('ro6_n_1_1', 'source_equal_fixed_environment_component'),
            ('ro6_n_2_6', 'current_declared_fixed_environment_component'),
        ):
            with self.subTest(stage=stage_id):
                row = self.forecast_enemy(stage_id, 'enemy_2001_duckmi', held)
                stats = row['environment_component']
                self.assertEqual(row['scope'], scope)
                self.assertAlmostEqual(stats['maxHp'], 33011.55)
                self.assertAlmostEqual(stats['atk'], 169)
                self.assertEqual((stats['def'], stats['magicResistance']), (200, 30))
                self.assertEqual(row['applied_relics'], held[:-1])
                self.assertEqual(row['applied_relic_attributes']['rogue_6_relic_legacy_84'], ('maxHp',))
                self.assertIn('减防组合待核验', ' '.join(row['pending']))
                self.assertIsNone(row['complete_current_total'])
                self.assertFalse(row['actual_gameplay_verified'])

    def test_exact_hound_selector_and_elite_selector_never_spill(self):
        held = ('rogue_6_relic_cargo_12', 'rogue_6_relic_fight_26')
        normal = self.forecast_enemy('ro6_n_2_6', 'enemy_2134_shrshep', held)
        self.assertEqual(normal['applied_relics'], ())
        duck = self.forecast_enemy('ro6_n_2_6', 'enemy_2001_duckmi', held)
        self.assertAlmostEqual(duck['environment_component']['maxHp'], 19800)
        self.assertEqual(duck['environment_component']['atk'], 100)
        self.assertEqual(duck['applied_relics'], held[1:])
        stage_id, enemy_id = 'ro6_e_4_1', 'enemy_2137_shsdgo'
        before = self.forecast_enemy(stage_id, enemy_id)['environment_component']['atk']
        hound = self.forecast_enemy(stage_id, enemy_id, held[:1])
        self.assertAlmostEqual(hound['environment_component']['atk'], before / 2)
        self.assertEqual(hound['applied_relic_attributes'], {held[0]: ('atk',)})

    def test_callbacks_and_unsupported_defense_are_outside_the_subtotal(self):
        held = ('rogue_6_relic_cargo_11', 'rogue_6_relic_fight_25',
                'rogue_6_relic_fight_30', 'rogue_6_relic_fight_22')
        stage_id, enemy_id = 'ro6_n_2_6', 'enemy_2134_shrshep'
        without = self.forecast_enemy(stage_id, enemy_id)
        with_held = self.forecast_enemy(stage_id, enemy_id, held)
        self.assertEqual(without['environment_component'], with_held['environment_component'])
        self.assertEqual(with_held['applied_relics'], ())
        for name in ('厄运火杆', '猎犬咖啡', '探测先锋', '河谷祭祈'):
            self.assertIn(name, ' '.join(with_held['pending']))

    def test_source_loss_does_not_apply_old_relic_data_or_mutate_the_stage(self):
        stage = stage_reference('ro6_n_2_6')
        before = deepcopy(stage)
        expected = forecasts(stage, self.config)
        with patch.object(expansion_reference, 'packet', return_value=None):
            unavailable = forecasts(stage, self.config, held_relics=('rogue_6_start_4',))
        self.assertEqual(stage, before)
        for key, item in unavailable.items():
            self.assertEqual(item['environment_component'], expected[key]['environment_component'])
            self.assertEqual(item['applied_relics'], ())
            self.assertIn('藏品数值未计入', ' '.join(item['pending']))
