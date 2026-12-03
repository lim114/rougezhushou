"""Windows-only smoke test. Capture only the animated window created here.

Run from an isolated public checkout. No game, screenshots or saved state needed.
"""

import os
import queue
import subprocess
import sys
import threading
import time
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path

from PySide6.QtWidgets import QApplication, QLabel

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rouge.core import vision_protocol as v
from rouge.platform.job_object import bind, bind_client
from rouge.platform.vision_pipe import Pipe


def main():
    app = QApplication([])
    window = QLabel()
    window.setStyleSheet("background:#184870;color:white;font-size:28px")
    window.resize(960, 540)
    window.show()
    app.processEvents()
    target = dict(hwnd=int(window.winId()), pid=os.getpid())
    # Only replace game discovery. WGC, frame buffering, OCR and IPC are real.
    child = f"""
import os
import rouge.vision.capture as capture
capture.list_game_windows = lambda: [{target!r}]
os.write(1, b'fixture stdout\\n')
os.write(2, b'fixture stderr\\n')
from rouge.vision.worker import main
main()
"""
    pipe = Pipe.server()
    process = subprocess.Popen([sys.executable, "-c", child, pipe.name], cwd=ROOT)
    job = bind(process)
    try:
        bind_client(job, pipe.accept(process))
        incoming = queue.Queue()

        def read():
            import pywintypes

            try:
                while True:
                    incoming.put(pipe.recv(v.events))
            except (EOFError, pywintypes.error) as error:
                incoming.put(error)

        threading.Thread(target=read, daemon=True).start()
        pipe.send(v.ConfigureWorker("ocr", False, False, "openvino"))
        deadline = time.monotonic() + 60
        preview = observed = False
        while not (preview and observed):
            if time.monotonic() >= deadline:
                raise TimeoutError("Missing preview or recognition result")
            window.setText(f"Rouge isolated capture {time.monotonic_ns()}")
            app.processEvents()
            try:
                event = incoming.get(timeout=0.03)
            except queue.Empty:
                continue
            if isinstance(event, Exception):
                raise event
            if isinstance(event, v.WorkerReady):
                pipe.send(v.BindGameWindow(**target, epoch=1))
                context = dict(run_id="fixture", config={})
                flags = dict(
                    auto=False,
                    mode="ocr",
                    context=context,
                    history=context,
                    hud=False,
                    overlay=False,
                    map_visible=False,
                    waiting=False,
                    active_inventory=False,
                )
                pipe.send(v.SyncRunContext(1, "fixture", False, False, flags))
                pipe.send(v.SetPreviewStream(True))
                pipe.send(v.RequestSample(1, False))
            elif isinstance(event, v.WorkerStatus) and event.last_error:
                raise RuntimeError(event.last_error)
            elif isinstance(event, v.Failed):
                raise RuntimeError(event.message)
            elif isinstance(event, v.PreviewFrameUpdated):
                slot = SharedMemory(name=event.shm_name)
                try:
                    assert max(event.width, event.height) == 640
                    assert any(slot.buf[: event.stride * event.height])
                    print("preview", event.width, event.height)
                finally:
                    slot.close()
                pipe.send(v.PreviewConsumed(event.seq))
                pipe.send(v.SetPreviewStream(False))
                preview = True
            elif isinstance(event, v.ObservationReady):
                assert event.epoch == 1 and event.seq > 0 and event.phase == "full"
                assert "_overlay_frame" not in event.observation
                print("observation", event.seq, event.observation["page"], len(v.encode(event)), "bytes")
                observed = True
        pipe.send(v.Shutdown())
        assert process.wait(10) == 0
    finally:
        job.Close()
        pipe.handle.Close()
        window.close()


if __name__ == "__main__":
    main()
