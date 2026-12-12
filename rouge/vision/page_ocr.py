"""Region-prioritized recognition with current full-frame text detection.

Static visual controls choose the order of OCR work, never its observations.
Every current detector box remains in the result, including boxes outside the
suggested regions. Exact crop batches may reuse their recognition results.
The detector, crop transform, classifier, batch layout, confidence filtering
and coordinate conversion follow the installed RapidOCR 1.4.4 implementation.
"""
from __future__ import annotations

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from copy import copy, deepcopy
import hashlib
from importlib.metadata import PackageNotFoundError, version
import time

import numpy as np

from rouge.vision.dynamic_ocr import bounds, normalize_regions, positive_overlap
from rouge.vision.ocr_cpu_inference import FixedShapeGPU
from rouge.vision.recognition_cache import CachedOCR
from rouge.vision.recognition_priority import yield_to_current
from rouge.vision.page_detection import detector_input, detect_boxes


def frame_signature(image):
    """Bind complete-current coverage to exact input pixels and geometry."""
    if not isinstance(image, np.ndarray):
        return None
    return {'shape': list(image.shape), 'dtype': image.dtype.str,
            'sha256': hashlib.sha256(np.ascontiguousarray(image)).digest().hex()}


def _callable_identity(value):
    """Bound method wrapper objects are recreated by every attribute read."""
    if hasattr(value, '__self__') and hasattr(value, '__func__'):
        return id(value.__self__), id(value.__func__)
    return id(value)


def _batch_input(recognizer, crops):
    """Normalize one original RapidOCR batch at its shared padded width."""
    ratios = [crop.shape[1] / float(crop.shape[0]) for crop in crops]
    height, width = recognizer.rec_image_shape[1:]
    max_ratio = max(width / height, *ratios)
    tensor = np.stack([recognizer.resize_norm_img(crop, max_ratio) for crop in crops])
    return tensor.astype(np.float32, copy=False), ratios, max_ratio


class _TextRows:
    """The exact inputs and decoder widths of one original RapidOCR batch."""

    def __init__(self, recognizer, crops):
        self.tensor, self.ratios, self.maximum = _batch_input(recognizer, crops)
        self.keys = [('normalized_row', row.shape, row.dtype.str, ratio, self.maximum, row.tobytes())
                     for row, ratio in zip(self.tensor, self.ratios)]

    def recognize(self, recognizer, missing):
        inputs = self.tensor if len(missing) == len(self.keys) else self.tensor[missing]
        start = time.perf_counter()
        predictions = recognizer.session(inputs)[0]
        elapsed = time.perf_counter() - start
        values = recognizer.postprocess_op(predictions, False,
            wh_ratio_list=[self.ratios[i] for i in missing], max_wh_ratio=self.maximum)
        return values, elapsed


class _GPUCropRows:
    """Keep exact current crop bytes before FP32 normalization and batch padding."""

    def __init__(self, recognizer, crops):
        self.crops = crops
        self.ratios = [crop.shape[1] / float(crop.shape[0]) for crop in crops]
        _, height, width = recognizer.rec_image_shape
        self.maximum = max(width / height, *self.ratios)
        self.keys = [
            ('gpu_crop', crop.shape, crop.dtype.str, self.maximum, len(crops), i, crop.tobytes())
            for i, crop in enumerate(crops)
        ]

    def recognize(self, recognizer, missing):
        # Preserve the original batch size and slot. Reducing a fixed-width
        # GPU batch to one line would route that line to a different FP32
        # device. Independent blank slots require no normalization or decode.
        channels, height, _ = recognizer.rec_image_shape
        inputs = np.zeros((len(self.crops), channels, height, int(height * self.maximum)), np.float32)
        for i in missing:
            inputs[i] = recognizer.resize_norm_img(self.crops[i], self.maximum)
        started = time.perf_counter()
        predictions = recognizer.session(inputs)[0]
        elapsed = time.perf_counter() - started
        if len(missing) != len(self.crops):
            predictions = predictions[missing]
        values = recognizer.postprocess_op(predictions, False,
            wh_ratio_list=[self.ratios[i] for i in missing], max_wh_ratio=self.maximum)
        return values, elapsed


def _prepare_rows(recognizer, crops):
    if type(recognizer.session) is FixedShapeGPU:
        return _GPUCropRows(recognizer, crops)
    return _TextRows(recognizer, crops)


class PageOCR:
    """Use the original engine when its split-inference contract is unknown.

    ``regions`` is a priority hint in current image pixels. It never authorizes
    discarding exterior detections. ``force_discovery`` bypasses batch reuse;
    every ordinary call already detects the whole current frame.
    """

    def __init__(self, engine, *, cache_enabled=True, max_bytes=24*1024*1024, max_entries=64,
                 reuse_text_rows=False):
        self.engine = engine
        self.provider = engine.engine if type(engine) is CachedOCR else engine
        self.cache_enabled = cache_enabled
        self.reuse_text_rows = reuse_text_rows
        self.max_bytes = max_bytes
        self.max_entries = max_entries
        self._cache = OrderedDict()
        self._bytes = 0
        self._context = None
        self.metrics = {}
        self._current_frame = None

    def complete_frame_matches(self, image):
        """Require pixel equality too; a digest collision is not frame identity."""
        current = self._current_frame
        return (isinstance(image, np.ndarray) and current is not None
                and image.shape == current.shape and image.dtype == current.dtype
                and np.array_equal(image, current))

    def release_frame_snapshot(self):
        self._current_frame = None

    def fork_for_preparation(self):
        # Only compiled sessions and immutable cache entries are shared. Each
        # worker has its own provider settings, ordered cache and metrics.
        provider = copy(self.provider)
        provider.text_det = copy(provider.text_det)
        provider.text_cls = copy(provider.text_cls)
        provider.text_rec = copy(provider.text_rec)
        page = PageOCR(provider, cache_enabled=self.cache_enabled, max_bytes=self.max_bytes,
                       max_entries=self.max_entries, reuse_text_rows=self.reuse_text_rows)
        if self._context == self._configuration():
            page._cache = self._cache.copy()
            page._bytes = self._bytes
            page._context = page._configuration()
        return page

    def read_prepared(self, image, future, detection):
        configuration, prepared, result = future.result()
        if configuration == self._configuration() and prepared.complete_frame_matches(image):
            self._cache, self._bytes = prepared._cache, prepared._bytes
            self._context = configuration
            self.metrics = dict(prepared.metrics, settling_text_reused=True)
            self._current_frame = prepared._current_frame
            return result
        return self(image, detection=detection)

    def _supported(self):
        try:
            from rapidocr_onnxruntime import RapidOCR
            installed_version = version('rapidocr-onnxruntime')
        except (ImportError, PackageNotFoundError):
            return False
        return (type(self.provider) is RapidOCR and installed_version == '1.4.4'
                and self.provider.use_det is True and self.provider.use_rec is True
                and isinstance(self.provider.text_rec.rec_batch_num, int)
                and self.provider.text_rec.rec_batch_num > 0)

    def _configuration(self):
        p = self.provider
        r = p.text_rec
        return (id(p), id(r), _callable_identity(r.session), _callable_identity(r.postprocess_op),
                _callable_identity(r.resize_norm_img),
                int(r.rec_batch_num), tuple(r.rec_image_shape), float(p.text_score),
                bool(p.use_cls), _callable_identity(p.text_cls), float(p.max_side_len),
                float(p.min_side_len), float(p.min_height), float(p.width_height_ratio))

    def _recognize_batch(self, crops, *, force_discovery=False, prepared=None):
        if self.reuse_text_rows and self.cache_enabled:
            return self._recognize_rows(crops, force_discovery=force_discovery, prepared=prepared)
        key = tuple((a.shape, a.dtype.str, a.tobytes(order='C'))
                    for a in crops) if self.cache_enabled else None
        entry = self._cache.get(key) if self.cache_enabled else None
        if not force_discovery and entry is not None:
            self._cache.move_to_end(key)
            return deepcopy(entry[0]), 0.0, True
        r = self.provider.text_rec
        # These are precisely the original globally sorted RapidOCR batches.
        # Splitting into arbitrary page/crop groups would change padding and
        # can change confidence; retain the original maximum width and order.
        tensor, ratios, max_ratio = _batch_input(r, crops)
        started = time.perf_counter()
        predictions = r.session(tensor)[0]
        elapsed = time.perf_counter() - started
        result = r.postprocess_op(predictions, False, wh_ratio_list=ratios,
                                  max_wh_ratio=max_ratio)
        if self.cache_enabled:
            size = sum(len(pixels) for _, _, pixels in key)
            if size <= self.max_bytes:
                if entry is not None:
                    self._bytes -= entry[1]
                self._cache[key] = (deepcopy(result), size)
                self._bytes += size
                while self._bytes > self.max_bytes or len(self._cache) > self.max_entries:
                    _, old = self._cache.popitem(last=False)
                    self._bytes -= old[1]
        elif self.reuse_text_rows:
            self.metrics['inferred_text_rows']=self.metrics.get('inferred_text_rows',0)+len(crops)
            self.metrics.setdefault('reused_text_rows',0)
        return result, elapsed, False

    def _prepare_wide_batch(self, work, batches, crops, ratios, force_discovery):
        rec = self.provider.text_rec
        if not self.reuse_text_rows or not self.cache_enabled or not isinstance(rec.session, FixedShapeGPU):
            return None, None
        height, width = rec.session.shape[-2:]
        # Preparation has no region hint, so the narrow GPU batches come first.
        # A wider input runs on the CPU under the same FP32 model and padding.
        candidates = []
        for index, batch in enumerate(batches):
            batch_width = int(height * max(ratios[i] for i in batch))
            if batch_width > width:
                if index == 0:
                    return None, None
                candidates.append((len(batch) * batch_width, index))
        if not candidates:
            return None, None
        _, index = max(candidates)
        batch = batches[index]
        rows = _prepare_rows(rec, [crops[i] for i in batch])
        missing = [i for i, key in enumerate(rows.keys) if force_discovery or key not in self._cache]
        if not missing:
            return None, None
        worker = work.enter_context(ThreadPoolExecutor(max_workers=1, thread_name_prefix='rouge-wide-text'))
        return batch, (rows, missing, worker.submit(rows.recognize, rec, missing))

    def _recognize_rows(self, crops, *, force_discovery=False, prepared=None):
        """Reuse exact normalized model inputs, retaining original batch padding.

        RapidOCR's original width ordering and maximum ratio still determine
        each row's tensor and decoder length. Only uncached rows enter inference;
        current detector boxes and classifier transforms are never cached here.
        """
        r=self.provider.text_rec
        rows = prepared[0] if prepared is not None else _prepare_rows(r, crops)
        keys = rows.keys
        records=[None]*len(crops) if force_discovery else [self._cache.get(key) for key in keys]
        missing=[i for i,entry in enumerate(records) if entry is None]
        result=[deepcopy(entry[0]) if entry is not None else None for entry in records]
        elapsed=0.
        if missing:
            yield_to_current()
            # Earlier batches may have changed the LRU. Consume a prepared result
            # only for the exact original rows, in the same native batch arrangement.
            if prepared is not None and missing == prepared[1]:
                values, elapsed = prepared[2].result()
            else:
                values, elapsed = rows.recognize(r, missing)
            for i,value in zip(missing,values):
                result[i]=value
                key=keys[i];size=len(key[-1])
                if size<=self.max_bytes:
                    old=self._cache.pop(key,None)
                    if old is not None:self._bytes-=old[1]
                    self._cache[key]=(deepcopy(value),size);self._bytes+=size
        for key,entry in zip(keys,records):
            if entry is not None:self._cache.move_to_end(key)
        while self._bytes>self.max_bytes or len(self._cache)>self.max_entries:
            _,old=self._cache.popitem(last=False);self._bytes-=old[1]
        self.metrics['inferred_text_rows']=self.metrics.get('inferred_text_rows',0)+len(missing)
        self.metrics['reused_text_rows']=self.metrics.get('reused_text_rows',0)+len(crops)-len(missing)
        return result,elapsed,not missing

    def __call__(self, image, *, regions=None, force_discovery=False, detection=None,
                 overlap_wide=False, overlap_orientation=False, on_short_rows=None, **kwargs):
        yield_to_current()
        self._current_frame = None
        if kwargs or not self._supported():
            self._cache.clear()
            self._bytes = 0
            self._context = None
            self.metrics = {'mode': 'full_discovery', 'full_frame_input': True,
                            'coverage_verified': False, 'full_detection': None,
                            'full_text_coverage': None, 'complete_current_texts': None,
                            'fallback_reason': 'unsupported_arguments' if kwargs else 'unsupported_provider'}
            engine = self.provider if force_discovery else self.engine
            return engine(image, **kwargs)
        # Detection and recognition share one immutable current-frame snapshot.
        # A caller changing its input during inference must not seed another
        # strategy with that frame's text under different pixels.
        current = image.copy() if isinstance(image, np.ndarray) else image
        signature = frame_signature(current)
        p = self.provider
        context = self._configuration()
        if context != self._context:
            self._cache.clear()
            self._bytes = 0
            self._context = context
        self.metrics = {'mode': 'page_detected_batches', 'full_frame_input': True,
                        'coverage_verified': True, 'full_detection': True,
                        'full_text_coverage': True, 'complete_current_texts': True, 'fallback_reason': None,
                        'detected_boxes': 0, 'page_boxes': 0, 'guard_boxes': 0,
                        'recognized_batches': 0, 'reused_batches': 0,
                        'recognized_boxes': 0, 'page_first_batches': 0,
                        'frame_signature': signature}
        img = p.load_img(current)
        raw_h, raw_w = img.shape[:2]
        self.metrics['raw_frame_size'] = [raw_w, raw_h]
        domain = normalize_regions(regions, (raw_h, raw_w))
        img, operations = detector_input(p, img)
        boxes, det_elapsed = detect_boxes(p, img, detection)
        if boxes is None:
            self._current_frame = current if isinstance(current, np.ndarray) else None
            return None, None
        crops = p.get_crop_img_list(img, boxes)
        cls_result, cls_elapsed = None, 0.0
        # A 180-degree correction preserves aspect ratio. When both models use
        # the same small batches, the next direction check can run on the CPU
        # while the GPU transcribes the rows already oriented.
        stream = False
        if overlap_orientation and not overlap_wide and not domain and p.use_cls:
            from rapidocr_onnxruntime.ch_ppocr_cls.text_cls import TextClassifier
            from rouge.vision.ocr_cpu_inference import FixedShapeGPU
            stream = (type(p.text_cls) is TextClassifier and isinstance(p.text_rec.session, FixedShapeGPU)
                      and p.text_cls.cls_batch_num == p.text_rec.rec_batch_num <= 6)
        if p.use_cls and not stream:
            crops, cls_result, cls_elapsed = p.text_cls(crops)
        origin = p._get_origin_points(boxes, operations, raw_h, raw_w)
        inside = [False] * len(origin)
        if domain:
            for index, box in enumerate(origin):
                box_bounds = bounds(box)
                inside[index] = any(positive_overlap(box_bounds, area) for area in domain)
        ratios = [a.shape[1] / float(a.shape[0]) for a in crops]
        indices = np.argsort(np.array(ratios))
        batch_size = p.text_rec.rec_batch_num
        # Prioritize whole original batches without changing their padding or row order.
        page_batches, other_batches = [], []
        for start in range(0, len(crops), batch_size):
            batch = indices[start:start+batch_size]
            if any(inside[i] for i in batch):
                page_batches.append(batch)
            else:
                other_batches.append(batch)
        self.metrics['page_first_batches'] = len(page_batches)
        rec_result = [('', 0.0)] * len(crops)
        rec_elapsed = 0.0
        batches = [*page_batches, *other_batches]
        # A short control or title may share its last batch with longer rows.
        # Keep the original padding and decoder lengths, even for the preview.
        last_short = None
        if on_short_rows is not None:
            last_short = next((b for b in reversed(batches) if any(ratios[i] <= 5.5 for i in b)), None)
        with ExitStack() as work:
            if stream:
                worker = work.enter_context(ThreadPoolExecutor(max_workers=1, thread_name_prefix='rouge-page-direction'))
                directions = worker.map(p.text_cls, ([crops[i] for i in batch] for batch in batches))
                cls_result = [None] * len(crops)
            early, prepared = (self._prepare_wide_batch(work, batches, crops, ratios, force_discovery)
                               if overlap_wide else (None, None))
            for batch in batches:
                if stream:
                    group, labels, duration = next(directions)
                    cls_elapsed += duration
                    for index, label in zip(batch, labels):
                        cls_result[index] = label
                else:
                    group = [crops[i] for i in batch]
                result, elapsed, reused = self._recognize_batch(
                    group, force_discovery=force_discovery, prepared=prepared if batch is early else None)
                for index, value in zip(batch, result):
                    rec_result[index] = value
                rec_elapsed += elapsed
                self.metrics['reused_batches' if reused else 'recognized_batches'] += 1
                self.metrics['recognized_boxes'] += 0 if reused else len(batch)
                if batch is last_short and batch is not batches[-1]:
                    partial, _ = p.get_final_res(origin, cls_result, list(rec_result),
                                                 det_elapsed, cls_elapsed, rec_elapsed)
                    on_short_rows(current, partial or [])
        page_boxes=sum(inside)
        self.metrics.update(detected_boxes=len(crops), page_boxes=page_boxes,
                            guard_boxes=len(crops)-page_boxes, cache_bytes=self._bytes)
        result = p.get_final_res(origin, cls_result, rec_result,
                                 det_elapsed, cls_elapsed, rec_elapsed)
        self._current_frame = current if isinstance(current, np.ndarray) else None
        return result

    def read(self, image, *, regions=None, force_discovery=False, detection=None):
        return self(image, regions=regions, force_discovery=force_discovery, detection=detection)
