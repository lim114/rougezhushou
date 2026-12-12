"""Public UI sampling flow, with only native/recognizer boundaries substituted."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import numpy as np
from PySide6.QtWidgets import QApplication
import rouge.app as module
from rouge.app import MainWindow


class StubReader:
    def __init__(self, read):self.read = read
    def fork(self):return StubReader(self.read)


class SamplingFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.qt=QApplication.instance() or QApplication([])

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root_patch=patch.object(module,'ROOT',Path(self.tmp.name));root_patch.start();self.addCleanup(root_patch.stop)
        for name,file in [('SETTINGS','settings.json'),('RUN_STATE','run.json'),('OPERATOR_STATE','operators.json')]:
            p=patch.object(module,name,Path(self.tmp.name)/file);p.start();self.addCleanup(p.stop)
        for p in (patch.object(module,'list_game_windows',return_value=[]),
                  patch.object(module,'DesktopBackend',return_value=Mock()),
                  patch('rouge.vision.capture.win32gui.IsWindow',return_value=True),
                  patch('rouge.vision.capture.win32gui.IsIconic',return_value=False)):
            p.start();self.addCleanup(p.stop)
        self.window=MainWindow()
        from PySide6.QtCore import QTimer
        from rouge.vision.worker import VisionWorker
        from rouge.core import vision_protocol as v
        import queue
        w=self.window
        client=w.vision
        self.messages=[]
        def receive(message):
            event=v.events.decode(v.encode(message)[4:])
            self.messages.append(event)
            client.accept(event)
        w.worker=VisionWorker(receive)
        with patch('rouge.vision.recognition.ScreenReader.warmup'):
            client.start=lambda:None
            client.send=lambda c:w.worker.handle(v.commands.decode(v.encode(c)[4:]))
            w.worker.configure(v.ConfigureWorker('auto',False,False,'onnx'))
        client.target=w.worker.capture.target={'hwnd':1,'pid':1}
        w.worker.capture.set_collecting(True)
        client.stats=w.worker.capture.stats()
        def drain():
            while True:
                try:fn,args=w.worker.mail.get_nowait()
                except queue.Empty:return
                fn(*args)
        self.pump=QTimer(w)
        self.pump.timeout.connect(drain)
        self.pump.start(2)
        self.addCleanup(self.pump.stop)
        self.addCleanup(self.window.close)
        self.seen=[];self.entered=threading.Event();self.release=threading.Event()
        self.addCleanup(self.release.set)
        def read(image,**kwargs):
            level=int(image[0,0,0]);self.seen.append(level)
            if len(self.seen)==1:
                self.entered.set();self.release.wait(5)
            return {'page':'operator','nodes':[],
                    'operator':{'id':'kaltsit','fields':{'level':level},'scope':'account'}}
        self.window.worker.reader=StubReader(read)
        self.window.worker.secondary_reader=StubReader(read)

    def offer(self,level,at=None):
        image=np.full((120,180,3),level*2,dtype=np.uint8)
        image[::3,:,1]=200-level
        image[0,0,0]=level
        return self.window.worker.capture.buffer.offer(image,time.time()if at is None else at)

    def wait_for(self,predicate,timeout=5):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            self.qt.processEvents()
            if predicate():return
            time.sleep(.01)
        self.fail('Timed out waiting for queued sampling')

    def test_new_scene_can_run_while_two_older_pages_finish(self):
        window = self.window
        window.show_compact()
        window.compact_window.open_inventory()
        window.worker.capture.buffer.prioritize_scene_changes = True
        window.worker.capture.buffer.settle_seconds = 0

        def read(image, **options):
            level = int(image[0, 0, 0])
            self.seen.append(level)
            if level < 80:
                self.release.wait(8)
            return {'page': 'operator', 'nodes': [],
                    'operator': {'id': 'kaltsit', 'fields': {'level': level}, 'scope': 'account'}}

        window.worker.reader.read = window.worker.secondary_reader.read = read
        try:
            self.offer(20)
            window.auto.setChecked(True)
            self.wait_for(lambda: 20 in self.seen)
            self.offer(50)
            window.sample_now(automatic=True)
            self.wait_for(lambda: 50 in self.seen)
            self.offer(80)
            window.worker.capture.buffer.prioritize_scene_changes = False
            window.sample_now(automatic=True)
            self.assertEqual(window.worker.capture.stats()['pending'], 1)
            window.worker.capture.buffer.prioritize_scene_changes = True
            with patch.object(module, 'whole_page_visible', return_value=False):
                window.sample_now(automatic=True)
            self.assertEqual(window.worker.capture.stats()['pending'], 1)
            window.sample_now(automatic=True)
            self.wait_for(lambda: window.last_sample_seq == 3, timeout=2)
            self.assertEqual(len(window.sample_jobs), 2)
        finally:
            self.release.set()
        self.wait_for(lambda: not window.busy)
        self.assertEqual(self.seen, [20, 50, 80])
        self.assertEqual(window.operator_observations['kaltsit']['fields']['level'], 80)
        self.assertEqual(window.observation_timeline.committed_seq, 3)
        self.assertIsNone(window.worker.reserve_reader)

    def test_last_reserved_reader_supplies_both_idle_readers(self):
        window = self.window
        window.show_compact()
        window.compact_window.open_map()
        window.worker.capture.buffer.prioritize_scene_changes = True
        window.worker.capture.buffer.settle_seconds = 0
        current = threading.Event()

        def read(image, **options):
            level = int(image[0, 0, 0])
            self.seen.append(level)
            (current if level == 80 else self.release).wait(8)
            return {'page': 'unknown', 'nodes': []}

        window.worker.reader.read = window.worker.secondary_reader.read = read
        try:
            for level in (20, 50, 80):
                self.offer(level)
                window.auto.setChecked(True)
                window.sample_now(automatic=True)
                self.wait_for(lambda: level in self.seen)
            reserve = window.worker.reserve_reader
            self.assertIsNotNone(reserve)
            self.release.set()
            self.wait_for(lambda: len(window.sample_jobs) == 1)
        finally:
            self.release.set()
            current.set()
        self.wait_for(lambda: not window.busy)
        self.assertIsNone(window.worker.reserve_reader)
        self.assertIs(window.worker.reader, reserve)
        self.assertIsNot(window.worker.secondary_reader, reserve)
        self.assertIs(window.worker.secondary_reader.read, reserve.read)

    def test_short_pages_are_drained_after_busy_reader_without_revisiting(self):
        self.offer(20)
        self.window.auto.setChecked(True)
        self.wait_for(self.entered.is_set)
        self.offer(50);self.offer(80)
        self.release.set()
        self.wait_for(lambda:len(self.seen)==3 and not self.window.busy)
        self.assertEqual(self.seen,[20,80,50])
        self.assertEqual(self.window.observation['operator']['fields']['level'],80)
        self.assertEqual(self.window.operator_observations['kaltsit']['fields']['level'],80)
        self.assertEqual(self.window.worker.capture.stats()['pending'],0)

    def test_burst_deadline_wakes_spare_reader_before_long_poll(self):
        self.window.worker.capture.buffer.prioritize_scene_changes = True
        self.window.period.setValue(5)
        self.offer(20)
        self.window.auto.setChecked(True)
        self.wait_for(self.entered.is_set)
        try:
            self.offer(23)
            self.offer(25)
            self.window.sample_now(automatic=True)
            self.assertTrue(self.window.ready_timer.isActive())
            self.wait_for(lambda: self.window.last_sample_seq == 3, timeout=2)
            self.assertTrue(self.window.busy)
        finally:
            self.release.set()
        self.wait_for(lambda: len(self.seen)==3 and not self.window.busy)
        self.assertEqual(self.seen, [20, 25, 23])

    def test_current_page_commits_before_old_read_finishes_and_history_is_retained(self):
        from copy import deepcopy
        from rouge.data_ref.observation_timeline import memory_model
        window = self.window
        at = time.time()
        rows = {
            20: {'page': 'operator', 'nodes': [], 'captured_at': at,
                 'run': {'resources': {'gold': {'value': 2}}},
                 'operator': {'id': 'kaltsit', 'scope': 'account', 'fields': {'level': 20, 'potential': 3}}},
            80: {'page': 'operator', 'nodes': [], 'captured_at': at + 1,
                 'run': {'resources': {'gold': {'value': 9}}},
                 'operator': {'id': 'kaltsit', 'scope': 'account', 'fields': {'level': 80}}},
        }
        expected_run = memory_model(window.run, ('state',))
        expected_account = memory_model(window.account_cache, ('records', 'issues'))
        for row in rows.values():
            expected_run.apply(row['run'], row['captured_at'])
            expected_account.observe(row['operator'], row['captured_at'])
        def read(image, **kwargs):
            level = int(image[0, 0, 0])
            self.seen.append(level)
            if level == 20:
                self.entered.set();self.release.wait(8)
            return deepcopy(rows[level])
        window.worker.reader.read = window.worker.secondary_reader.read = read
        self.offer(20, at);window.auto.setChecked(True)
        self.wait_for(self.entered.is_set)
        self.offer(80, at + 1)
        try:
            self.wait_for(lambda: window.last_sample_seq == 2, timeout=2)
            self.assertTrue(window.busy)
            self.assertEqual(window.run.state['resources']['gold']['value'], 9)
            self.assertEqual(window.observation_timeline.committed_seq, 0)
        finally:
            self.release.set()
        self.wait_for(lambda: not window.busy)
        self.assertEqual(window.run.state, expected_run.state)
        self.assertEqual(window.account_cache.records, expected_account.records)
        self.assertEqual(window.observation['operator']['fields']['level'], 80)
        self.assertEqual(window.observation_timeline.committed_seq, 2)

    def test_map_updates_while_inventory_is_still_reading_then_replaces_same_frame(self):
        from copy import deepcopy
        from tests.acceptance.player_map_acceptance import fixtures
        from rouge.data_ref.observation_timeline import memory_model
        graph = deepcopy(fixtures()[0][0]);graph['status'] = 'matched'
        at = time.time();window = self.window
        expected = memory_model(window.run, ('state',))
        config = {'difficulty': {'value': 5}}
        complete = {'page': 'exploration', 'nodes': [], 'map': graph,
                    'run': {'map': graph, 'config': config, 'resources': {'gold': {'value': 9}}}}
        expected.apply(complete['run'], at)
        window.show_compact();window.compact_window.open_map()
        view = window.compact_window.map_popup.panel.view
        order = []
        repaint = view.repaint
        refresh = window.refresh_run_observation
        def paint_current():
            order.append(('paint', view.graph['template_id'], window.map_frame_seq))
            repaint()
        def refresh_other_panels(*args, **kwargs):
            order.append(('refresh',))
            return refresh(*args, **kwargs)
        self.enterContext(patch.object(view, 'repaint', paint_current))
        self.enterContext(patch.object(window, 'refresh_run_observation', refresh_other_panels))
        def read(image, **options):
            options['on_map']({'page': 'exploration', 'nodes': [], 'map': deepcopy(graph),
                               'map_config': config, 'run': None, 'operator': None})
            options['on_hud']({'life': {'value': 8}})
            self.entered.set();self.release.wait(8)
            return deepcopy(complete)
        window.worker.reader.read = read
        self.offer(20, at);window.sample_now()
        try:
            self.wait_for(lambda: bool(window.run.state['maps']), timeout=2)
            self.assertTrue(window.busy)
            self.assertEqual(order[:2], [('paint', graph['template_id'], 1), ('refresh',)])
            self.assertEqual(window.compact_window.map_popup.panel.view.graph['template_id'], graph['template_id'])
            # A slower speculative result for this same active job must not
            # replace an already accepted ordinary map with poorer evidence.
            late = {**window.observation, '_sampling': {**window.observation['_sampling'],
                                                       'current_map_preview': True},
                    'map': {**graph, 'status': 'insufficient'}}
            window.sample_received((None, late))
            self.assertEqual(window.observation['map']['status'], 'matched')
            self.assertEqual(window.run.state['resources'], {})
            self.assertEqual(window.run.state['config']['difficulty']['value'], 5)
            self.assertEqual(window.sample_hud['life']['value'], 8)
            self.assertIsNone(window.run.state['inventory_confirmed_at'])
            self.assertEqual(window.observation_timeline.committed_seq, 0)
        finally:self.release.set()
        self.wait_for(lambda: not window.busy)
        self.assertEqual(window.run.state, expected.state)
        self.assertEqual(window.observation_timeline.committed_seq, 1)

    def test_failed_inventory_does_not_invent_resources_or_remove_confirmed_map(self):
        from copy import deepcopy
        from tests.acceptance.player_map_acceptance import fixtures
        graph=deepcopy(fixtures()[0][0]);graph['status']='matched'
        def read(image, **options):
            options['on_map']({'page':'exploration','nodes':[],'map':deepcopy(graph),'run':None,'operator':None})
            self.entered.set();self.release.wait(8)
            raise ValueError('inventory incomplete')
        window=self.window;window.worker.reader.read=read
        self.offer(20)
        with patch.object(window,'show_error') as error:
            window.sample_now()
            try:
                self.wait_for(lambda:bool(window.run.state['maps']),timeout=2)
                self.assertTrue(window.busy)
            finally:self.release.set()
            self.wait_for(lambda:not window.busy)
        self.assertEqual(error.call_count,1)
        self.assertIn(graph['zone_id'],window.run.state['maps'])
        self.assertFalse(window.run.state['resources'])
        self.assertIsNone(window.run.state['inventory_confirmed_at'])

    def test_late_parallel_map_cannot_replace_the_completed_frame(self):
        from copy import deepcopy
        from rouge.vision.map_text_preview import CurrentMapPreview
        from tests.acceptance.player_map_acceptance import fixtures
        window = self.window
        window.worker.map_preview_pool = CurrentMapPreview(window.worker)
        window.worker.reader._engine = object()
        window.show_compact()
        window.compact_window.open_map()
        preview_started = threading.Event()
        release_preview = threading.Event()
        sent = threading.Event()
        graph = deepcopy(fixtures()[0][0])
        graph['status'] = 'matched'
        def delayed_preview(frame, engine, context, publish):
            preview_started.set()
            release_preview.wait(5)
            publish({'page': 'exploration', 'nodes': [], 'map': graph}, 0.)
            sent.set()
        with patch('rouge.vision.map_text_preview.read_alongside_full_frame', delayed_preview):
            self.offer(20)
            window.auto.setChecked(True)
            try:
                self.wait_for(lambda: self.entered.is_set() and preview_started.is_set())
                self.release.set()
                self.wait_for(lambda: not window.busy)
                self.assertEqual(window.observation['page'], 'operator')
            finally:
                release_preview.set()
                self.release.set()
            self.wait_for(sent.is_set)
            self.qt.processEvents()
        self.assertEqual(window.observation['page'], 'operator')
        self.assertFalse(window.run.state['maps'])

    def test_cpu_map_hint_starts_an_ordinary_job_on_the_same_unsettled_frame(self):
        self.check_map_first('openvino')

    def test_gpu_map_hint_gets_the_recognizer_before_full_discovery(self):
        self.check_map_first('openvino-gpu')

    def check_map_first(self, backend):
        from rouge.core.vision_protocol import ConfigureWorker
        window = self.window
        worker = window.worker
        reader = worker.reader
        gpu = backend == 'openvino-gpu'
        with patch('rouge.vision.recognition.ScreenReader.warmup'), patch.object(worker, 'send'):
            worker.configure(ConfigureWorker('adaptive', gpu, gpu, backend))
        self.addCleanup(worker.settling_detection.close)
        worker.reader = reader
        worker.capture.target = window.vision.target
        worker.capture.set_collecting(True)
        window.show_compact()
        window.compact_window.open_map()
        window.worker.reader._engine = object()
        window.worker.capture.buffer.settle_seconds = 30
        window.period.setValue(5)
        previewed = []
        preview_started = threading.Event()
        resume_preview = threading.Event()
        def preview(frame, engine, context, publish):
            previewed.append(frame['seq'])
            preview_started.set()
            resume_preview.wait(5)
        pixels = np.full((240, 400, 3), 35, dtype=np.uint8)
        seq = window.worker.capture.buffer.offer(pixels, time.time())
        with patch('rouge.vision.map_text_preview.pointer_height', return_value=10), \
                patch('rouge.vision.map_text_preview.read_alongside_full_frame', preview):
            window.auto.setChecked(True)
            self.assertFalse(window.busy)
            self.assertIsNotNone(worker.capture.on_pending_frame)
            worker.capture.on_pending_frame()
            try:
                self.wait_for(preview_started.is_set)
                self.assertFalse(self.entered.wait(.1))
                resume_preview.set()
                self.wait_for(lambda: self.entered.is_set() and previewed == [seq])
                self.assertEqual(self.seen, [35])
                self.assertEqual([job['seq'] for job in window.sample_jobs.values()], [seq])
                self.assertEqual(window.worker.capture.stats()['pending'], 0)
            finally:
                resume_preview.set()
                self.release.set()
            self.wait_for(lambda: not window.busy)

    def test_inventory_view_does_not_schedule_a_map_preview(self):
        window = self.window
        window.worker.map_preview_pool = Mock()
        window.worker.reader._engine = object()
        window.show_compact()
        window.compact_window.open_map()
        window.compact_window.open_inventory()
        self.offer(20)
        window.auto.setChecked(True)
        try:
            self.wait_for(self.entered.is_set)
            window.worker.probe_pending_map()
            window.worker.map_preview_pool.probe_pending.assert_not_called()
            window.worker.map_preview_pool.offer.assert_not_called()
        finally:
            self.release.set()
        self.wait_for(lambda: not window.busy)

    def test_map_progress_arriving_after_reset_is_discarded_with_the_full_read(self):
        from copy import deepcopy
        from tests.acceptance.player_map_acceptance import fixtures
        graph=deepcopy(fixtures()[0][0]);graph['status']='matched'
        def read(image, **options):
            self.entered.set();self.release.wait(8)
            options['on_map']({'page':'exploration','nodes':[],'map':deepcopy(graph),'run':None,'operator':None})
            return {'page':'exploration','nodes':[],'map':graph,'run':{'map':graph}}
        window=self.window;window.worker.reader.read=read
        self.offer(20);window.sample_now();self.wait_for(self.entered.is_set)
        window.reset_run();self.release.set();self.wait_for(lambda:not window.busy)
        self.assertFalse(window.run.state['maps'])
        self.assertIsNone(window.observation)

    def test_two_inflight_reads_bound_concurrency_and_reset_invalidates_both(self):
        second_entered = threading.Event()
        def read(image, **kwargs):
            level = int(image[0, 0, 0]);self.seen.append(level)
            (self.entered if level == 20 else second_entered).set()
            self.release.wait(8)
            return {'page': 'operator', 'nodes': [],
                    'operator': {'id': 'kaltsit', 'scope': 'account', 'fields': {'level': level}}}
        self.window.worker.reader.read = self.window.worker.secondary_reader.read = read
        self.offer(20);self.window.auto.setChecked(True)
        self.wait_for(self.entered.is_set);self.offer(50)
        try:
            self.wait_for(second_entered.is_set, timeout=2)
            self.offer(80)
            self.window.sample_now(automatic=True)
            self.assertEqual(self.seen, [20, 50])
            self.assertEqual(self.window.worker.capture.stats()['pending'], 1)
            self.window.reset_run()
        finally:
            self.release.set()
        self.wait_for(lambda: not self.window.busy)
        self.assertFalse(self.window.operator_observations)
        self.assertIsNone(self.window.observation)

    def test_old_failure_does_not_finish_new_reader_or_replace_its_hud(self):
        window = self.window
        window.show_compact();window.compact_window.open_inventory()
        chip = window.compact_window.inventory_popup.resources.chips['life']
        current_entered = threading.Event();current_release = threading.Event()
        self.addCleanup(current_release.set)
        def old_read(image, *, on_hud, **kwargs):
            self.entered.set();self.release.wait(8)
            on_hud({'life': {'value': 2}})
            raise ValueError('older page failed')
        def new_read(image, *, on_hud, **kwargs):
            on_hud({'life': {'value': 8}});current_entered.set();current_release.wait(8)
            return {'page': 'operator', 'nodes': [], 'run': {'resources': {'life': {'value': 8}}}}
        window.worker.reader.read = old_read;window.worker.secondary_reader.read = new_read
        self.offer(20);window.auto.setChecked(True);self.wait_for(self.entered.is_set)
        self.offer(80)
        try:
            self.wait_for(current_entered.is_set, timeout=2)
            self.wait_for(lambda: chip.accessibleName() == '目标生命 8')
            with patch.object(window, 'show_error', wraps=window.show_error) as error:
                self.release.set()
                self.wait_for(lambda: error.call_count == 1)
                self.assertTrue(window.busy)
                self.assertFalse(window.sample_button.isEnabled())
                self.assertEqual(chip.accessibleName(), '目标生命 8')
        finally:
            self.release.set();current_release.set()
        self.wait_for(lambda: not window.busy)
        self.assertEqual(window.run.state['resources']['life']['value'], 8)

    def test_pause_and_mode_change_discard_both_inflight_results(self):
        second_entered = threading.Event()
        def read(image, **kwargs):
            level = int(image[0, 0, 0])
            (self.entered if level == 20 else second_entered).set();self.release.wait(8)
            return {'page': 'operator', 'nodes': [],
                    'operator': {'id': 'kaltsit', 'scope': 'account', 'fields': {'level': level}}}
        self.window.worker.reader.read = self.window.worker.secondary_reader.read = read
        self.offer(20);self.window.auto.setChecked(True);self.wait_for(self.entered.is_set)
        self.offer(50)
        try:
            self.wait_for(second_entered.is_set, timeout=2)
            self.window.auto.setChecked(False)
            self.window.change_recognition_mode()
        finally:self.release.set()
        self.wait_for(lambda: not self.window.busy)
        self.assertFalse(self.window.operator_observations)
        self.assertEqual(self.window.worker.capture.stats()['pending'], 0)
        self.window.auto.setChecked(True);self.offer(80)
        self.wait_for(lambda: bool(self.window.operator_observations) and not self.window.busy)
        self.assertEqual(self.window.operator_observations['kaltsit']['fields']['level'], 80)

    def test_close_during_two_reads_returns_and_does_not_apply_late_results(self):
        second_entered = threading.Event();finished = []
        def read(image, **kwargs):
            level = int(image[0, 0, 0])
            (self.entered if level == 20 else second_entered).set();self.release.wait(8)
            finished.append(level)
            return {'page': 'operator', 'nodes': [],
                    'operator': {'id': 'kaltsit', 'scope': 'account', 'fields': {'level': level}}}
        self.window.worker.reader.read = self.window.worker.secondary_reader.read = read
        self.offer(20);self.window.auto.setChecked(True);self.wait_for(self.entered.is_set)
        self.offer(50)
        try:
            self.wait_for(second_entered.is_set, timeout=2)
            self.window.close()
            self.assertTrue(self.window.closing)
        finally:self.release.set()
        self.wait_for(lambda: len(finished) == 2)
        self.qt.processEvents()
        self.assertFalse(self.window.operator_observations)
        self.assertIsNone(self.window.observation)

    def test_current_hud_paints_while_worker_busy_and_failure_restores_committed_read(self):
        window = self.window
        window.show_compact()
        window.compact_window.open_inventory()
        chip = window.compact_window.inventory_popup.resources.chips['life']
        original = chip.accessibleName()
        before = dict(window.run.state['resources'])

        def read(image, *, on_hud, **options):
            on_hud({'life': {'value': 0, 'capacity': 8}})
            self.release.wait(8)
            raise ValueError('test incomplete observation')

        window.worker.reader.read = read
        self.offer(20)
        with patch.object(window, 'show_error'):
            window.sample_now()
            try:
                self.wait_for(lambda: chip.accessibleName() == '目标生命 0/8')
                self.assertTrue(window.busy)
                self.assertEqual(window.run.state['resources'], before)
            finally:
                self.release.set()
            self.wait_for(lambda: not window.busy)
        self.assertEqual(chip.accessibleName(), original)
        self.assertEqual(window.run.state['resources'], before)

    def test_exact_inventory_return_shows_confirmed_titles_before_reader_finishes(self):
        from rouge.core import vision_protocol as v
        window = self.window
        window.show_compact()
        window.compact_window.open_inventory()
        panel = window.compact_window.inventory_popup.panel
        worker = window.worker
        cards = [{'title': name, 'confirmed': ok} for name, ok in (
            ('薄行囊', True), ('竞技场贵宾券', False), ('薄行囊', True))]

        def read(image, **options):
            self.seen.append(int(image[0, 0, 0]))
            if len(self.seen) == 1:
                return {'page': 'run_relics', 'nodes': [], 'run': {
                    'page': 'run_map', 'relics': {'cards': cards, 'ids': [], 'icons': []}}}
            if len(self.seen) == 2:
                return {'page': 'run_relics', 'nodes': [], 'run': {
                    'page': 'run_map', 'relics': {'cards': [
                        {'title': '竞技场贵宾券', 'confirmed': True}], 'ids': [], 'icons': []}}}
            if len(self.seen) == 4:
                self.entered.set()
                self.release.wait(8)
                options['on_held_names'](('薄行囊',))
            return {'page': 'unknown', 'nodes': []}

        worker.reader.read = read
        for seq, level in enumerate((20, 50, 80), 1):
            self.offer(level)
            window.auto.setChecked(True)
            self.wait_for(lambda: len(self.seen) == seq and not window.busy)
        self.assertFalse(panel.current_names.isVisible())
        self.offer(20)
        try:
            self.wait_for(self.entered.is_set)
            self.wait_for(panel.current_names.isVisible, timeout=2)
            self.assertEqual({row['name'] for row in panel.rows.values()}, {'薄行囊'})
        finally:
            self.release.set()
        self.wait_for(lambda: not window.busy)
        partials = [m for m in self.messages if isinstance(m, v.Partial) and m.kind == 'names']
        self.assertEqual([(m.seq, tuple(m.value)) for m in partials], [(4, ('薄行囊',))])

    def test_settling_inventory_cannot_transfer_names_to_replacement_frame(self):
        from rouge.core import vision_protocol as v
        from rouge.vision.worker import HeldPage
        window = self.window
        window.show_compact()
        window.compact_window.open_inventory()
        worker = window.worker
        buffer = worker.capture.buffer
        buffer.settle_seconds = 60
        self.offer(20)
        window.auto.setChecked(True)
        window.vision.sync()
        current = buffer.latest()
        marker = (worker.sample_epoch, current['generation'], worker.run_id)
        worker.held_pages = (HeldPage(marker, current, ('薄行囊',)),)
        take = buffer.take

        def replace(**kwargs):
            self.offer(50)
            return take(**kwargs)

        with patch.object(buffer, 'take', side_effect=replace) as taking:
            worker.prepare_settling_page()
            taking.assert_called_once()
        self.assertFalse(worker.busy)
        self.assertFalse(any(isinstance(m, v.Partial) for m in self.messages))
        self.assertEqual(buffer.latest()['seq'], current['seq'] + 1)

    def test_inventory_replacement_reads_new_pixels_when_settling_did_not_match(self):
        from rouge.vision.page_detection import SettlingDetection
        w = self.window
        w.show_compact()
        w.compact_window.open_inventory()
        panel = w.compact_window.inventory_popup.panel
        worker = w.worker
        worker.settling_detection = SettlingDetection()
        self.addCleanup(worker.settling_detection.close)
        worker.reader._discovery_ocr = Mock()
        frame = np.full((360, 640, 3), 68, np.uint8)
        worker.capture.buffer.offer(frame, time.time())
        with patch('rouge.vision.held_grid.read_grid', return_value=[object()]) as grid, \
                patch('rouge.vision.held_title_preview.preview_names', return_value=('薄行囊',)):
            try:
                w.sample_now()
                self.wait_for(self.entered.is_set)
                grid.assert_called_once()
                self.assertEqual(int(grid.call_args.args[0][150, 200, 0]), 68)
                self.wait_for(panel.current_names.isVisible)
                self.assertIn('薄行囊', panel.current_names.text())
            finally:
                self.release.set()
            self.wait_for(lambda: not w.busy)

    def test_confirmed_card_names_visible_before_completion_then_withdrawn_on_failure(self):
        from copy import deepcopy
        window = self.window
        window.show_compact()
        window.compact_window.open_inventory()
        panel = window.compact_window.inventory_popup.panel
        state = deepcopy(window.run.state)
        self.qt.processEvents()
        grid_top = panel.splitter.geometry().top()

        def read(image, *, on_held_names, **options):
            on_held_names(('薄行囊',))
            on_held_names(('竞技场贵宾券',))
            self.release.wait(8)
            raise ValueError('incomplete inventory')

        window.worker.reader.read = read
        self.offer(20)
        with patch.object(window, 'show_error'):
            window.sample_now()
            try:
                self.wait_for(lambda: panel.current_names.isVisible()
                              and '竞技场贵宾券' in panel.current_names.text())
                self.qt.processEvents()
                self.assertEqual(panel.splitter.geometry().top(), grid_top)
                self.assertGreater(panel.current_names.geometry().top(), grid_top)
                self.assertIn('薄行囊、竞技场贵宾券', panel.current_names.text())
                self.assertEqual({row['name'] for row in panel.rows.values()}, {'薄行囊', '竞技场贵宾券'})
                panel.entries.setCurrentRow(0)
                self.assertTrue(panel.detail.toPlainText())
                panel.search.setText('竞技场')
                self.assertEqual([row['name'] for row in panel.rows.values()], ['竞技场贵宾券'])
                self.assertTrue(window.busy)
                self.assertEqual(window.run.state, state)
                job = window.held_names_job
                marker = window.sample_jobs[job]['marker']
                for stale_job, stale_marker, at in (
                    (job + 1, marker, time.time()),
                    (job, (marker[0], marker[1], 'another run'), time.time()),
                    (job, marker, window.run.state['started_at'] - 1),
                ):
                    window.show_held_names((stale_job, stale_marker, at, 1, ('旧页',)))
                self.assertNotIn('旧页', panel.current_names.text())
            finally:
                self.release.set()
            self.wait_for(lambda: not window.busy)
        self.assertFalse(panel.current_names.isVisible())
        self.wait_for(lambda: not panel.rows)
        self.assertEqual(panel.search.text(), '竞技场')
        self.assertEqual(window.run.state, state)

    def test_hud_rejects_old_sources_and_excludes_a_historical_floor(self):
        window = self.window
        window.show_compact()
        bar = window.compact_window
        bar.open_map()
        panel = bar.map_popup.panel
        self.qt.processEvents()
        self.assertIn(panel.resources, bar.visible_current_resource_strips())
        with patch.object(panel.view, 'graph', {'zone_id': 'old'}), patch.object(panel.view, 'historical', True):
            self.assertNotIn(panel.resources, bar.visible_current_resource_strips())
        window.busy = True
        epoch, generation, run_id = window.sample_epoch, window.worker.capture.stats()['generation'], window.run.state['id']
        at = time.time()
        window.last_sample_at, window.last_sample_seq = at, 4
        with patch.object(bar, 'update_current_hud') as show:
            for marker, stamp, seq in [
                ((epoch+1, generation, run_id), at+1, 5),
                ((epoch, generation+1, run_id), at+1, 5),
                ((epoch, generation, 'other-run'), at+1, 5),
                ((epoch, generation, run_id), at, 3),
            ]:
                window.show_sample_hud((marker, stamp, seq, {'shield': {'value': 1}}))
            show.assert_not_called()

    def test_busy_gold_preserves_other_partial_fields_through_refresh_and_older_commit(self):
        from rouge.vision.busy_gold import GoldReference
        window = self.window
        window.show_compact()
        bar = window.compact_window
        bar.open_inventory()
        chips = bar.inventory_popup.resources.chips
        probe = window.worker.busy_gold
        marker = probe.current_marker()
        ref = GoldReference(marker, {'seq': 1, 'target': window.worker.capture.target, 'client_rect': [0, 0, 360, 200],
                                    'image': np.zeros((200, 360, 3), np.uint8)}, {}, Mock())
        at = time.time()
        window.busy = True
        with patch.object(window.auto, 'isChecked', return_value=True):
            window.vision.sync()
            probe.accept_reference(ref)
            window.show_sample_hud((marker, at, 1, {'life': {'value': 6}, 'gold': {'value': 20}}))
            probe.accept_result((ref, at, 2, {'value': 22}))
            bar.refresh()
            self.assertEqual(chips['life'].accessibleName(), '目标生命 6')
            self.assertEqual(chips['gold'].accessibleName(), '源石锭 22')
            window.run.state['resources']['gold'] = {'value': 20, 'captured_at': at}
            probe.complete(marker, 1, map_read=True)
            window.restore_committed_hud()
            bar.refresh()
            self.assertEqual(chips['gold'].accessibleName(), '源石锭 22')
            probe.complete(marker, 2, map_read=False)
            self.assertEqual(chips['gold'].accessibleName(), '源石锭 20')

    def test_overlay_reference_keeps_pointer_bounds_from_its_recognized_frame(self):
        self.release.set();image=np.full((120,180,3),60,dtype=np.uint8)
        self.window.worker.reader.read=lambda *a,**k:{'page':'exploration','nodes':[],'map':{'status':'matched','zone_id':'z','nodes':[]}}
        self.window.worker.capture.buffer.offer(image,time.time(),pointer_bounds=[20,30,50,80])
        self.window.auto.setChecked(True)
        self.wait_for(lambda:not self.window.busy and self.window.map_overlay_reference is not None)
        self.assertEqual(self.window.worker.reference['pointer_bounds'],(20,30,50,80))

    def test_reset_discards_queued_and_inflight_results(self):
        self.offer(20);self.window.auto.setChecked(True)
        self.wait_for(self.entered.is_set)
        self.offer(50);self.window.reset_run();self.release.set()
        self.wait_for(lambda:not self.window.busy)
        self.assertFalse(self.window.operator_observations)
        self.assertIsNone(self.window.observation)
        self.assertEqual(self.window.worker.capture.stats()['pending'],0)
        self.offer(80)
        self.wait_for(lambda:bool(self.window.operator_observations))
        self.assertEqual(self.seen,[20,80])

    def test_pause_discards_late_result_and_resume_reads_new_frames(self):
        self.offer(20);self.window.auto.setChecked(True)
        self.wait_for(self.entered.is_set)
        self.window.auto.setChecked(False);self.release.set()
        self.wait_for(lambda:not self.window.busy)
        self.assertFalse(self.window.operator_observations)
        self.window.auto.setChecked(True);self.offer(80)
        self.wait_for(lambda:bool(self.window.operator_observations))
        self.assertEqual(self.window.operator_observations['kaltsit']['fields']['level'],80)

    def test_late_observation_cannot_replace_newer_fields(self):
        stamp=time.time();image=np.full((20,20,3),50,dtype=np.uint8)
        def obs(level,at):return {'page':'operator','nodes':[],'captured_at':at,
            'operator':{'id':'kaltsit','fields':{'level':level},'scope':'account'}}
        self.window.sample_received((image,obs(80,stamp)))
        self.window.sample_received((image,obs(20,stamp-1)))
        self.assertEqual(self.window.operator_observations['kaltsit']['fields']['level'],80)
        self.assertEqual(self.window.observation['captured_at'],stamp)

    def test_changing_recognition_mode_rechecks_same_static_page(self):
        self.release.set();self.window.worker.visual_reader=self.window.worker.reader
        self.window.recognition_mode.setCurrentIndex(1)
        self.offer(50);self.window.auto.setChecked(True)
        self.wait_for(lambda:not self.window.busy and len(self.seen)==1)
        self.window.recognition_mode.setCurrentIndex(0)
        self.offer(50)
        self.wait_for(lambda:not self.window.busy and len(self.seen)==2)

    def test_manual_failure_keeps_automatic_capture_paused(self):
        self.window.worker.capture.set_collecting(False)
        with patch('rouge.vision.capture.win32gui.IsIconic',return_value=True):
            self.window.sample_now()
        self.assertFalse(self.window.auto.isChecked())
        self.assertFalse(self.window.worker.capture.stats()['collecting'])

    def test_reader_failure_reports_once_and_next_frame_still_runs(self):
        self.release.set();original=self.window.worker.reader.read;attempts=[];errors=[]
        failed=self.window.sample_failed
        self.window.sample_failed=lambda event:(errors.append(event),failed(event))
        def unreliable(image,**kwargs):
            attempts.append(int(image[0,0,0]))
            if len(attempts)==1:raise RuntimeError('temporary recognition failure')
            return original(image,**kwargs)
        self.window.worker.reader.read=unreliable
        self.offer(50);self.window.auto.setChecked(True)
        self.wait_for(lambda:len(errors)==1 and not self.window.busy)
        self.assertEqual(attempts,[50])
        self.assertIn('temporary recognition failure',errors[0][2])
        self.assertFalse(self.window.operator_observations)
        self.assertTrue(self.window.sample_button.isEnabled())
        self.offer(80)
        self.wait_for(lambda:bool(self.window.operator_observations) and not self.window.busy)
        self.assertEqual(attempts,[50,80])
        self.assertEqual(self.window.operator_observations['kaltsit']['fields']['level'],80)
        self.assertEqual(self.window.observation['_sampling']['recognition_attempts'],1)

    def test_manual_wait_for_first_frame_keeps_fifo_when_auto_resumes(self):
        self.window.sample_now()
        self.assertTrue(self.window.busy)
        self.offer(20);self.offer(80)
        self.window.auto.setChecked(True)
        self.wait_for(self.entered.is_set);self.release.set()
        self.wait_for(lambda:len(self.seen)==2 and not self.window.busy)
        self.assertEqual(self.seen,[20,80])

    def test_late_run_settings_cannot_overwrite_newer_evidence(self):
        at=time.time()
        self.assertTrue(self.window.run.apply({'config':{'difficulty':{'value':10,'source':'test'}}},at+2))
        history=list(self.window.run.state['history'])
        self.assertFalse(self.window.run.apply({'config':{'difficulty':{'value':3,'source':'old'}}},at+1))
        self.assertEqual(self.window.run.state['config']['difficulty']['value'],10)
        self.assertEqual(self.window.run.state['history'],history)


if __name__=='__main__':unittest.main()
