"""Single owner of WGC, reader scheduling and registration pixels."""

import queue
import sys
import threading
import time
from multiprocessing.shared_memory import SharedMemory

import cv2
import numpy as np
import pywintypes

from rouge.core import vision_protocol as v
from rouge.platform.vision_pipe import Pipe


class HeldPage:
    """Completed card evidence on the same pixels used by the game reader."""

    def __init__(self, marker, frame, names):
        self.marker = marker
        self.target = frame["target"]
        self.rect = frame["client_rect"]
        self.image = frame["image"]
        self.names = names
        if self.rect is None:
            self.area = np.s_[:, :]
        else:
            left, top, right, bottom = self.rect
            self.area = np.s_[top:bottom, left:right]

    def matches(self, marker, frame):
        image = frame["image"]
        if (self.marker != marker or self.target != frame["target"] or self.rect != frame["client_rect"]
                or image.shape != self.image.shape or image.dtype != self.image.dtype):
            return False
        current, prior = image[self.area], self.image[self.area]
        # Sparse samples can reject only. A zero maximum difference checks
        # every channel, including the last row and column of a strided ROI.
        return (np.array_equal(current[::32, ::32], prior[::32, ::32])
                and cv2.norm(current, prior, cv2.NORM_INF) == 0)


def _remember_held_page(pages, marker, frame, run):
    from rouge.vision.run_recognition import confirmed_held_names

    # The expanded footer can coexist with a shop. Do not carry evidence
    # across ambiguous reads, even if a previously known view looked similar.
    budget = 32 * 1024 * 1024 - frame["image"].nbytes
    if run.get("shop") or budget < 0:
        return ()
    names = confirmed_held_names(run["relics"].get("cards", ()))
    if not names:
        return ()
    recent = [HeldPage(marker, frame, names)]
    for page in pages:
        if page.marker != marker or page.matches(marker, frame):
            continue
        budget -= page.image.nbytes
        if budget < 0:
            break
        recent.append(page)
        if len(recent) == 4:
            break
    return tuple(recent)


class VisionWorker:
    def __init__(self, send):
        self.send = send
        self.mail = queue.Queue()
        self.closing = False
        self.capture = self.slot = self.reference = None
        self.held_pages = ()
        self.battle_detail = None
        self.preview_width = self.preview_pending = self.preview_seq = 0
        self.sample_epoch = self.next_sample_job = self.last_sample_seq = self.last_sample_at = 0
        self.run_id = ""
        self.flags = {}
        self.automatic = self.busy = False
        self.prefer_current_capture = True
        self.sample_jobs = {}
        self.secondary_reader = self.reserve_reader = self.visual_reader = None
        self.map_preview_pool = self.settling_detection = self.text_reader = None

    def post(self, fn, *args):
        self.mail.put((fn, args))

    def configure(self, c):
        started = time.perf_counter()
        from rouge.vision.capture import GameCapture
        from rouge.vision.recognition import ScreenReader
        from rouge.vision.recognition_priority import ReadPriority
        from rouge.vision.ocr_engine import default_backend
        from rouge.vision.busy_gold import BusyGold

        backend = c.backend or ("openvino-gpu" if c.gpu_ocr else default_backend())
        self.reader = ScreenReader(backend=backend)
        self.read_priority = ReadPriority()
        self.busy_gold = BusyGold(self)
        self.capture = GameCapture(pace_updates=True, prioritize_scene_changes=c.prioritize_scene_changes)
        if backend in ("openvino", "openvino-gpu"):
            from rouge.vision.map_text_preview import CurrentMapPreview
            from rouge.vision.page_detection import SettlingDetection

            self.map_preview_pool = CurrentMapPreview(self)
            self.capture.on_pending_frame = lambda: self.post(self.probe_pending_map)
            self.settling_detection = SettlingDetection(whole_page_only=backend == "openvino")
            self.capture.on_settling = lambda: self.post(self.prepare_settling_page)
        self.reader.warmup()
        self.send(v.WorkerReady(backend, (time.perf_counter() - started) * 1000))

    def status(self, error=None):
        self.send(
            v.WorkerStatus(
                self.busy,
                len(self.sample_jobs),
                error,
                self.sample_epoch,
                self.capture.stats(),
                self.capture.target,
            )
        )

    def handle(self, c):
        if isinstance(c, v.Shutdown):
            self.closing = True
        elif isinstance(c, v.ConfigureWorker):
            if c.backend == "openvino-gpu":
                try:
                    self.configure(c)
                except RuntimeError as error:
                    self.send(v.WorkerInitializationFailed(str(error)))
                    self.closing = True
            else:
                self.configure(c)
        elif isinstance(c, v.SetPreviewStream):
            self.preview_width = c.max_width if c.enabled else 0
            if not c.enabled and self.slot and not self.preview_pending:
                self.slot.close()
                self.slot = None
                self.preview_seq = self.preview_pending = 0
        elif isinstance(c, v.PreviewConsumed):
            if self.preview_pending == c.seq:
                self.preview_pending = 0
                if not self.preview_width:
                    self.slot.close()
                    self.slot = None
                    self.preview_seq = 0
        elif c.epoch < self.sample_epoch:
            return
        elif isinstance(c, (v.BindGameWindow, v.UnbindGameWindow)):
            self.sample_epoch = c.epoch
            self.reference = None
            self.held_pages = ()
            self.busy_gold.clear()
            self.automatic = False
            if isinstance(c, v.UnbindGameWindow):
                self.capture.close()
            else:
                try:
                    self.capture.connect(dict(hwnd=c.hwnd, pid=c.pid))
                except Exception as error:
                    # Preserve the existing native capture error outlet at the binding boundary.
                    self.capture.close()
                    self.status(str(error))
                    return
                self.capture.set_collecting(False)
            self.status()
        elif isinstance(c, v.SyncRunContext):
            if c.epoch != self.sample_epoch or c.run_id != self.run_id:
                self.capture.discard_pending()
                self.reference = None
                self.held_pages = ()
                self.busy_gold.clear()
                self.last_sample_at = self.last_sample_seq = 0
            self.sample_epoch, self.run_id = c.epoch, c.run_id
            self.flags = c.config_snapshot
            self.inventory = c.inventory_visible
            self.whole_page = c.whole_page_visible
            changed = self.automatic != self.flags["auto"]
            self.automatic = self.flags["auto"]
            self.mode = self.flags["mode"]
            if changed:
                self.capture.set_collecting(self.automatic or self.busy)
            self.status()
        elif isinstance(c, v.RequestSample):
            self.sample_now(automatic=c.automatic)
        elif isinstance(c, v.InspectHover):
            threading.Thread(target=self.inspect, args=(c,), daemon=True).start()

    def refresh_display_hud(self):
        seq, record = self.busy_gold.shown or (0, None)
        self.send(
            v.BusyGoldReady(
                self.sample_epoch,
                self.capture.stats()["generation"],
                self.run_id,
                seq,
                record["value"] if record else None,
                record,
            )
        )

    def finish(self, job, reader=None):
        del self.sample_jobs[job]
        self.busy = bool(self.sample_jobs)
        if not self.busy:
            self.reserve_reader = None
            if reader is not None:
                if reader is self.secondary_reader:
                    self.reader = reader.fork()
                else:
                    self.reader = reader
                    self.secondary_reader = reader.fork()

    def failed(self, epoch, generation, message, job, seq):
        self.finish(job)
        if epoch == self.sample_epoch:
            self.busy_gold.complete((epoch, generation, self.run_id), seq, map_read=False)
            self.send(v.Failed(epoch, generation, seq, job, message))
            if self.capture.closed:
                self.capture.close()
        if not self.automatic and not self.busy:
            self.capture.set_collecting(False)
        self.status()

    def publish(self, obs):
        m = obs["_sampling"]
        epoch, generation, seq, job = (m[k] for k in ("epoch", "generation", "seq", "job_id"))
        phase = m.get("phase", "full")
        if job not in self.sample_jobs:
            return
        frame = obs.pop("_overlay_frame")
        obs["_sampling"]["source_size"] = list(frame["image"].shape[1::-1])
        if phase != "map":
            self.finish(job, obs.pop("_completed_reader", None))
        if (epoch, generation, frame["run_id"]) != (
            self.sample_epoch,
            self.capture.stats()["generation"],
            self.run_id,
        ):
            return
        at = obs["captured_at"]
        if m.get("current_map_preview") and (at, seq) <= (self.last_sample_at, self.last_sample_seq):
            return
        if phase != "map":
            run = obs.get("run") or {}
            self.busy_gold.complete(
                (epoch, generation, self.run_id),
                seq,
                map_read=run.get("page") == "run_map" and "gold" in run.get("resources", {}),
            )
        if (at, seq) >= (self.last_sample_at, self.last_sample_seq):
            self.last_sample_at, self.last_sample_seq = at, seq
            if phase == "full" and obs.get("page") == "run_relics" and run.get("page") == "run_map":
                self.held_pages = _remember_held_page(
                    self.held_pages, (epoch, generation, self.run_id), frame, run
                )
            from rouge.vision.battle_counter import bind_battle
            self.battle_detail = bind_battle(self.battle_detail, obs, frame)
            graph = obs.get("map") or {}
            retain = (
                self.reference
                and obs.get("page") == "exploration"
                and graph.get("status") in ("ambiguous", "insufficient")
                and graph.get("zone_id") == (self.reference["observation"].get("map") or {}).get("zone_id")
            )
            if not retain:
                self.reference = (
                    {**frame, "observation": obs}
                    if graph.get("status") == "matched" and obs.get("page") in ("exploration", "node_detail")
                    else None
                )
        self.status()
        self.send(
            v.ObservationReady(
                epoch, generation, seq, job, phase, at, bool(m.get("current_map_preview")),
                obs, frame.get("shop_png")
            )
        )
        if not self.automatic and not self.busy:
            self.capture.set_collecting(False)
            self.status()

    def update_pixels(self):
        if not self.capture or not (self.preview_width or self.reference):
            return
        frame = self.capture.buffer.latest(copy_pixels=False)
        if self.reference:
            from rouge.vision.overlay_continuity import payload

            ref = self.reference
            rect = ref["client_rect"] or [0, 0, 0, 0]
            target = ref["target"]
            snapshot = dict(
                active=True,
                foreground_on_game=True,
                key=(target["hwnd"], target["pid"]),
                physical_client=(0, 0, rect[2] - rect[0], rect[3] - rect[1]),
                logical_client=(1, 1),
            )
            reason = {}
            result = payload(ref, frame, snapshot, self.run_id, diagnostics=reason)
            self.send(
                v.OverlayReady(
                    self.sample_epoch,
                    self.capture.stats()["generation"],
                    self.run_id,
                    ref["captured_at"],
                    frame["captured_at"] if frame else 0.0,
                    target,
                    list(rect),
                    list(ref["image"].shape[:2]),
                    result["points"] if result else [],
                    reason,
                )
            )
        if self.preview_width and frame and not self.preview_pending and frame["seq"] != self.preview_seq:
            image = frame["image"]
            h, w = image.shape[:2]
            scale = min(1.0, self.preview_width / max(w, h))
            thumb = cv2.resize(
                image, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA
            )
            if self.slot is None:
                self.slot = SharedMemory(create=True, size=self.preview_width**2 * 3)
            self.slot.buf[: thumb.nbytes] = thumb.tobytes()
            self.preview_seq = self.preview_pending = frame["seq"]
            self.send(
                v.PreviewFrameUpdated(
                    frame["captured_at"],
                    self.slot.name,
                    thumb.shape[1],
                    thumb.shape[0],
                    thumb.strides[0],
                    frame["seq"],
                    self.sample_epoch,
                    frame["generation"],
                )
            )

    def run(self):
        next_check = time.monotonic()
        try:
            while not self.closing:
                try:
                    fn, args = self.mail.get(timeout=max(0, next_check - time.monotonic()))
                except queue.Empty:
                    pass
                else:
                    fn(*args)
                if time.monotonic() >= next_check:
                    self.update_pixels()
                    next_check = time.monotonic() + 0.2
        finally:
            self.closing = True
            if self.settling_detection:
                self.settling_detection.close()
            if self.capture:
                self.capture.close()
            if self.slot:
                self.slot.close()

    def prepare_settling_page(self):
        if self.closing or not self.automatic or self.mode == "visual":
            return
        if self.held_pages and self.inventory:
            frame = self.capture.buffer.latest(
                after_seq=self.last_sample_seq, settling_only=True, copy_pixels=False
            )
            if frame is not None:
                marker = (self.sample_epoch, frame["generation"], self.run_id)
                for page in self.held_pages:
                    if page.matches(marker, frame):
                        # take() atomically requires this exact generation and sequence.
                        self.sample_now(
                            automatic=True, ready_candidate=(frame["generation"], frame["seq"]),
                            ready_held=page,
                        )
                        return
        # Leave the inference device free for the first visible map.
        if not self.busy and self.flags["waiting"]:
            return
        page_visible = self.whole_page
        if self.settling_detection.whole_page_only and (self.busy or not page_visible):
            return
        reader = self.reader
        if self.busy:
            if not page_visible or len(self.sample_jobs) != 1 or self.secondary_reader is None:
                return
            (job,) = self.sample_jobs.values()
            if not job["seq"]:
                return
            reader = self.secondary_reader if job["slot"] == 0 else self.reader
        discovery = reader._discovery_ocr
        if discovery is not None:
            self.settling_detection.offer(
                self.capture.buffer,
                discovery.provider,
                discovery=discovery if page_visible else None,
                previous=reader._last_frame,
                inventory_visible=self.flags["active_inventory"],
            )

    def probe_pending_map(self):
        if (
            self.map_preview_pool is not None
            and not self.closing
            and self.automatic
            and self.mode != "visual"
            and self.flags["waiting"]
            and self.reader._engine is not None
            and len(self.sample_jobs) < 3
        ):
            self.map_preview_pool.probe_pending(self.capture.buffer, self.sample_epoch, self.last_sample_seq)

    def take_map_candidate(self, epoch, generation, seq):
        if (
            epoch == self.sample_epoch
            and seq > self.last_sample_seq
            and self.flags["waiting"]
            and self.mode != "visual"
        ):
            self.sample_now(automatic=True, ready_candidate=(generation, seq))

    def sample_now(self, checked=False, *, automatic=False, ready_candidate=None, ready_held=None):
        if automatic and not self.automatic:
            return
        if self.closing:
            return
        if automatic:
            self.busy_gold.poll()
        competing = len(self.sample_jobs)
        inventory_scenes = bool(automatic and self.capture.buffer.prioritize_scene_changes and self.inventory)
        reserve_allowed = (
            self.busy and automatic and self.capture.buffer.prioritize_scene_changes and self.whole_page
        )
        if self.busy and (
            not automatic
            or self.mode == "visual"
            or self.secondary_reader is None
            or competing >= 3
            or (competing == 2 and not (reserve_allowed and self.reserve_reader is not None))
            or any(job["seq"] == 0 for job in self.sample_jobs.values())
        ):
            return
        if self.capture.target is None:
            return
        self.capture.set_collecting(True)
        capture_start = time.perf_counter()
        try:
            refresh_overlay = bool(
                automatic
                and self.flags["overlay"]
                and self.reference
                and time.time() - self.reference["captured_at"] >= 20
            )
            preferred = (
                self.busy or not automatic or self.prefer_current_capture or ready_candidate is not None
            )
            # While an older read runs, reserve the other reader for newer pixels.
            # Historical candidates remain queued until a reader is available.
            after_seq = (
                max(self.last_sample_seq, *(job["seq"] for job in self.sample_jobs.values()))
                if self.sample_jobs
                else None
            )
            if ready_candidate is not None:
                frame = self.capture.buffer.take(
                    ready_candidate=ready_candidate, after_seq=after_seq, scene_change_only=competing == 2
                )
                if frame is None:
                    return
            else:
                frame = self.capture.next_frame(
                    force=not automatic or (refresh_overlay and not self.busy),
                    prefer_latest=preferred,
                    after_seq=after_seq,
                    scene_change_only=competing == 2,
                    regional_changes=inventory_scenes,
                )
        except Exception as error:
            if self.capture.closed:
                self.capture.close()
            if not self.automatic and not self.busy:
                self.capture.set_collecting(False)
            self.status(str(error))
            return
        if frame is None and automatic:
            timing = self.capture.stats()
            remaining = max(timing["settle_remaining_ms"], timing["dispatch_remaining_ms"])
            if remaining > 0:
                self.send(v.Wake(self.sample_epoch, int(remaining) + 1))
            return
        epoch = self.sample_epoch
        stats = self.capture.stats()
        generation = stats["generation"]
        if frame is not None:
            self.prefer_current_capture = not preferred if stats["pending"] else True
        marker = (epoch, generation, self.run_id)
        slot = next(
            slot for slot in (0, 1, 2) if all(job["slot"] != slot for job in self.sample_jobs.values())
        )
        selected_reader = (self.reader, self.secondary_reader, self.reserve_reader)[slot]
        # Fork the idle reader before it starts its own job. Both older jobs
        # can then yield in place without surrendering their frame or caches.
        if reserve_allowed and competing == 1 and self.reserve_reader is None:
            self.reserve_reader = selected_reader.fork()
        self.next_sample_job += 1
        job_id = self.next_sample_job
        scene = frame.pop("scene", None) if frame is not None else None
        related_job = None
        if scene is not None and competing == 2:
            # The closed inventory can supply the count hidden by the expanded cards.
            # Similar pixels select a worker only; it must still read its own page.
            related_job = self.capture.buffer.closest_scene(
                scene,
                (
                    (older_id, job["scene"])
                    for older_id, job in self.sample_jobs.items()
                    if job["marker"] == marker and job["scene"] is not None
                ),
            )
        self.sample_jobs[job_id] = {
            "slot": slot,
            "seq": frame["seq"] if frame is not None else 0,
            "marker": marker,
            "scene": scene,
        }
        self.busy = True
        self.active_sample_seq = frame["seq"] if frame is not None else 0
        mode = self.mode
        run_context = self.flags[
            "history" if frame and frame["captured_at"] < self.last_sample_at else "context"
        ]
        show_hud = preferred and mode != "visual" and self.flags["hud"]
        show_names = preferred and mode != "visual" and self.inventory
        active_grid = show_names and self.settling_detection is not None and self.flags["active_inventory"]
        held_pages = self.held_pages if show_names else ()
        self.status()
        self.send(v.Started(epoch, generation, self.active_sample_seq, job_id, preferred, show_names))
        ready_names = ()
        if ready_candidate is not None and ready_held in held_pages:
            ready_names = ready_held.names
            self.send(v.Partial(epoch, generation, frame["seq"], job_id, frame["captured_at"], "names", ready_names))
        detection = (
            self.settling_detection.for_frame(frame)
            if self.settling_detection is not None and mode != "visual"
            else None
        )
        prepared_text = None
        previous_grid = None
        if detection is not None:
            prepared_text = self.settling_detection.take_text(
                selected_reader._discovery_ocr, preview=show_names and not ready_names)
        elif active_grid and frame is not None and not ready_names:
            previous_grid = self.settling_detection.replaced_grid(frame, selected_reader._discovery_ocr)

        def publish_map(selected, observation, age_ms, *, preview=False):
            observation["captured_at"] = selected["captured_at"]
            observation["_sampling"] = {
                "epoch": epoch,
                "generation": generation,
                "seq": selected["seq"],
                "job_id": job_id,
                "phase": "map",
                "age_at_read_ms": age_ms,
            }
            if preview:
                observation["_sampling"]["current_map_preview"] = True
            observation["_overlay_frame"] = {
                "image": selected["image"],
                "client_rect": selected.get("client_rect"),
                "target": selected.get("target"),
                "captured_at": selected["captured_at"],
                "run_id": run_context["run_id"],
                "pointer_bounds": selected.get("pointer_bounds"),
            }
            self.post(self.publish, observation)

        map_first = None
        if (
            self.map_preview_pool is not None
            and automatic
            and mode != "visual"
            and frame is not None
            and frame["seq"] > self.last_sample_seq
            and self.flags["waiting"]
        ):
            engine = selected_reader._engine
            if engine is not None:
                from rouge.vision.map_text_preview import read_alongside_full_frame

                def eligible():
                    return (
                        not self.closing
                        and self.automatic
                        and job_id in self.sample_jobs
                        and epoch == self.sample_epoch
                        and generation == self.capture.stats()["generation"]
                        and self.flags["map_visible"]
                        and (frame["captured_at"], frame["seq"]) > (self.last_sample_at, self.last_sample_seq)
                    )

                def preview():
                    read_alongside_full_frame(
                        frame,
                        engine,
                        run_context,
                        lambda result, age: publish_map(frame, result, age, preview=True),
                    )

                # Start an idle reader with the map instead of competing with
                # full discovery. Under load coalesce pending previews as usual.
                if not competing and self.settling_detection is not None:
                    map_first = preview
                else:
                    self.map_preview_pool.offer((epoch, generation, frame["seq"]), eligible, preview)

        def work():
            try:
                selected = frame
                deadline = time.monotonic() + 4
                while selected is None:
                    if time.monotonic() >= deadline:
                        raise TimeoutError("未收到新的游戏画面。")
                    if self.closing or epoch != self.sample_epoch:
                        raise RuntimeError("本次采样已失效。")
                    selected = self.capture.next_frame(force=True)
                    if selected is None:
                        time.sleep(0.02)
                capture_ms = (time.perf_counter() - capture_start) * 1000
                if mode == "visual":
                    if self.visual_reader is None:
                        from rouge.vision.visual_recognition import VisualReader

                        self.visual_reader = VisualReader()
                    reader = self.visual_reader
                else:
                    reader = selected_reader
                age_at_read_ms = (time.time() - selected["captured_at"]) * 1000
                options = {}
                if detection is not None:
                    options["detection"] = detection
                if prepared_text is not None:
                    options["prepared_text"] = prepared_text
                if mode != "visual":
                    target = selected.get("target") or {}
                    options["hud_source"] = (epoch, target.get("hwnd"), target.get("pid"))
                    options["on_map"] = lambda result: publish_map(selected, result, age_at_read_ms)
                if show_names:
                    preview = ready_names

                    def publish_names(names):
                        nonlocal preview
                        # Only the transient list for this job accumulates.
                        # A low-confidence body must not remove a verified
                        # title/icon pair while the same frame is still open.
                        if preview:
                            names = tuple(dict.fromkeys((*preview, *names)))
                        if names == preview:
                            return
                        preview = names
                        self.post(
                            self.send,
                            v.Partial(
                                epoch,
                                generation,
                                selected["seq"],
                                job_id,
                                selected["captured_at"],
                                "names",
                                names,
                            ),
                        )
                        if related_job is not None:
                            self.read_priority.allow_history(job_id, related_job)

                    options["on_held_names"] = publish_names
                if show_hud:

                    def publish(hud):
                        self.post(
                            self.send,
                            v.Partial(
                                epoch,
                                generation,
                                selected["seq"],
                                job_id,
                                selected["captured_at"],
                                "hud",
                                hud,
                            ),
                        )

                    options["on_hud"] = publish
                    if automatic and selected["image"].nbytes <= 32 * 1024 * 1024:

                        def provide_reference(observation, line_reader):
                            from rouge.vision.busy_gold import GoldReference

                            reference = GoldReference(marker, selected, observation, line_reader)
                            self.post(self.busy_gold.accept_reference, reference)

                        options["on_gold_reference"] = provide_reference
                self.read_priority.register(job_id, selected["seq"])
                with self.read_priority.read(job_id):
                    if ready_names and related_job is not None:
                        self.read_priority.allow_history(job_id, related_job)
                    if not ready_names:
                        for page in held_pages:
                            if page.matches(marker, selected):
                                publish_names(page.names)
                                from rouge.vision.page_detection import InventoryPreparation
                                if isinstance(prepared_text, InventoryPreparation):
                                    options["prepared_text"] = prepared_text.text
                                break
                    if map_first is not None and eligible():
                        map_first()
                    if active_grid and not preview and prepared_text is None and reader._discovery_ocr is not None:
                        # An animation can replace the settling frame, or the
                        # buffer may already contain multiple pages. Read only
                        # the selected snapshot, never transfer the old grid.
                        from rouge.vision.held_grid import read_grid
                        from rouge.vision.held_title_preview import preview_names
                        from rouge.vision.viewport import prepare_frame

                        pixels, _ = prepare_frame(selected["image"], selected.get("client_rect"))
                        rows = read_grid(pixels, reader._discovery_ocr.provider.text_rec, previous=previous_grid)
                        if rows and (names := preview_names(pixels, rows)):
                            publish_names(names)
                    observation = reader.read(
                        selected["image"],
                        client_rect=selected.get("client_rect"),
                        run_context=run_context,
                        **options,
                    )
                observation["capture_ms"] = capture_ms
                observation["captured_at"] = selected["captured_at"]
                observation["_sampling"] = {
                    "epoch": epoch,
                    "generation": generation,
                    "seq": selected.get("seq"),
                    "job_id": job_id,
                }
                observation["_sampling"]["age_at_read_ms"] = age_at_read_ms
                observation["_sampling"]["recognition_attempts"] = 1
                observation["_sampling"]["lane"] = "current" if preferred else "history"
                if mode != "visual":
                    observation["_completed_reader"] = reader
                observation["_overlay_frame"] = {
                    "image": selected["image"],
                    "client_rect": selected.get("client_rect"),
                    "target": selected.get("target"),
                    "captured_at": selected["captured_at"],
                    "run_id": run_context["run_id"],
                    "pointer_bounds": selected.get("pointer_bounds"),
                }
                if observation.get("page") == "shop" and self.capture.buffer.scene_settled(selected):
                    original = selected["image"]
                    if selected.get("client_rect") is not None:
                        left, top, right, bottom = selected["client_rect"]
                        original = original[top:bottom, left:right]
                    success, png = cv2.imencode(".png", original)
                    if success:
                        observation["_overlay_frame"]["shop_png"] = png.tobytes()
                self.post(self.publish, observation)
            except Exception as error:
                self.post(
                    self.failed,
                    epoch,
                    generation,
                    str(error),
                    job_id,
                    selected["seq"] if selected is not None else 0,
                )

        threading.Thread(target=work, daemon=True).start()

    def read_frame(self, request):
        frame = self.capture.buffer.latest(copy_pixels=False)
        from rouge.vision.player_hover_match import client_image

        if client_image(frame, request) is not None and frame["captured_at"] > request.get("captured_at", 0):
            return frame
        # A short separate read session does not consume the automatic sampler's FIFO.
        from rouge.vision.capture import GameCapture

        session = GameCapture()
        try:
            session.connect(request["target"])
            return session.capture(timeout=2.0)
        finally:
            session.close()

    def inspect(self, c):
        request = c.request
        request["cursor"] = (c.phys_x, c.phys_y)
        started = time.monotonic()
        result = None
        reason = "没有可唯一确认的图标"

        def cancelled():
            return self.closing or c.epoch != self.sample_epoch

        try:
            from rouge.vision.player_hover_match import client_image, hover_item
            from rouge.vision.player_shop_hover import ShopNameReader

            point = (c.phys_x - request["physical_client"][0], c.phys_y - request["physical_client"][1])
            frame = self.read_frame(request)
            image = client_image(frame, request)
            seed = request.get("review_item")
            if image is None:
                reason = "新画面范围或时间无法核对"
            elif seed is not None:
                result = self.review_hover(image, point, seed, request["difficulty"], cancelled)
                if result is None or frame["captured_at"] <= request["captured_at"]:
                    result = None
                    reason = "藏品来源画面已变化或未能重新核对"
                else:
                    request["captured_at"] = frame["captured_at"]
            else:
                if self.text_reader is None:
                    self.text_reader = ShopNameReader()
                result = self.text_reader.identify(image, point)
                if result is None and not self.text_reader.is_shop:
                    result = hover_item(image, point, cancelled=cancelled, difficulty=request["difficulty"])
                elif result is None:
                    reason = "商店商品名称或对应位置未能核对，未使用图标猜测"
                if result is not None and result["confirmed"]:
                    request["captured_at"] = frame["captured_at"]
                    fresh = self.read_frame(request)
                    current = client_image(fresh, request)
                    if current is None or fresh["captured_at"] <= frame["captured_at"]:
                        result = None
                    else:
                        result = self.review_hover(current, point, result, request["difficulty"], cancelled)
                        if result and result["source"] == "shop_exact_name_and_current_grid":
                            result["shop_snapshot"] = self.text_reader.snapshot(current)
                    if result is None:
                        reason = "复核画面中的名称或图标无法一致确认"
                    else:
                        request["captured_at"] = fresh["captured_at"]
        except Exception as error:
            result = None
            reason = "读取或匹配未完成：" + type(error).__name__
        self.post(
            self.send,
            v.HoverMatched(
                c.request_id,
                c.epoch,
                dict(request=request, item=result, reason=reason, elapsed_seconds=time.monotonic() - started),
            ),
        )

    def review_hover(self, image, point, seed, difficulty, cancelled):
        from rouge.vision.player_hover_match import verify_again

        if seed["source"] == "shop_exact_name_and_current_grid":
            match = self.text_reader.identify(image, point)
        else:
            match = verify_again(image, point, seed, difficulty=difficulty, cancelled=cancelled)
        if match and match["confirmed"] and match["id"] == seed["id"]:
            return match


def main():
    pipe = Pipe.connect(sys.argv[1])
    worker = VisionWorker(pipe.send)

    def incoming():
        try:
            while True:
                command = pipe.recv(v.commands)
                worker.post(worker.handle, command)
                if isinstance(command, v.Shutdown):
                    return
        except (EOFError, pywintypes.error):
            worker.post(worker.handle, v.Shutdown())

    threading.Thread(target=incoming, daemon=True).start()
    try:
        worker.run()
    finally:
        pipe.handle.Close()


if __name__ == "__main__":
    main()
