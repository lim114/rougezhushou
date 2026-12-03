"""One verified, read-only database per reader thread. Never consult source files here."""
from contextlib import contextmanager
from contextvars import ContextVar
from functools import lru_cache, wraps
from hashlib import file_digest, sha256
import json
from pathlib import Path
import re
import sqlite3
from threading import local
import zlib

import msgspec

from ..core.resources import DATA, PACKAGE

CJK = re.compile(r'[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]')
PACK_PIN = Path(__file__).with_name('knowledge.sha256')
_table_caches = []


def _clear_tables():
    for table in _table_caches:
        table.cache_clear()


def tokens(text):
    return CJK.sub(r' \g<0> ', text)


def fingerprint(path):
    info = path.stat()
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


class KnowledgeStore:
    def __init__(self, directory=DATA, pin=PACK_PIN):
        self.database = directory / 'knowledge.sqlite'
        self.manifest = directory / 'knowledge.manifest.json'
        self.pin = pin
        self.connection = None
        self.identity = None
        self.bundles = {}

    def _disconnect(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    def close(self):
        self._disconnect()
        if self.identity is not None:
            _clear_tables()
        self.identity = None
        self.bundles = {}

    def _identity(self):
        return tuple(fingerprint(p) for p in (self.database, self.manifest, self.pin))

    def refresh_reference(self, bundle_id=None, digest=None):
        try:
            identity = self._identity()
            if identity != self.identity:
                self.close()
                raw = self.manifest.read_bytes()
                if sha256(raw).hexdigest() != self.pin.read_text('ascii').strip():
                    return None
                manifest = json.loads(raw)
                if manifest['version'] != 1 or identity[0][2] != manifest['sqlite_bytes']:
                    return None
                with self.database.open('rb') as stream:
                    if file_digest(stream, 'sha256').hexdigest() != manifest['sqlite_sha256']:
                        return None
                self.bundles = manifest['bundles']
            pinned = self.bundles.get(bundle_id)
            available = bundle_id is None or (pinned and (digest is None or pinned == digest))
            if self.connection is None and (available or identity != self.identity):
                uri = self.database.resolve().as_uri() + '?mode=ro&immutable=1'
                self.connection = sqlite3.connect(uri, uri=True)
                if self.identity != identity:
                    actual = dict(self.connection.execute('SELECT bundle_id, manifest_sha256 FROM bundles'))
                    enabled = {k: v for k, v in self.bundles.items() if v is not None}
                    if actual != enabled:
                        self.close()
                        return None
                if identity != self._identity():
                    self.close()
                    return None
                self.identity = identity
            if not available:
                # Release the handle, retaining only the verified file identity
                # and manifest so disabled partitions do not force repeated hashing.
                self._disconnect()
            return self.connection
        except (OSError, ValueError, KeyError, sqlite3.DatabaseError):
            self.close()
            return None

    def provenance(self, name, digest):
        db = self.refresh_reference(name, digest)
        if db is None:
            return None
        row = db.execute('SELECT provenance_msgpack FROM bundles WHERE bundle_id=?', (name,)).fetchone()
        return self._decode(row[0])

    def record(self, kind, record_id, version_scope='public', *, bundle=None, digest=None):
        db = self.refresh_reference(bundle, digest)
        if db is None:
            return None
        row = db.execute('SELECT payload_msgpack,bundle_id FROM records WHERE kind=? AND version_scope=? AND record_id=?',
                         (kind, version_scope, record_id)).fetchone()
        if row is None or (bundle is not None and row[1] != bundle):
            return None
        return self._decode(row[0])

    def _decode(self, raw):
        def extension(code, data):
            if code == 1:
                return tuple(self._decode(data))
            if code == 2:
                return self._packet(bytes(data).decode())
            if code == 3:
                return self._decode(zlib.decompress(data))
            if code == 4:
                return set(self._decode(data))
            raise ValueError('Unknown knowledge encoding')
        return msgspec.msgpack.decode(raw, ext_hook=extension)

    def _packet(self, name):
        row = self.connection.execute("SELECT payload_msgpack FROM records WHERE kind='packet' AND version_scope='public' AND record_id=?", (name,)).fetchone()
        return self._decode(row[0]) if row else None

    def packet(self, name, digest):
        if self.refresh_reference(name, digest) is None:
            return None
        return self._packet(name)

    def search(self, text, limit=40):
        db = self.refresh_reference()
        if db is None:
            return None
        if not text.strip():
            return []
        phrase = ' '.join('"' + tokens(word).replace('"', '""') + '"' for word in text.split())
        rows = db.execute("""SELECT r.kind,r.record_id,r.version_scope,r.title
            FROM search_fts AS f JOIN records AS r USING(kind,record_id,version_scope)
            WHERE search_fts MATCH ?
            ORDER BY (r.title=?) DESC, instr(r.title,?)>0 DESC, rank, r.kind,r.record_id,r.version_scope
            LIMIT ?""", (phrase, text, text, limit))
        return [dict(zip(('kind','record_id','version_scope','title'), row)) for row in rows]


_threads = local()


def store():
    if not hasattr(_threads, 'store'):
        _threads.store = KnowledgeStore()
    return _threads.store


# Only the compiler and source-contract tests enter this scope. Missing packs stay unavailable.
_sources = ContextVar('knowledge_sources', default=None)


def validating_sources():
    return _sources.get() is not None


def cached_table(load):
    """Keep hot calculation lookups in memory until a reference refresh changes the pack."""
    cached = lru_cache(maxsize=1)(load)
    _table_caches.append(cached)
    return cached


def data_json(key):
    """Read a required public table. Only the builder uses the original JSON."""
    if validating_sources():
        return json.loads((DATA / (key + '.json')).read_bytes())
    value = store().record('data', key)
    if value is None:
        raise FileNotFoundError(f'资料包不可用或缺少资料表 {key}')
    return value


def public_bytes(path):
    """Read distributed public snapshots from the pack and user-selected caches from disk."""
    path = Path(path)
    root = PACKAGE.parent
    if validating_sources() or not path.is_relative_to(root / 'research'):
        return path.read_bytes()
    result = store().record('asset', path.relative_to(root).as_posix())
    if result is None:
        raise FileNotFoundError(path)
    return result


@contextmanager
def source_validation(cache=False):
    switching = not validating_sources()
    if switching:
        _clear_tables()
    results = {} if cache else False
    token = _sources.set(results)
    try:
        yield results
    finally:
        _sources.reset(token)
        if switching:
            _clear_tables()


def compiled(digest):
    def decorate(validate):
        name = validate.__module__.split('.')[-1]

        @wraps(validate)
        def read(*args, **kwargs):
            results = _sources.get()
            if results is not None:
                if results is False or args or kwargs:
                    return validate(*args, **kwargs)
                if name not in results:
                    results[name] = validate()
                return results[name]
            return store().packet(name, digest)
        return read
    return decorate
