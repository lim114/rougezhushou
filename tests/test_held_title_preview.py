"""Only the inventory preview can read a card before its description."""
from concurrent.futures import Future
import unittest
from unittest.mock import Mock, patch

import numpy as np

from rouge.vision.page_ocr import PageOCR
from tests.test_page_ocr_058 import _Provider


class TitlePreviewTests(unittest.TestCase):
    def test_prepared_titles_require_same_model_and_every_pixel_before_completion(self):
        from rouge.vision.page_detection import InventoryPreparation
        frame = np.full((60, 100, 3), 88, np.uint8)
        provider = Mock()
        provider._configuration.return_value = ('model',)
        job = InventoryPreparation(Future(), Future())
        job.short_rows.set_result((('model',), frame.copy(), []))
        with patch('rouge.vision.held_title_preview.preview_names', return_value=('止痛片',)) as read:
            self.assertEqual(job.preview(frame, provider), ('止痛片',))
            frame[-1, -1, 2] += 1
            self.assertFalse(job.preview(frame, provider))
            frame[-1, -1, 2] -= 1
            provider._configuration.return_value = ('replacement',)
            self.assertFalse(job.preview(frame, provider))
            provider._configuration.return_value = ('model',)
            job.text.set_result(None)
            self.assertFalse(job.preview(frame, provider))
            read.assert_called_once()
        empty = InventoryPreparation(job.text, Future())
        self.assertFalse(empty.preview(frame, provider))
        pending = InventoryPreparation(Future(), Future())
        pending.text.cancel()
        self.assertIsNone(pending.short_rows.result(timeout=1))

    def test_wrong_adjacent_illustration_cannot_confirm_the_name(self):
        from rouge.data_ref.held_cards import held_item_index
        from rouge.vision.held_title_preview import _matches_icon
        from rouge.vision.relic_recognition import _refined_template
        _, index = held_item_index()
        ticket = index['竞技场贵宾券'][0]
        art, mask = _refined_template(ticket, 37)
        h, w = mask.shape
        patch = np.full((55, 54, 3), 25, np.uint8)
        y, x = 28-h//2, 29-w//2
        patch[y:y+h, x:x+w] = art
        self.assertTrue(_matches_icon(patch, ticket))
        self.assertFalse(_matches_icon(patch, index['止痛片'][0]))

    def test_short_rows_arrive_before_wide_batch_without_changing_full_ocr(self):
        provider = _Provider()
        provider.crops[0] = np.full((10, 150, 3), 10, np.uint8)
        reader = PageOCR(provider, reuse_text_rows=True)
        reader._supported = lambda: True
        frame = np.zeros((50, 120, 3), np.uint8)
        seen = []

        def preview(image, rows):
            self.assertTrue(np.array_equal(frame, image))
            self.assertEqual(len(provider.text_rec.calls), 2)
            seen.append(rows)

        result = reader(frame, on_short_rows=preview)[0]
        self.assertEqual(seen, [result[1:]])
        self.assertEqual(result, reader(frame, force_discovery=True)[0])
        self.assertTrue(reader.metrics['complete_current_texts'])

    def test_no_body_required_and_unrelated_controls_veto_preview(self):
        from rouge.vision.held_title_preview import preview_names
        image = np.zeros((1000, 1800, 3), np.uint8)
        rows = []

        def word(text, x, y, score=.99):
            return [[[x,y],[x+90,y],[x+90,y+30],[x,y+30]], text, score]

        for i, label in enumerate(('收起', '零件箱', '干员', '编队')):
            rows.append(word(label, 200+400*i, 935))
        titles = ['止痛片', '长生者之证', '四叶草化石', '竞技场贵宾券', '翱翼', '液体化肥']
        for i, title in enumerate(titles):
            x, y = 310 + 500*(i%3), 160 + 170*(i//3)
            image[y+5:y+25, x+5:x+85:3] = (100, 220, 100)
            rows.append(word(title, x, y))
        with patch('rouge.vision.held_title_preview._matches_icon', return_value=True):
            self.assertEqual(preview_names(image, rows), tuple(titles))
            for label in ('技能', '分支+', '购买', '刷新', '收藏品增益'):
                self.assertFalse(preview_names(image, rows+[word(label, 450, 75)]))
            self.assertFalse(preview_names(image, rows[1:]))
            self.assertFalse(preview_names(image, rows[:2]+rows[3:]))
            self.assertFalse(preview_names(np.zeros_like(image), rows))
            with patch('rouge.vision.held_title_preview.artwork_families') as families:
                from rouge.data_ref.held_cards import held_item_index
                families.return_value = {held_item_index()[1][titles[0]][0]}
                self.assertEqual(preview_names(image, rows), tuple(titles[1:]))
            self.assertEqual(preview_names(image, rows[:-1]+[word('液体化肥', 1310, 330, .8)]),
                             tuple(titles[:-1]))
        self.assertFalse(preview_names(image, rows))
