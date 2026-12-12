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


def _prepare_grid(configuration, page, frame):
    from rouge.vision.held_grid import read_grid
    image, _ = prepare_frame(frame['image'], frame['client_rect'])
    return configuration, image, read_grid(image, page.provider.text_rec)


class InventoryPreparation:
    """Pair an optional early read with its own full-page job."""
    def __init__(self, text, short_rows, grid=None):
        self.text = text
        self.short_rows = short_rows
        self.grid = grid

        # Only the full-page job can produce rows. End the stream with it,
        # including when the executor closes before the job has started.
        def finish(_):
            if not short_rows.done():
                short_rows.set_result(None)

        text.add_done_callback(finish)

    def preview(self, image, discovery):
        # No rows on unsupported providers, empty pages or short-only pages.
        # Let the normal reader consume completion and propagate any errors.
        from rouge.vision.held_title_preview import preview_names
        for source in (self.grid, self.short_rows):
            if source is None:
                continue
            partial = source.result()
            if self.text.done():
                return ()
            config, pixels, rows = partial
            if (config != discovery._configuration() or pixels.dtype != image.dtype
                    or not np.array_equal(pixels, image)):
                return ()
            names = preview_names(image, rows)
            if names:
                return names
        return ()


class SettlingDetection:
    def __init__(self, *, whole_page_only=False):
        self.whole_page_only = whole_page_only
        self.worker = ThreadPoolExecutor(max_workers=1, thread_name_prefix='rouge-settling-det')
        self.future = None
        self.grid = None
        self.text_future = None
        self.short_rows = None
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
            self.grid = None
            self.short_rows = None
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
            if prepare_page:
                page = discovery.fork_for_preparation()
                configuration = discovery._configuration()
                self.text_provider = discovery.provider
                self.short_rows = Future() if inventory_visible else None
                if inventory_visible:
                    self.grid = self.worker.submit(_prepare_grid, configuration, page, frame)
            self.future = self.worker.submit(_prepare, provider, frame)
            if prepare_page:
                self.text_future = self.worker.submit(
                    _prepare_text, configuration, page, frame, self.future, self.short_rows)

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

    def take_text(self, discovery, *, preview=False):
        self.source = None
        # A previous job may finish and replace the idle reader between offer
        # and selection. Only its original owner may wait on this preparation.
        if discovery is None or discovery.provider is not self.text_provider:
            return None
        future = self.text_future
        if preview and self.short_rows is not None:
            future = InventoryPreparation(future, self.short_rows, self.grid)
        self.grid = None
        self.short_rows = None
        self.text_future = self.text_provider = None
        return future

    def replaced_grid(self, frame, discovery):
        """A replacement can recheck individual crops, never the older full page."""
        source = self.source
        if (source is None or self.grid is None or discovery is None
                or discovery.provider is not self.text_provider
                or frame['generation'] != self.generation or frame['seq'] <= self.seq
                or frame['target'] != source['target'] or frame['client_rect'] != source['client_rect']):
            return None
        grid = self.grid
        # Neither full job was handed to a reader. Stop queued work only.
        self.text_future.cancel()
        self.future.cancel()
        self.source = self.grid = self.text_future = self.future = self.text_provider = self.short_rows = None

        def previous():
            config, pixels, rows = grid.result()
            return pixels, rows if config == discovery._configuration() else []

        return previous

    def close(self):
        self.worker.shutdown(wait=False, cancel_futures=True)
        self.source = None
        self.future = None
        self.grid = None
        self.text_future = None
        self.short_rows = None
        self.text_provider = None


def _prepare_text(configuration, page, frame, detection, short_rows=None):
    image, _ = prepare_frame(frame['image'], frame['client_rect'])
    _, pixels, boxes = detection.result()
    local_detection = Future()
    local_detection.set_result((page.provider, pixels, boxes))
    def publish(pixels, rows):
        short_rows.set_result((configuration, pixels, rows))
    result = page(image, detection=local_detection, overlap_wide=short_rows is not None,
                  overlap_orientation=short_rows is None,
                  on_short_rows=publish if short_rows is not None else None)
    return configuration, page, result


def detect_boxes(provider, img, future):
    if future is not None and future.done():
        owner, prepared, result = future.result()
        if owner is provider and img.dtype == prepared.dtype and np.array_equal(img, prepared):
            return result
    return provider.auto_text_det(img)
