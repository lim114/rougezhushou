"""Windows process boundary tests. Only terminate processes created by the test."""

import io
import json
import os
import struct
import subprocess
import sys
import time

import pytest
from rouge.core import vision_protocol as v


def test_preview_mapping_disappears_after_notification(monkeypatch):
    from types import SimpleNamespace as State
    from unittest.mock import Mock
    from rouge.ui import vision_client

    sent = []
    owner = State(closing=False, preview=State(isVisible=lambda: True),
                  run=State(state={"started_at": 0}), sample_epoch=4)
    client = State(owner=owner, backend_restart=False, preview=True, stats={"generation": 3}, send=sent.append)
    opening = Mock(side_effect=FileNotFoundError)
    monkeypatch.setattr("multiprocessing.shared_memory.SharedMemory", opening)
    event = v.PreviewFrameUpdated(1., "released", 1, 1, 3, 7, 4, 3)
    vision_client.VisionClient.accept(client, event)
    opening.assert_called_once_with(name="released")
    assert sent == [v.PreviewConsumed(7)]


def test_fragmented_binary_messages():
    first = v.RequestSample(8, True)
    packet = v.encode(first)
    assert struct.unpack(">I", packet[:4]) == (len(packet) - 4,)
    stream = io.BytesIO(packet + v.encode(v.Shutdown()))
    read = lambda n: stream.read(min(n, 2))
    assert v.receive(read, v.commands) == first
    assert isinstance(v.receive(read, v.commands), v.Shutdown)
    with pytest.raises(EOFError):
        v.receive(read, v.commands)


windows = pytest.mark.skipif(sys.platform != "win32", reason="Windows pipe and job")


@windows
def test_disconnect_without_job():
    from rouge.platform.vision_pipe import Pipe

    pipe = Pipe.server()
    with subprocess.Popen([sys.executable, "-m", "rouge.vision.worker", pipe.name]) as process:
        try:
            pipe.accept(process)
            pipe.handle.Close()
            assert process.wait(15) == 0
        finally:
            if process.poll() is None:
                process.kill()


@windows
def test_reconnect_and_forced_ui_exit(tmp_path):
    import win32api, win32con, win32event

    report = tmp_path / "ready.json"
    child = r"""
import json,os,sys,time
from pathlib import Path
from rouge.app import QApplication,MainWindow
import rouge.app as module
module.ROOT=Path(sys.argv[1]).parent
module.SETTINGS=module.ROOT/'local-settings.json'
module.RUN_STATE=module.ROOT/'run-state.json'
module.OPERATOR_STATE=module.ROOT/'operator-state.json'
app=QApplication([])
w=MainWindow()
assert w.vision.connection is None
w.show_compact()
def wait(predicate):
    end=time.monotonic()+60
    while not predicate():
        app.processEvents()
        time.sleep(.01)
        assert time.monotonic()<end,w.capture_status.text()
w.vision.start()
wait(lambda:w.vision.ready)
old=w.vision.connection
epoch=w.sample_epoch
first=w.vision.ready.warmup_ms
import win32api,win32con
h=win32api.OpenProcess(win32con.PROCESS_TERMINATE,False,old.worker_pid)
win32api.TerminateProcess(h,1)
h.Close()
wait(lambda:w.vision.ready and w.vision.connection is not old)
assert w.sample_epoch>epoch
assert not set(sys.modules)&{'cv2','openvino','windows_capture','rapidocr_onnxruntime','rouge.vision','pyopencl'}
c=w.vision.connection
p=Path(sys.argv[1])
p.with_suffix('.tmp').write_text(json.dumps([os.getpid(),c.process.pid,c.worker_pid,first,w.vision.ready.warmup_ms]))
p.with_suffix('.tmp').replace(p)
app.exec()
"""
    env = dict(os.environ, ROUGE_STATE_DIR=str(tmp_path), QT_QPA_PLATFORM="offscreen")
    with subprocess.Popen([sys.executable, "-c", child, str(report)], env=env) as p:
        handles = []
        try:
            deadline = time.monotonic() + 145
            while not report.exists():
                assert p.poll() is None and time.monotonic() < deadline
                time.sleep(0.05)
            ui, launcher, worker, *warm = json.loads(report.read_text())
            for pid in (ui, launcher, worker):
                handles.append(
                    win32api.OpenProcess(win32con.SYNCHRONIZE | win32con.PROCESS_TERMINATE, False, pid)
                )
            start = time.monotonic()
            win32api.TerminateProcess(handles[0], 1)
            for handle in handles:
                assert win32event.WaitForSingleObject(handle, 10000) == win32event.WAIT_OBJECT_0
            print(
                "warmup ms", warm, "exit ms", round(1000 * (time.monotonic() - start)), ui, launcher, worker
            )
        finally:
            for handle in handles:
                handle.Close()
            if p.poll() is None:
                p.kill()


@windows
def test_preview_slot_lifetime():
    import numpy as np
    from types import SimpleNamespace
    from rouge.vision.worker import VisionWorker

    sent = []
    worker = VisionWorker(sent.append)
    frame = dict(captured_at=time.time(), seq=1, generation=1, image=np.ones((900, 1600, 3), np.uint8))
    worker.capture = SimpleNamespace(buffer=SimpleNamespace(latest=lambda **kw: frame))
    worker.update_pixels()
    assert worker.slot is None and not sent
    worker.handle(v.SetPreviewStream(True))
    worker.update_pixels()
    (first,) = sent
    assert (first.width, first.height) == (640, 360)
    frame["seq"] = 2
    worker.update_pixels()
    assert len(sent) == 1
    worker.handle(v.PreviewConsumed(1))
    worker.update_pixels()
    assert sent[-1].shm_name == first.shm_name
    worker.handle(v.SetPreviewStream(False))
    worker.handle(v.PreviewConsumed(2))
    assert worker.slot is None


@windows
def test_epoch_sequence_and_preview_order():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from rouge.ui.vision_client import VisionClient

    owner = SimpleNamespace(closing=False, sample_epoch=4, sample_jobs={}, sample_received=Mock())
    client = SimpleNamespace(owner=owner, backend_restart=False, stats={"generation": 7}, last_job=0)

    def start(event):
        owner.sample_jobs[event.job_id] = dict(seq=event.seq, received=set())

    owner.start_sample = Mock(side_effect=start)

    def accept(event):
        VisionClient.accept(client, v.events.decode(v.encode(event)[4:]))

    started = v.Started(4, 7, 21, 3, True, False)
    accept(started)

    def result(epoch=4, generation=7, seq=21, preview=False, phase="map"):
        accept(
            v.ObservationReady(epoch, generation, seq, 3, phase, 1.0, preview, {"seq": seq, "phase": phase})
        )

    result(epoch=3)
    result(generation=6)
    result(seq=20)
    owner.sample_received.assert_not_called()
    result()
    accept(started)
    result()
    result(preview=True)
    result(phase="full")
    result(phase="full")
    owner.start_sample.assert_called_once()
    assert [call.args[0][1]["phase"] for call in owner.sample_received.call_args_list] == ["map", "full"]


@windows
def test_closed_capture_releases_target_only_for_current_epoch():
    from types import SimpleNamespace
    from unittest.mock import Mock
    from rouge.ui.vision_client import VisionClient

    owner = SimpleNamespace(closing=False, sample_epoch=4, update_sampling_status=Mock())
    target = {"hwnd": 11, "pid": 22}
    client = SimpleNamespace(owner=owner, backend_restart=False, target=target)
    # Failure already travelled as Failed. The following status carries no second error.
    VisionClient.accept(client, v.WorkerStatus(False, 0, None, 3, {}, None))
    assert client.target == target
    VisionClient.accept(client, v.WorkerStatus(False, 0, None, 4, {}, None))
    assert client.target is None
    owner.update_sampling_status.assert_called_once()
