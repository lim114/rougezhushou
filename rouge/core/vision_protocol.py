"""Tagged messages for the UI and vision worker. Times are capture times."""
import msgspec


class ConfigureWorker(msgspec.Struct, tag=True):
    recognition_mode: str
    gpu_ocr: bool
    prioritize_scene_changes: bool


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


class SetPreviewStream(msgspec.Struct, tag=True):
    enabled: bool
    max_width: int = 640


class Shutdown(msgspec.Struct, tag=True):
    pass


VisionCommand = (ConfigureWorker | BindGameWindow | UnbindGameWindow | SyncRunContext
                 | RequestSample | InspectHover | SetPreviewStream | Shutdown)


class WorkerReady(msgspec.Struct, tag=True):
    backend: str
    warmup_ms: float


class ObservationReady(msgspec.Struct, tag=True):
    epoch: int
    generation: int
    seq: int
    job_id: int
    phase: str
    captured_at: float
    current_map_preview: bool
    observation: dict


class BusyGoldReady(msgspec.Struct, tag=True):
    epoch: int
    generation: int
    run_id: str
    seq: int
    gold: int


class HoverMatched(msgspec.Struct, tag=True):
    request_id: int
    epoch: int
    payload: dict | None


class PreviewFrameUpdated(msgspec.Struct, tag=True):
    shm_name: str
    width: int
    height: int
    stride: int
    seq: int


class WorkerStatus(msgspec.Struct, tag=True):
    busy: bool
    competing_jobs: int
    last_error: str | None


VisionEvent = WorkerReady | ObservationReady | BusyGoldReady | HoverMatched | PreviewFrameUpdated | WorkerStatus
