"""Bounded, chronological candidates between fast capture and slow recognition.

Selection only uses a small whole-frame thumbnail. It does not assume a screen
layout, run OCR, or reject a short-lived page because it looks less sharp. Raw
images retained by the buffer (including the manual latest-frame fallback) share
one byte/count budget. Returned images are caller-owned copies, outside it.
"""
from collections import deque
import threading
import time

import cv2
import numpy as np


class FrameBuffer:
    def __init__(self, max_bytes=96 * 1024 * 1024, max_frames=16,
                 settle_seconds=.12, *, prioritize_scene_changes=False):
        if ((byte_limit := int(max_bytes)) <= 0 or (frame_limit := int(max_frames)) <= 0
                or settle_seconds < 0):
            raise ValueError('Frame buffer limits must be positive.')
        self.max_bytes = byte_limit
        self.max_frames = frame_limit
        self.settle_seconds = float(settle_seconds)
        self.prioritize_scene_changes = prioritize_scene_changes
        self._lock = threading.Lock()
        self._pending = deque()
        self._latest = None
        self._reference = None
        self._seq = 0
        self._generation = 0
        self._last_taken_seq = 0
        self._last_taken_view = None
        self._dispatch_ready_at = 0.
        self._last_time = float('-inf')
        self._counts = self._new_counts()

    @staticmethod
    def _new_counts():
        return dict(received=0, selected=0, deduplicated=0, overflow=0,
                    overflow_duplicates=0, overflow_low_novelty=0,
                    oversized=0, invalid=0,
                    out_of_order=0, taken=0, manual_repeats=0)

    @staticmethod
    def _thumbnail(image):
        height, width = image.shape[:2]
        factor = min(1., 640. / max(height, width))
        thumb = cv2.resize(image, (max(1, round(width * factor)),
                                   max(1, round(height * factor))),
                           interpolation=cv2.INTER_AREA)
        if thumb.ndim == 2:
            thumb = thumb[:, :, None]
        height, width = thumb.shape[:2]
        padded = cv2.copyMakeBorder(thumb, 0, -height % 8, 0, -width % 8,
                                    cv2.BORDER_CONSTANT, value=0)
        summary = cv2.resize(padded.astype(np.float32),
                             (padded.shape[1] // 8, padded.shape[0] // 8),
                             interpolation=cv2.INTER_AREA)
        return thumb, summary

    @staticmethod
    def _quality(frame):
        if 'quality' not in frame:
            thumb = frame['thumb']
            gray = (cv2.cvtColor(thumb, cv2.COLOR_BGR2GRAY)
                    if thumb.shape[2] == 3 else thumb[:, :, 0])
            frame['quality'] = float(cv2.Laplacian(gray, cv2.CV_32F).var())
        return frame['quality']

    @staticmethod
    def _similar(left, right):
        if left['key'] != right['key']:
            return False
        a, b = left['thumb'], right['thumb']
        # A cheap necessary condition for the exact local difference below.
        # Mean(abs(A-B)) >= abs(mean(A)-mean(B)); rejecting here cannot discard
        # a pair that the full verifier would regard as near-identical.
        if float(np.max(np.abs(left['summary'] - right['summary']))) > 2.5:
            return False
        if np.array_equal(a, b):
            return True
        # Local blocks retain small labels that would vanish in a global mean.
        difference = cv2.absdiff(a, b)
        if difference.ndim == 3:
            difference = cv2.max(cv2.max(difference[:, :, 0], difference[:, :, 1]),
                                 difference[:, :, 2])
        if float(difference.mean()) > 1.2:
            return False
        height, width = difference.shape
        padded = np.pad(difference, ((0, -height % 8), (0, -width % 8)))
        blocks = padded.reshape(padded.shape[0] // 8, 8,
                                padded.shape[1] // 8, 8).mean(axis=(1, 3))
        return float(blocks.max(initial=0)) <= 2.5

    @staticmethod
    def _export(frame, *, copy_pixels):
        return dict(image=frame['image'].copy() if copy_pixels else frame['image'], captured_at=frame['captured_at'],
                    client_rect=(list(frame['client_rect'])
                                 if frame['client_rect'] is not None else None),
                    target=dict(frame['target']), seq=frame['seq'],
                    generation=frame['generation'],pointer_bounds=frame['pointer_bounds'])

    def _retained(self):
        count = len(self._pending)
        size = sum(frame['image'].nbytes for frame in self._pending)
        # Every offer owns its pixels. Only the queue tail can also be latest.
        if self._latest is not None and (not count or self._pending[-1] is not self._latest):
            count += 1
            size += self._latest['image'].nbytes
        return count, size

    def _trim(self):
        count, size = self._retained()
        while self._pending and (count > self.max_frames or size > self.max_bytes):
            duplicate_index = None
            # Keep the latest occurrence of a repeated page. Its sequence stays
            # in its original position, so surviving pages remain chronological.
            frames = list(self._pending)
            for index in range(len(frames)-1):
                candidate = frames[index]
                # Surviving thumbnails are immutable. A replacement always has
                # a newer sequence, so only new arrivals need comparison.
                checked = candidate.get('distinct_through', candidate['seq'])
                for j in range(len(frames)-1, index, -1):
                    other = frames[j]
                    if other['seq'] <= checked:
                        break
                    if self._similar(candidate, other):
                        duplicate_index = index
                        break
                if duplicate_index is not None:
                    break
                candidate['distinct_through'] = frames[-1]['seq']
            if duplicate_index is not None:
                drop_index = duplicate_index
                self._counts['overflow_duplicates'] += 1
            else:
                # Under sustained animation, preserve boundaries between
                # different pages instead of repeatedly throwing away the
                # earliest short page. This is an overload preference, never a
                # hard filter: small text changes are still ordinary candidates.
                neighbours = frames if frames[-1] is self._latest else [*frames, self._latest]
                choices = []
                previous_distance = 0.
                for index, (left, right) in enumerate(zip(neighbours, neighbours[1:])):
                    # The final (latest) frame is never an eviction candidate.
                    distance = self._distance(left, right)
                    choices.append((max(previous_distance, distance), index))
                    previous_distance = distance
                choice = min(choices) if choices else None
                if choice is not None and choice[0] <= .04:
                    drop_index = choice[1]
                    self._counts['overflow_low_novelty'] += 1
                else:
                    drop_index = 0
            # All eviction choices precede the latest frame, which fits alone.
            size -= frames[drop_index]['image'].nbytes
            count -= 1
            del self._pending[drop_index]
            self._counts['overflow'] += 1
            if not self._pending and self._latest['seq'] > self._last_taken_seq:
                # A one-frame budget may evict a sharper earlier representative
                # in favour of latest. Keep that latest available automatically.
                self._pending.append(self._latest)

    @staticmethod
    def _novelty(frame):
        if 'novelty' not in frame:
            thumb = frame['thumb']
            height, width = thumb.shape[:2]
            scale = min(1., 96. / max(height, width))
            frame['novelty'] = cv2.resize(thumb, (max(1, round(width * scale)),
                                                  max(1, round(height * scale))),
                                          interpolation=cv2.INTER_AREA)
        return frame['novelty']

    @classmethod
    def _distance(cls, left, right):
        if left['key'] != right['key']:
            return 1.
        return float(cv2.absdiff(cls._novelty(left), cls._novelty(right)).mean()) / 255.

    @classmethod
    def closest_scene(cls, current, candidates):
        """Select a similar in-flight scene for scheduling, never for result reuse."""
        distance, job_id = min(((cls._distance(current, scene), job_id)
                                for job_id, scene in candidates), default=(1., None))
        return job_id if distance <= .04 else None

    def offer(self, image, captured_at, client_rect=None, target=None,*,pointer_bounds=None, source_bgra=False):
        """Offer BGR pixels or a native BGRA mapping; even rejected offers consume a unique seq.

        Near-identical consecutive observations share a recognition candidate.
        The sharper representative is retained; the exact latest observation is
        independently available for an explicit manual sample.
        """
        arrived = time.monotonic()
        with self._lock:
            self._seq += 1
            seq = self._seq
            self._counts['received'] += 1
            if (not isinstance(image, np.ndarray) or image.dtype != np.uint8 or image.size == 0
                    or not (image.ndim == 2 and not source_bgra
                            or image.ndim == 3 and image.shape[2] == (4 if source_bgra else 3))):
                self._counts['invalid'] += 1
                return seq
            stored_bytes = image.shape[0] * image.shape[1] * 3 if source_bgra else image.nbytes
            if stored_bytes > self.max_bytes:
                self._counts['oversized'] += 1
                return seq
            # Both paths produce one owned snapshot. OpenCV packs the BGRA mapping
            # directly into final BGR storage, including mappings with row padding.
            image = cv2.cvtColor(image, cv2.COLOR_BGRA2BGR) if source_bgra else image.copy()
            if image.max() <= 4:
                self._counts['invalid'] += 1
                return seq
            timestamp = float(captured_at)
            if not np.isfinite(timestamp):
                self._counts['invalid'] += 1
                return seq
            if timestamp < self._last_time:
                self._counts['out_of_order'] += 1
                return seq
            self._last_time = timestamp
            thumb, summary = self._thumbnail(image)
            identity = dict(target or {})
            rect = tuple(client_rect) if client_rect is not None else None
            frame = dict(image=image, captured_at=timestamp,
                         pointer_bounds=tuple(pointer_bounds)if pointer_bounds is not None else None,
                         client_rect=rect, target=identity, seq=seq,
                         generation=self._generation,
                         key=(image.shape, rect, identity.get('hwnd'), identity.get('pid')),
                         thumb=thumb, summary=summary,
                         ready_at=time.monotonic() + self.settle_seconds,
                         quiet_at=arrived + max(.14, self.settle_seconds))
            self._latest = frame
            if self._reference is not None and self._similar(self._reference, frame):
                frame['scene_span'] = self._reference['scene_span']
                self._counts['deduplicated'] += 1
                if self._pending:
                    previous = self._pending[-1]
                    if ((previous['thumb'] is self._reference['thumb'] or self._similar(previous, frame))
                            and self._quality(frame) >= self._quality(previous) * .98):
                        frame['ready_at'] = previous['ready_at']
                        self._pending[-1] = frame
                # The reference thumbnail stays fixed so a series of tiny
                # changes can accumulate into a meaningful new candidate.
            else:
                if self._reference is not None:
                    self._reference['scene_span'][1] = arrived
                frame['scene_span'] = [arrived, None]
                self._pending.append(frame)
                self._reference = dict(key=frame['key'], thumb=thumb, summary=summary,
                                       scene_span=frame['scene_span'])
                self._counts['selected'] += 1
            self._trim()
            return seq

    def _settling(self):
        return len(self._pending) == 1 and time.monotonic() < self._pending[0]['ready_at']

    def take(self, force=False, *, prefer_latest=False, after_seq=None, scene_change_only=False, regional_changes=False,
             ready_candidate=None):
        """Take one candidate; current-first removes only that candidate, never the rest.

        With no pending candidate, force returns the latest observation. Normal
        polling does not repeatedly re-recognize an unchanged static page.
        after_seq leaves older candidates queued for the historical reader.
        scene_change_only takes only a new, visibly different latest candidate.
        regional_changes exports a comparison thumbnail and includes a changed
        region of a 4-by-4 grid when checking a reserved candidate.
        """
        prefer_latest = prefer_latest or scene_change_only
        with self._lock:
            if ready_candidate is not None:
                if not self._pending or ready_candidate != (self._generation, self._pending[-1]['seq']):
                    return None
                # Only this verified candidate may skip settling. Older queued
                # pages keep their positions, and scene/sequence limits still apply.
                prefer_latest = force = True
            self._dispatch_ready_at = 0.
            if self._pending:
                if after_seq is not None and self._pending[-1 if prefer_latest else 0]['seq'] <= after_seq:
                    return None
                if scene_change_only:
                    newest = self._pending[-1]
                    if newest['seq'] <= self._last_taken_seq or self._last_taken_view is None:
                        return None
                    if self._distance(self._last_taken_view, newest) <= .04:
                        if not regional_changes:
                            return None
                        delta = cv2.absdiff(self._last_taken_view['novelty'], self._novelty(newest))
                        regions = cv2.resize(delta, (4, 4), interpolation=cv2.INTER_AREA)
                        if regions.reshape(16, -1).mean(axis=1).max() <= 255 * .04:
                            return None
                # Once a different page follows, preserve the preceding page
                # immediately, including pages visible for only one frame.
                if not force and self._settling():
                    return None
                if (self.prioritize_scene_changes and not force and prefer_latest and after_seq == self._last_taken_seq
                        and self._last_taken_view is not None and self.settle_seconds):
                    # A second reader starting on a moving frame can block a
                    # new page for a full read. Paced WGC sometimes leaves
                    # gaps longer than 120 ms during a continuous transition.
                    # Repeated representatives keep their original ready_at.
                    newest = self._pending[-1]
                    deadline = min(self._latest['quiet_at'], newest['ready_at'] + self.settle_seconds)
                    if time.monotonic() < deadline:
                        count, size = self._retained()
                        if count < self.max_frames - 1 and size + newest['image'].nbytes <= self.max_bytes:
                            change = self._distance(self._last_taken_view, newest)
                            if change <= .04 or (len(self._pending) > 1 and
                                    self._distance(self._pending[-2], newest) > change / 4):
                                self._dispatch_ready_at = deadline
                                return None
                frame = self._pending.pop() if prefer_latest else self._pending.popleft()
                self._counts['taken'] += 1
            elif force and not scene_change_only and self._latest is not None:
                if after_seq is not None and self._latest['seq'] <= after_seq:
                    return None
                frame = self._latest
                self._counts['manual_repeats'] += 1
            else:
                return None
            if frame['seq'] >= self._last_taken_seq:
                self._last_taken_seq = frame['seq']
                if self.prioritize_scene_changes:
                    self._last_taken_view = dict(key=frame['key'], novelty=self._novelty(frame))
            # An older popped frame has no retained pixel owner. The manual
            # latest-frame fallback still owns its pixels and needs a copy.
            result = self._export(frame, copy_pixels=frame is self._latest)
            result['scene_span'] = frame['scene_span']
            if regional_changes:
                result['scene'] = dict(key=frame['key'], novelty=self._novelty(frame).copy())
            return result

    def scene_settled(self, frame):
        """A short transit frame remains unsettled even after recognition returns."""
        with self._lock:
            start, end = frame['scene_span']
            return (time.monotonic() if end is None else end) >= start + self.settle_seconds

    def latest(self, *, after_seq=None, settling_only=False, pending_only=False, copy_pixels=True):
        """Peek without consuming. An idle preview yields to a ready full read."""
        with self._lock:
            if settling_only and not self._settling():
                return None
            if pending_only and not self._pending:
                return None
            frame = self._pending[-1] if pending_only else self._latest
            if frame is None or (after_seq is not None and frame['seq'] <= after_seq):
                return None
            return self._export(frame, copy_pixels=copy_pixels)

    def clear(self):
        """Invalidate a capture/run generation without reusing sequence IDs."""
        with self._lock:
            self._generation += 1
            self._pending.clear()
            self._dispatch_ready_at = 0.
            self._last_taken_view = None
            self._latest = None
            self._reference = None
            self._last_time = float('-inf')
            self._counts = self._new_counts()
            return self._generation

    def stats(self):
        with self._lock:
            count, size = self._retained()
            return dict(self._counts, pending=len(self._pending),
                        dispatch_remaining_ms=max(0., (self._dispatch_ready_at-time.monotonic())*1000),
                        settle_remaining_ms=(max(0., (self._pending[0]['ready_at']-time.monotonic())*1000)
                                             if len(self._pending)==1 else 0.),
                        retained_frames=count, bytes=size,
                        max_bytes=self.max_bytes, max_frames=self.max_frames,
                        generation=self._generation, seq=self._seq,
                        last_taken_seq=self._last_taken_seq,
                        oldest_seq=(self._pending[0]['seq'] if self._pending else None),
                        oldest_at=(self._pending[0]['captured_at'] if self._pending else None),
                        latest_at=(self._latest['captured_at'] if self._latest else None))
