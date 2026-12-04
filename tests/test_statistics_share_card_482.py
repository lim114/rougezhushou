import unittest

from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication

from rouge.data_ref.catalog import catalog
from rouge.engine.personal_statistics import statistics
from rouge.ui.player_statistics_card import StatisticsCard


def archives():
    first, second = list(catalog()['relics'])[:2]
    return ((first, second), [
        {'state': {'id': 'hidden-run-xyz', 'inventory_verified': True, 'relic_count': 2,
                   'relics': {first: {'held': True}, second: {'held': True}},
                   'resources': {'gold': {'value': 0}}}},
        {'state': {'id': 'b', 'inventory_verified': True, 'relic_count': 1,
                   'relics': {first: {'held': True}}, 'resources': {'gold': {'value': 20}}}},
        {'state': {'id': 'c', 'inventory_verified': True, 'relic_count': 2,
                   'relics': {second: {'held': True}}}},
    ])


class StatisticsShareCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gui = QApplication.instance() or QApplication([])

    def test_complete_inventory_denominator_includes_confirmed_absence_and_excludes_partial_positive(self):
        identities, records = archives()
        result = statistics(records + [records[0]], attention=identities, combination=identities)
        self.assertEqual(result['archive_count'], 3)
        first, second = result['attention']
        self.assertEqual((first['fraction'], second['fraction']), (1.0, 0.5))
        combo = result['combination']
        self.assertEqual((combo['sample_count'], combo['held_count'], combo['excluded_incomplete_count']),
                         (2, 1, 1))
        self.assertEqual(combo['fraction'], 0.5)
        self.assertEqual(result['measures']['gold']['mean'], 10.0)
        self.assertEqual(result['measures']['gold']['sample_count'], 2)

    def test_combination_size_and_duplicates_are_rejected(self):
        identities, records = archives()
        for group in (identities[:1], identities[:1] * 2):
            with self.assertRaises(ValueError):
                statistics(records, combination=group)

    def test_png_is_twice_logical_size_and_uses_only_presentation_content(self):
        identities, records = archives()
        result = statistics(records, attention=identities, combination=identities)
        card = StatisticsCard(result, '最近 20 局 · 全部分队', '<本机测试>')
        text = '\n'.join(card.lines)
        image = QImage.fromData(card.png(), 'PNG')
        self.assertEqual((image.width(), image.height()), (card.width() * 2, card.height() * 2))
        self.assertEqual(image.pixelColor(0, 0).alpha(), 0)
        self.assertEqual(image.pixelColor(image.width() // 2, 5).name(), '#1e1e20')
        self.assertIn('<本机测试>', text)
        self.assertIn('平均结算分：未读 0 有效局', text)
        self.assertIn('平均实托邦：未读 0 有效局', text)
        self.assertIn('排除清单不完整1局', text)
        self.assertIn('当前归档仅含零件总数，未含逐件清单', text)
        self.assertNotIn('hidden-run-xyz', text)


if __name__ == '__main__':
    unittest.main()
