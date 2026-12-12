"""Prepare current-frame text boxes while the capture buffer selects a frame."""
from concurrent.futures import Future, ThreadPoolExecutor
from copy import copy

import numpy as np

from rouge.vision.viewport import prepare_frame


def detector_input(provider, image):
    img, rh, rw = provider.preprocess(image)
    return provider.maybe_add_letterbox(img, {'preprocess': {'ratio_h': rh, 'ratio_w': rw}})


def _prepare(provider, frame):
    # RapidOCR's detector sets its preprocess_op on each call. Only its native
    # session is shared with the actual reader; that session owns per-thread requests.
    isolated = copy(provider)
    isolated.text_det = copy(provider.text_det)
    image, _ = prepare_frame(frame['image'], frame['client_rect'])
    img, _ = detector_input(isolated, isolated.load_img(image))
    return provider, img, isolated.auto_text_det(img)


class SettlingDetection:
    def __init__(self, *, whole_page_only=False):
        self.whole_page_only = whole_page_only
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='rouge-settling-det')
        self.future = None
        self.text_future = None
        self.text_provider = None
        self.seq = None
        self.generation = None
        self.source = None

    def offer(self, buffer, provider, *, discovery=None, previous=None, inventory_visible=False):
        pending = self.text_future or self.future
        if pending is not None and not pending.done():
            return
        frame = buffer.latest(after_seq=self.seq, settling_only=True)
        if frame is not None:
            self.seq, self.generation = frame['seq'], frame['generation']
            self.text_future = None
            self.text_provider = None
            current = frame['image']
            # This coarse change only budgets work. An initial inventory can
            # use the settling interval even without a previous page.
            prepare_page = discovery is not None and (
                inventory_visible if previous is None else (
                    previous.shape != current.shape or
                    np.mean(previous[::16, ::16] != current[::16, ::16]) > .20
                )
            )
            self.source = None
            if self.whole_page_only and not prepare_page:
                self.future = None
                return
            self.source = frame
            self.future = self.worker.submit(_prepare, provider, frame)
            if prepare_page:
                page = discovery.fork_for_preparation()
                self.text_provider = discovery.provider
                self.text_future = self.worker.submit(
                    _prepare_text, discovery._configuration(), page, frame, self.future, inventory_visible)

    def for_frame(self, frame):
        if frame is None or frame['generation'] != self.generation:
            return None
        if frame['seq'] == self.seq:
            return self.future
        # WGC can replace the pending candidate with a newer, byte-identical
        # capture. Only the OCR work transfers, never timestamps or job IDs.
        source = self.source
        if (source is not None and frame['seq'] > self.seq
                and frame['target'] == source['target']
                and frame['client_rect'] == source['client_rect']
                and np.array_equal(frame['image'], source['image'])):
            return self.future
        return None

    def take_text(self, discovery):
        self.source = None
        # A previous job may finish and replace the idle reader between offer
        # and selection. Only its original owner may wait on this preparation.
        if discovery is None or discovery.provider is not self.text_provider:
            return None
        future = self.text_future
        self.text_future = self.text_provider = None
        return future

    def close(self):
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.source = None
        self.future = None
        self.text_future = None
        self.text_provider = None


def _prepare_text(configuration, page, frame, detection, inventory_visible=False):
    image, _ = prepare_frame(frame['image'], frame['client_rect'])
    _, pixels, boxes = detection.result()
    local_detection = Future()
    local_detection.set_result((page.provider, pixels, boxes))
    result = page(image, detection=local_detection, overlap_wide=inventory_visible,
                  overlap_orientation=not inventory_visible)
    return configuration, page, result


def detect_boxes(provider, img, future):
    if future is not None and future.done():
        owner, prepared, result = future.result()
        if owner is provider and img.dtype == prepared.dtype and np.array_equal(img, prepared):
            return result
    return provider.auto_text_det(img)
