"""Only the inventory preview can read a card before its description."""
from concurrent.futures import Future
import unittest
from unittest.mock import Mock, patch

import numpy as np

from rouge.vision.page_ocr import PageOCR
from tests.test_page_ocr_058 import _Provider


class TitlePreviewTests(unittest.TestCase):
    def test_dense_grid_requires_four_footer_labels_and_checks_outside_controls(self):
        from rouge.vision.held_grid import read_grid
        image = np.full((1000, 1800, 3), 18, np.uint8)
        for y in (120, 290, 460):
            for x in (310, 810, 1310):
                image[y:y+24, x:x+90:2] = (120, 210, 115)
                image[y+42:y+60, x:x+200:3] = 195
        for x in (210, 1358, 1553):
            image[955:982, x:x+42:2] = 220
        reader = Mock()
        footer = ['收起', '干员', '编队', '零件箱']
        def recognize(crops):
            self.assertEqual(len(crops), 13)
            return [(n, .99) for n in ['止痛片']*9 + footer], 0
        reader.side_effect = recognize
        self.assertFalse(read_grid(image[:250], reader))
        reader.assert_not_called()
        rows = read_grid(image, reader)
        self.assertEqual(len(rows), 13)
        changed = image.copy()
        changed[15, 15] = 60
        self.assertEqual(read_grid(changed, reader, previous=lambda: (image, rows)), rows)
        reader.assert_called_once()
        changed[119, 310, 2] += 1  # outside ink but inside model crop
        read_grid(changed, reader, previous=lambda: (image, rows))
        self.assertEqual(reader.call_count, 2)
        # Clipped trailing whitespace on a scaled footer may depress its
        # score. The second reading must agree and be confident on its own.
        original, _ = recognize([None]*13)
        original[10] = ('干员 ', .86)
        for focused, accepted in [(('干员', .98), True), (('其他', .99), False), (('干员', .84), False)]:
            probe = Mock(side_effect=[(list(original), 0), ([focused], 0)])
            self.assertEqual(bool(read_grid(image, probe)), accepted)
            self.assertEqual(len(probe.call_args.args[0]), 1)
            self.assertLess(probe.call_args.args[0][0].shape[1], 75)
        footer[-1] = '其他'
        self.assertFalse(read_grid(image, reader))
        footer[-1] = '零件箱'
        from PIL import Image, ImageDraw, ImageFont
        import os
        from pathlib import Path
        font = ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts/msyhbd.ttc'), 26)
        reader.reset_mock()
        for gray, label in ((60, '技能'), (180, '购买'), (165, '分支+'), (191, '当前余额')):
            panel = Image.new('L', (150, 46), 15)
            ImageDraw.Draw(panel).text((10, 2), label, font=font, fill=gray)
            image[40:86, 100:250] = np.asarray(panel)[:, :, None]
            self.assertFalse(read_grid(image, reader))
        reader.assert_not_called()

    def test_only_unused_grid_for_same_window_and_model_can_lend_crops(self):
        from rouge.vision.page_detection import SettlingDetection
        detection = SettlingDetection()
        self.addCleanup(detection.close)
        discovery = Mock()
        discovery._configuration.return_value = ('model',)
        detection.text_provider = discovery.provider
        detection.generation, detection.seq = 3, 9
        detection.source = dict(target={'hwnd': 12}, client_rect=(0, 0, 800, 600))
        frame = dict(detection.source, generation=3, seq=10)
        detection.future, detection.text_future, detection.grid = Future(), Future(), Future()
        full, text = detection.future, detection.text_future
        detection.grid.set_result((('model',), 'pixels', ['label']))
        for changes in (dict(generation=4), dict(seq=9), dict(target={'hwnd': 13}),
                        dict(client_rect=(0, 0, 801, 600))):
            self.assertIsNone(detection.replaced_grid({**frame, **changes}, discovery))
        self.assertIsNone(detection.replaced_grid(frame, Mock()))
        self.assertFalse(full.cancelled() or text.cancelled())
        previous = detection.replaced_grid(frame, discovery)
        self.assertTrue(full.cancelled() and text.cancelled())
        self.assertIsNone(detection.replaced_grid(frame, discovery))
        self.assertEqual(previous(), ('pixels', ['label']))
        discovery._configuration.return_value = ('different',)
        self.assertEqual(previous(), ('pixels', []))

    def test_rejected_grid_uses_original_short_read(self):
        from rouge.vision.page_detection import InventoryPreparation
        frame = np.zeros((360, 640, 3), np.uint8)
        provider = Mock()
        job = InventoryPreparation(Future(), Future(), Future())
        job.grid.set_result((provider._configuration(), frame, []))
        job.short_rows.set_result((provider._configuration(), frame, [object()]))
        with patch('rouge.vision.held_title_preview.preview_names', side_effect=[(), ('止痛片',)]):
            self.assertEqual(job.preview(frame, provider), ('止痛片',))

    def test_inventory_can_publish_before_text_detection_starts(self):
        from threading import Event
        from rouge.vision.frame_buffer import FrameBuffer
        from rouge.vision.page_detection import SettlingDetection
        from rouge.vision.viewport import prepare_frame
        found, release = Event(), Event()
        frame = np.full((360, 640, 3), 35, np.uint8)
        buffer = FrameBuffer(settle_seconds=60)
        buffer.offer(frame, 1.)
        provider = Mock()
        discovery = Mock(provider=provider)
        preview = SettlingDetection()
        self.addCleanup(preview.close)

        def detect(*args):
            found.set()
            self.assertTrue(release.wait(5))
            return provider, frame, ([], 0.)

        with patch('rouge.vision.page_detection._prepare', side_effect=detect), \
                patch('rouge.vision.held_grid.read_grid', return_value=[object()]), \
                patch('rouge.vision.held_title_preview.preview_names', return_value=('止痛片',)):
            try:
                preview.offer(buffer, provider, discovery=discovery, inventory_visible=True)
                current = preview.take_text(discovery, preview=True)
                self.assertTrue(found.wait(3))
                self.assertTrue(current.grid.done())
                self.assertEqual(current.preview(prepare_frame(frame)[0], discovery), ('止痛片',))
                self.assertFalse(current.text.done())
            finally:
                release.set()
            current.text.result(timeout=5)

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
