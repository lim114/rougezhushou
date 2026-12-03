"""Qt owns interaction and state. Only the transport threads wait on the pipe."""

import queue
import subprocess
import sys
import threading

import pywintypes, win32job
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap

from rouge.core import vision_protocol as v
from rouge.platform.job_object import bind, bind_client
from rouge.platform.vision_pipe import Pipe


class Connection(QObject):
    received = Signal(object)
    ended = Signal(str)

    def __init__(self, parent):
        super().__init__(parent)
        self.outgoing = queue.Queue()
        self.job = self.worker_pid = self.process = None
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        pipe = Pipe.server()
        job = None
        error = ""
        try:
            # The child waits for ConfigureWorker before importing capture or OCR.
            self.process = subprocess.Popen(
                [sys.executable, "-m", "rouge.vision.worker", pipe.name],
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
            self.job = job = bind(self.process)
            self.worker_pid = pipe.accept(self.process)
            bind_client(job, self.worker_pid)

            def write():
                try:
                    while (message := self.outgoing.get()) is not None:
                        pipe.send(message)
                        if isinstance(message, v.Shutdown):
                            return
                except (EOFError, pywintypes.error):
                    win32job.TerminateJobObject(job, 1)

            writer = threading.Thread(target=write, daemon=True)
            writer.start()
            try:
                while True:
                    self.received.emit(pipe.recv(v.events))
            finally:
                self.outgoing.put(None)
                writer.join()
        except (EOFError, OSError, pywintypes.error) as exc:
            error = str(exc)
        finally:
            pipe.handle.Close()
            if job is not None:
                job.Close()
            elif self.process is not None:
                self.process.terminate()
            if self.process is not None:
                self.process.wait()
            self.ended.emit(error)


class VisionClient(QObject):
    def __init__(self, owner, backend):
        super().__init__(owner)
        self.owner = owner
        self.backend = backend
        self.connection = self.ready = self.target = self.overlay = None
        self.stats = dict(generation=0, pending=0, bytes=0, overflow=0)
        self.thumbnail = self.thumbnail_key = None
        self.pending = {}
        self.last_job = 0
        self.last_context = self.preview = None
        self.timer = QTimer(self)
        self.timer.setInterval(200)
        self.timer.timeout.connect(self.sync)

    def start(self):
        if self.connection or self.owner.closing:
            return
        self.owner.capture_status.setText("识别引擎初始化中")
        self.connection = Connection(self)
        self.connection.received.connect(self.accept)
        self.connection.ended.connect(self.disconnected)
        self.connection.thread.start()
        gpu = self.backend == "openvino-gpu"
        self.send(v.ConfigureWorker(self.owner.recognition_mode.currentData(), gpu, gpu, self.backend))

    def send(self, command):
        self.connection.outgoing.put(command)

    def disconnected(self, reason):
        was_ready = self.ready is not None
        self.connection.deleteLater()
        self.connection = self.ready = self.last_context = self.preview = None
        self.thumbnail = self.thumbnail_key = None
        self.timer.stop()
        if self.owner.closing:
            return
        self.owner.invalidate_sampling()
        if was_ready:
            self.owner.capture_status.setText("识别进程已断开，正在重新连接。" + reason)
            QTimer.singleShot(0, self.start)
        else:
            self.owner.capture_status.setText("识别进程启动失败。" + reason)

    def sync(self):
        if not self.ready:
            return
        w = self.owner
        context = w.vision_context()
        if context != self.last_context:
            self.send(context)
            self.last_context = context
        visible = w.preview.isVisible()
        if visible != self.preview:
            self.send(v.SetPreviewStream(visible))
            self.preview = visible

    def bind(self, target):
        self.target = target
        self.owner.invalidate_sampling()
        self.start()
        if self.ready:
            self.send(v.BindGameWindow(target["hwnd"], target["pid"], self.owner.sample_epoch))
            self.sync()

    def request(self, command):
        self.start()
        if self.ready:
            self.sync()
            self.send(command)
        else:
            self.pending[type(command)] = command

    def inspect(self, request):
        x, y = request["cursor"]
        self.request(v.InspectHover(request["serial"], self.owner.sample_epoch, x, y, request))

    def accept(self, event):
        w = self.owner
        if w.closing:
            return
        if isinstance(event, v.WorkerReady):
            self.last_job = 0
            self.ready = event
            w.capture_status.setText("识别引擎已就绪")
            if self.target:
                self.send(v.BindGameWindow(self.target["hwnd"], self.target["pid"], w.sample_epoch))
            self.sync()
            self.timer.start()
            for command in self.pending.values():
                self.send(command)
            self.pending.clear()
            return
        if isinstance(event, v.PreviewFrameUpdated):
            if (
                self.preview
                and w.preview.isVisible()
                and event.captured_at >= w.run.state["started_at"]
                and event.epoch == w.sample_epoch
                and event.generation == self.stats["generation"]
            ):
                from multiprocessing.shared_memory import SharedMemory

                try:
                    slot = SharedMemory(name=event.shm_name)
                except FileNotFoundError:
                    # The worker can exit after announcing the slot.
                    self.send(v.PreviewConsumed(event.seq))
                    return
                try:
                    image = QImage(
                        slot.buf, event.width, event.height, event.stride, QImage.Format.Format_BGR888
                    ).copy()
                    self.thumbnail = image
                    self.thumbnail_key = (event.epoch, event.generation, event.seq)
                    w.preview.setPixmap(QPixmap.fromImage(image).scaledToWidth(w.preview.width()))
                finally:
                    slot.close()
            self.send(v.PreviewConsumed(event.seq))
            return
        if event.epoch != w.sample_epoch:
            return
        if isinstance(event, v.WorkerStatus):
            self.stats = event.stats
            self.target = event.target
            if event.last_error:
                w.show_error("capture", event.last_error)
            w.update_sampling_status()
        elif isinstance(event, v.Wake):
            if w.auto.isChecked():
                w.ready_timer.start(event.delay)
        elif isinstance(event, v.HoverMatched):
            w.compact_window.game_hover.accept(event.payload)
        elif isinstance(event, v.Failed):
            if event.job_id in w.sample_jobs:
                w.sample_failed((event.epoch, event.generation, event.message, event.job_id, event.seq))
        elif event.generation != self.stats["generation"]:
            return
        elif isinstance(event, v.OverlayReady):
            self.overlay = event
        elif isinstance(event, v.BusyGoldReady):
            if event.run_id == w.run.state["id"]:
                w.gold_preview = (event.seq, event.record) if event.record else None
                w.refresh_display_hud()
        elif isinstance(event, v.Started):
            if event.job_id <= self.last_job:
                return
            self.last_job = event.job_id
            w.start_sample(event)
        elif isinstance(event, v.Partial) and event.job_id in w.sample_jobs:
            if w.sample_jobs[event.job_id]["seq"] not in (0, event.seq):
                return
            args = (w.sample_jobs[event.job_id]["marker"], event.captured_at, event.seq, event.value)
            if event.kind == "hud":
                w.show_sample_hud(args)
            else:
                w.show_held_names((event.job_id, *args))
        elif isinstance(event, v.ObservationReady):
            job = w.sample_jobs.get(event.job_id)
            phase = (event.phase, event.current_map_preview)
            if not job or (job["seq"] and job["seq"] != event.seq) or phase in job["received"]:
                return
            if event.current_map_preview and ("map", False) in job["received"]:
                return
            job["seq"] = event.seq
            job["received"].add(phase)
            w.sample_received((None, event.observation))

    def close(self):
        self.timer.stop()
        if self.connection:
            self.send(v.Shutdown())
            self.connection.thread.join(2)
            if self.connection.thread.is_alive() and self.connection.process:
                if self.connection.job:
                    win32job.TerminateJobObject(self.connection.job, 1)
                else:
                    self.connection.process.terminate()
                self.connection.thread.join()
