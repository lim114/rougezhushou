"""Run-scoped shop PNGs, kept outside the run's serializable state."""

from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import re
from shutil import rmtree
from threading import Lock


@dataclass(frozen=True)
class ShopImage:
    path: Path
    captured_at: float
    kind: str
    items: tuple[dict, ...]


class ShopImages:
    def __init__(self, root, run_id, *, clean_inactive=True):
        self.root = root
        self._lock = Lock()
        self.activate(run_id, clean_inactive=clean_inactive)

    def activate(self, run_id, *, clean_inactive=True):
        folder = self.root / sha256(run_id.encode()).hexdigest()
        # Serialize deletion with background writers so an old completion cannot
        # recreate its directory after a new run removes it.
        with self._lock:
            self._run_id, self._folder, self._records = run_id, folder, ()
            self.cleanup_errors = []
            if clean_inactive and self.root.exists():
                try:
                    root = self.root.resolve()
                    for other in self.root.iterdir():
                        if other == folder or not re.fullmatch('[0-9a-f]{64}', other.name):
                            continue
                        try:
                            if other.is_dir() and other.resolve() == root / other.name:
                                rmtree(other)
                        except OSError as error:
                            self.cleanup_errors.append(str(error))
                except OSError as error:
                    self.cleanup_errors.append(str(error))
            records = []
            for path in folder.glob('*.png'):
                captured_at, kind, items = json.loads(path.with_suffix('.json').read_text('utf-8'))
                records.append(ShopImage(path, captured_at, kind, tuple(items)))
            self._records = tuple(sorted(records, key=lambda record: record.captured_at))

    def records(self):
        # Published tuples never change in place. Readers do not wait for PNG I/O.
        return self._records

    def save(self, run_id, captured_at, png, items, kind='', *, zone_id=None):
        with self._lock:
            if run_id != self._run_id:
                return None
            self._folder.mkdir(parents=True, exist_ok=True)
            # Keep the first original for a shelf. Hover/cursor changes do not
            # generate new snapshots when the ordered read names and prices agree.
            basis = items if items else sha256(png).hexdigest()
            shelf = json.dumps((zone_id, kind, basis), ensure_ascii=False, sort_keys=True)
            key = sha256(shelf.encode()).hexdigest()
            path = self._folder / (key + '.png')
            if any(record.path == path for record in self._records):
                return None
            record = ShopImage(path, captured_at, kind, tuple(items))
            metadata = json.dumps((captured_at, kind, items), ensure_ascii=False).encode('utf-8')
            for target, payload in ((path.with_suffix('.json'), metadata), (path, png)):
                temporary = target.with_suffix(target.suffix + '.pending')
                try:
                    temporary.write_bytes(payload)
                    temporary.replace(target)
                finally:
                    temporary.unlink(missing_ok=True)
            self._records = tuple(sorted((*self._records, record), key=lambda row: row.captured_at))
            return record
