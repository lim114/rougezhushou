"""Speculative text boxes may serve only the detector input that produced them."""
from concurrent.futures import Future
import unittest
from unittest.mock import Mock, patch

import numpy as np

from rouge.vision.frame_buffer import FrameBuffer
from rouge.vision.page_detection import SettlingDetection, detect_boxes


class SettlingDetectionTests(unittest.TestCase):
    def test_held_views_share_one_budget_and_returning_replaces_a_duplicate(self):
        from rouge.vision.worker import _remember_held_page
        marker = (4, 8, 'run')

        def remember(pages, code, *, side=128, active=marker, **fields):
            frame = dict(image=np.full((side, side, 3), code, np.uint8),
                         client_rect=None, target={'hwnd': 1, 'pid': 2})
            run = dict(relics={'cards': [{'title': str(code), 'confirmed': True}]}, **fields)
            return _remember_held_page(pages, active, frame, run)

        pages = ()
        for value in (1, 2, 3, 4, 1, 5):
            pages = remember(pages, value)
        self.assertEqual([p.names for p in pages], [('5',), ('1',), ('4',), ('3',)])
        self.assertEqual(remember(pages, 6, shop={'status': 'open'}), ())
        self.assertEqual(len(remember(pages, 6, active=(4, 9, 'new'))), 1)
        for value in (6, 7, 8):
            pages = remember(pages, value, side=2048)
        self.assertEqual([p.names for p in pages], [('8',), ('7',)])
        self.assertLessEqual(sum(p.image.nbytes for p in pages), 32 * 1024 * 1024)

    def test_only_pixels_outside_the_verified_game_client_can_differ(self):
        from rouge.vision.worker import HeldPage
        marker = (2, 5, 'same run')
        image = np.full((376, 652, 3), 120, np.uint8)
        frame = dict(image=image, client_rect=[5, 10, 645, 370], target={'hwnd': 1, 'pid': 7})
        held = HeldPage(marker, frame, ('薄行囊',))
        current = image.copy()
        current[:10] = 45
        current[370:] = 62
        current[:, :5] = 84
        current[:, 645:] = 206
        self.assertTrue(held.matches(marker, dict(frame, image=current)))
        unknown = HeldPage(marker, dict(frame, client_rect=None), ('薄行囊',))
        self.assertFalse(unknown.matches(marker, dict(frame, client_rect=None, image=current)))
        for y, x in ((10, 5), (369, 644), (178, 210)):
            changed = current.copy()
            changed[y, x, 1] += 1
            self.assertFalse(held.matches(marker, dict(frame, image=changed)))

    def test_held_names_require_same_run_window_and_every_pixel(self):
        from rouge.vision.worker import HeldPage
        marker = (9, 2, 'run')
        original = dict(image=np.full((360, 640, 3), 40, np.uint8),
                        client_rect=[0, 0, 640, 360], target={'hwnd': 1, 'pid': 2})
        held = HeldPage(marker, original, ('薄行囊',))
        current = dict(original, image=original['image'].copy())
        self.assertTrue(held.matches(marker, current))
        for other in ((10, 2, 'run'), (9, 3, 'run'), (9, 2, 'other')):
            self.assertFalse(held.matches(other, current))
        for change in (dict(target={'hwnd': 4, 'pid': 2}), dict(target={'hwnd': 1, 'pid': 4}),
                       dict(client_rect=[0, 1, 640, 360]), dict(image=current['image'][:-1])):
            self.assertFalse(held.matches(marker, {**current, **change}))
        current['image'][23, 57, 2] += 1
        self.assertFalse(held.matches(marker, current))

    def test_repeated_capture_reuses_only_identical_pixels_in_the_same_client(self):
        buffer = FrameBuffer(settle_seconds=60)
        preview = SettlingDetection()
        self.addCleanup(preview.close)
        image = np.full((360, 640, 3), 40, np.uint8)
        client = [0, 0, 640, 360]
        target = {'hwnd': 1, 'pid': 2}
        buffer.offer(image, 1., client, target)
        with patch('rouge.vision.page_detection._prepare', return_value=None):
            preview.offer(buffer, Mock())
            original = preview.for_frame(buffer.latest())
            original.result(timeout=5)
        buffer.offer(image.copy(), 2., client, target)
        selected = buffer.take(force=True)
        self.assertEqual(selected['seq'], 2)
        self.assertIs(preview.for_frame(selected), original)
        changed = image.copy()
        changed[120, 400, 1] += 1
        for change in (dict(image=changed), dict(client_rect=[0, 1, 640, 360]),
                       dict(target={'hwnd': 3, 'pid': 2}), dict(target={'hwnd': 1, 'pid': 4}),
                       dict(generation=buffer.clear())):
            self.assertIsNone(preview.for_frame({**selected, **change}))

    def test_first_inventory_frame_prepares_text_before_selection(self):
        for cpu_only in (True, False):
            with self.subTest(cpu_only=cpu_only):
                preview = SettlingDetection(whole_page_only=cpu_only)
                self.addCleanup(preview.close)
                buffer = FrameBuffer(settle_seconds=60)
                image = np.full((360, 640, 3), 40, np.uint8)
                buffer.offer(image, 1.)
                discovery = Mock()
                page = discovery.fork_for_preparation.return_value
                with patch('rouge.vision.page_detection._prepare', return_value=(
                        discovery.provider, image, ([], 0.))):
                    preview.offer(buffer, discovery.provider, discovery=discovery, inventory_visible=True)
                    text = preview.take_text(discovery)
                    self.assertIsNotNone(text)
                    self.assertIs(text.result(timeout=5)[2], page.return_value)
                self.assertIsNone(buffer.take())
                buffer.offer(255-image, 2.)
                self.assertIsNone(preview.for_frame(buffer.latest()))

    def test_busy_page_preparation_uses_only_the_free_reader(self):
        from rouge.vision.worker import VisionWorker
        app = Mock(closing=False, busy=True, held_pages=())
        app.settling_detection.whole_page_only = False
        app.automatic=True
        app.mode='ocr'
        app.whole_page=True;app.flags={'active_inventory':True}
        for slot, free in ((0, app.secondary_reader), (1, app.reader)):
            app.sample_jobs = {8: {'slot': slot, 'seq': 27}}
            VisionWorker.prepare_settling_page(app)
            app.settling_detection.offer.assert_called_once_with(
                app.capture.buffer, free._discovery_ocr.provider, discovery=free._discovery_ocr,
                previous=free._last_frame, inventory_visible=True)
            app.settling_detection.offer.reset_mock()
        for jobs in ({8: {'slot': 0, 'seq': 0}},
                     {8: {'slot': 0, 'seq': 27}, 9: {'slot': 1, 'seq': 28}}):
            app.sample_jobs = jobs
            VisionWorker.prepare_settling_page(app)
            app.settling_detection.offer.assert_not_called()
        app.sample_jobs = {8: {'slot': 0, 'seq': 27}}
        app.whole_page=False;app.flags={'active_inventory':False}
        VisionWorker.prepare_settling_page(app)
        app.settling_detection.offer.assert_not_called()
        app.settling_detection.whole_page_only = True
        app.whole_page=True;app.flags={'active_inventory':True}
        VisionWorker.prepare_settling_page(app)
        app.settling_detection.offer.assert_not_called()
        app.busy = False
        app.sample_jobs = {}
        app.flags = {'active_inventory': False, 'waiting': True}
        for cpu_only in (True, False):
            app.settling_detection.whole_page_only = cpu_only
            VisionWorker.prepare_settling_page(app)
            app.settling_detection.offer.assert_not_called()
        app.flags = {'active_inventory': True, 'waiting': False}
        VisionWorker.prepare_settling_page(app)
        app.settling_detection.offer.assert_called_once_with(
            app.capture.buffer, app.reader._discovery_ocr.provider, discovery=app.reader._discovery_ocr,
            previous=app.reader._last_frame, inventory_visible=True)

    def test_cpu_ignores_local_animation_and_releases_previous_detection(self):
        buffer = FrameBuffer(settle_seconds=60)
        preview = SettlingDetection(whole_page_only=True)
        self.addCleanup(preview.close)
        image = np.full((360, 640, 3), 40, np.uint8)
        buffer.offer(image, 1.)
        preview.future = Future()
        preview.future.set_result(None)
        previous = image.copy()
        previous[:16] = 255
        preview.offer(buffer, Mock(), discovery=Mock(), previous=previous)
        self.assertIsNone(preview.for_frame(buffer.latest()))

    def test_new_reader_does_not_wait_for_previous_readers_text(self):
        preview = SettlingDetection()
        self.addCleanup(preview.close)
        owner = Mock()
        future = Future()
        preview.text_provider, preview.text_future = owner.provider, future
        self.assertIsNone(preview.take_text(Mock()))
        self.assertIs(preview.take_text(owner), future)
        self.assertIsNone(preview.take_text(owner))

    def test_prepared_text_requires_same_model_and_every_viewport_pixel(self):
        from rouge.vision.page_ocr import PageOCR
        image = np.zeros((30, 40, 3), np.uint8)
        prepared = PageOCR(Mock())
        prepared._current_frame = image.copy()
        prepared.metrics = {'complete_current_texts': True}
        future = Future()
        rows = ([('current text',)], None)
        future.set_result(('original', prepared, rows))
        class Selected(PageOCR):
            configuration = 'original'
            def _configuration(self):return self.configuration
            def __call__(self, image, *, detection):return 'fresh OCR'
        reader = Selected(Mock())
        self.assertIs(reader.read_prepared(image.copy(), future, None), rows)
        self.assertTrue(reader.metrics['settling_text_reused'])
        reader.configuration = 'other'
        self.assertEqual(reader.read_prepared(image, future, None), 'fresh OCR')
        reader.configuration = 'original'
        image[-1, -1, -1] = 1
        self.assertEqual(reader.read_prepared(image, future, None), 'fresh OCR')

    def test_current_detector_input_must_match_and_unfinished_work_never_blocks(self):
        provider = Mock()
        image = np.zeros((20, 30, 3), np.uint8)
        future = Future()
        self.assertIs(detect_boxes(provider, image, future), provider.auto_text_det.return_value)
        prepared = object()
        future.set_result((provider, image.copy(), prepared))
        self.assertIs(detect_boxes(provider, image.copy(), future), prepared)
        other = Mock()
        self.assertIs(detect_boxes(other, image, future), other.auto_text_det.return_value)
        image[0, 0, 0] = 1
        self.assertIs(detect_boxes(provider, image, future), provider.auto_text_det.return_value)
        self.assertEqual(provider.auto_text_det.call_count, 2)

    def test_selected_page_after_transition_cannot_use_prior_frame_task(self):
        buffer = FrameBuffer(settle_seconds=60)
        preview = SettlingDetection()
        self.addCleanup(preview.close)
        first = np.full((360, 640, 3), 40, np.uint8)
        target = {'hwnd': 1, 'pid': 2}
        buffer.offer(first, 1., target=target)
        provider = Mock()
        provider.load_img.side_effect = lambda image: image
        provider.preprocess.side_effect = lambda image: (image, 1., 1.)
        provider.maybe_add_letterbox.side_effect = lambda image, op: (image, op)
        preview.offer(buffer, provider)
        selected = buffer.latest()
        future = preview.for_frame(selected)
        self.assertIsNotNone(future)
        self.assertIs(future.result(timeout=5)[0], provider)
        self.assertIsNone(buffer.take())
        preview.offer(buffer, provider)
        self.assertIs(preview.for_frame(selected), future)
        buffer.offer(255-first, 2., target=target)
        newer = buffer.take(prefer_latest=True)
        self.assertIsNotNone(newer)
        self.assertIsNone(preview.for_frame(newer))
        self.assertIsNone(preview.for_frame({**selected, 'generation': buffer.clear()}))
