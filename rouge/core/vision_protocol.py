"""Typed messages shared by the desktop and its local recognition process."""

import struct
from typing import Any

import msgspec


class ConfigureWorker(msgspec.Struct, tag=True):
    recognition_mode: str
    gpu_ocr: bool
    prioritize_scene_changes: bool
    backend: str | None = None


class BindGameWindow(msgspec.Struct, tag=True):
    hwnd: int
    pid: int
    epoch: int


class UnbindGameWindow(msgspec.Struct, tag=True):
    epoch: int


class SyncRunContext(msgspec.Struct, tag=True):
    epoch: int
    run_id: str
    inventory_visible: bool
    whole_page_visible: bool
    config_snapshot: dict


class RequestSample(msgspec.Struct, tag=True):
    epoch: int
    automatic: bool


class InspectHover(msgspec.Struct, tag=True):
    request_id: int
    epoch: int
    phys_x: int
    phys_y: int
    request: dict


class SetPreviewStream(msgspec.Struct, tag=True):
    enabled: bool
    max_width: int = 640


class PreviewConsumed(msgspec.Struct, tag=True):
    seq: int


class Shutdown(msgspec.Struct, tag=True):
    pass


class WorkerReady(msgspec.Struct, tag=True):
    backend: str
    warmup_ms: float


class WorkerInitializationFailed(msgspec.Struct, tag=True):
    message: str


class ObservationReady(msgspec.Struct, tag=True):
    epoch: int
    generation: int
    seq: int
    job_id: int
    phase: str
    captured_at: float
    current_map_preview: bool
    observation: dict
    shop_png: bytes | None = None


class BusyGoldReady(msgspec.Struct, tag=True):
    epoch: int
    generation: int
    run_id: str
    seq: int
    gold: int | None
    record: dict | None


class HoverMatched(msgspec.Struct, tag=True):
    request_id: int
    epoch: int
    payload: dict | None


class PreviewFrameUpdated(msgspec.Struct, tag=True):
    captured_at: float
    shm_name: str
    width: int
    height: int
    stride: int
    seq: int
    epoch: int
    generation: int


class WorkerStatus(msgspec.Struct, tag=True):
    busy: bool
    competing_jobs: int
    last_error: str | None
    epoch: int
    stats: dict
    target: dict | None


class Started(msgspec.Struct, tag=True):
    epoch: int
    generation: int
    seq: int
    job_id: int
    preferred: bool
    names: bool


class Failed(msgspec.Struct, tag=True):
    epoch: int
    generation: int
    seq: int
    job_id: int
    message: str


class Partial(msgspec.Struct, tag=True):
    epoch: int
    generation: int
    seq: int
    job_id: int
    captured_at: float
    kind: str
    value: Any


class OverlayReady(msgspec.Struct, tag=True):
    epoch: int
    generation: int
    run_id: str
    captured_at: float
    current_at: float
    target: dict
    rect: list
    shape: list
    points: list
    diagnostics: dict


class Wake(msgspec.Struct, tag=True):
    epoch: int
    delay: int


VisionCommand = (
    ConfigureWorker
    | BindGameWindow
    | UnbindGameWindow
    | SyncRunContext
    | RequestSample
    | InspectHover
    | SetPreviewStream
    | PreviewConsumed
    | Shutdown
)
VisionEvent = (
    WorkerReady
    | WorkerInitializationFailed
    | ObservationReady
    | BusyGoldReady
    | HoverMatched
    | PreviewFrameUpdated
    | WorkerStatus
    | Started
    | Failed
    | Partial
    | OverlayReady
    | Wake
)
commands = msgspec.msgpack.Decoder(VisionCommand)
events = msgspec.msgpack.Decoder(VisionEvent)
length = struct.Struct(">I")


def encode(message):
    body = msgspec.msgpack.encode(message)
    return length.pack(len(body)) + body


def receive(read, decoder):
    def exact(size):
        chunks = []
        while size:
            chunk = read(size)
            if not chunk:
                raise EOFError
            chunks.append(chunk)
            size -= len(chunk)
        return b"".join(chunks)

    (size,) = length.unpack(exact(length.size))
    return decoder.decode(exact(size))
