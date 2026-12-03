"""Compile checked public inputs. --check builds independently and compares the release."""
import argparse
from contextlib import closing
from hashlib import file_digest, sha256
from importlib import import_module
import json
from pathlib import Path
import sqlite3
import sys
from types import ModuleType
from tempfile import TemporaryDirectory
import zlib

import msgspec

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from rouge.core.resources import DATA
from rouge.data_ref.knowledge_store import KnowledgeStore, PACK_PIN, source_validation, tokens

SOURCES = Path(__file__).with_name('knowledge_sources.json')
SQL = """
CREATE TABLE meta(key TEXT PRIMARY KEY, value BLOB NOT NULL);
CREATE TABLE bundles(bundle_id TEXT PRIMARY KEY, schema TEXT NOT NULL, game_commit TEXT,
 manifest_sha256 TEXT NOT NULL, source_identity BLOB NOT NULL, provenance_msgpack BLOB NOT NULL);
CREATE TABLE records(bundle_id TEXT NOT NULL, kind TEXT NOT NULL, record_id TEXT NOT NULL,
 version_scope TEXT NOT NULL, title TEXT, payload_msgpack BLOB NOT NULL,
 PRIMARY KEY(kind,version_scope,record_id));
CREATE TABLE edges(src_kind TEXT NOT NULL,src_id TEXT NOT NULL,rel TEXT NOT NULL,
 dst_kind TEXT NOT NULL,dst_id TEXT NOT NULL,payload_msgpack BLOB,
 PRIMARY KEY(src_kind,src_id,rel,dst_kind,dst_id));
CREATE VIRTUAL TABLE search_fts USING fts5(kind UNINDEXED,record_id UNINDEXED,
 version_scope UNINDEXED,title,body_text,tags,tokenize='unicode61');
"""
encode = msgspec.msgpack.encode
Ext = msgspec.msgpack.Ext


def checked_bytes(root, name, digest, size=None):
    path = root / name
    if (not path.resolve().is_relative_to(root) or path.is_symlink()
            or any(p.is_symlink() for p in path.parents if root in p.parents)):
        raise ValueError(f'Invalid source path: {name}')
    raw = path.read_bytes()
    if (size is not None and len(raw) != size) or sha256(raw).hexdigest() != digest:
        raise ValueError(f'Source mismatch: {name}')
    return raw


def source_pins(document):
    """Collect both path-keyed inventories and nested historical file receipts."""
    if isinstance(document, list):
        for item in document:
            yield from source_pins(item)
    elif isinstance(document, dict):
        if 'sha256' in document:
            for field in ('file', 'path'):
                if isinstance(document.get(field), str):
                    yield document[field], document['sha256'], document.get('bytes')
        for name, item in document.items():
            if '/' in name and isinstance(item, dict) and 'sha256' in item:
                yield name, item['sha256'], item.get('bytes')
            yield from source_pins(item)


def compressed(value):
    return encode(Ext(3, zlib.compress(encode(value), 6)))


def packet_value(packet, shared):
    # Keep tuple identities and cross-bundle references without copying the full
    # battle and expansion tables into every child packet.
    def convert(value):
        ref = shared.get(id(value))
        if ref is not None:
            return Ext(2, ref.encode())
        if isinstance(value, dict):
            return {k: convert(v) for k, v in value.items()}
        if isinstance(value, list):
            return [convert(v) for v in value]
        if isinstance(value, tuple):
            return Ext(1, encode([convert(v) for v in value]))
        if isinstance(value, set):
            return Ext(4, encode(sorted(value)))
        return value
    return convert(packet)


def add_document(db, bundle, kind, key, title, value, body='', scope='public'):
    db.execute('INSERT INTO records VALUES(?,?,?,?,?,?)',
               (bundle, kind, key, scope, title, compressed(value)))
    db.execute('INSERT INTO search_fts VALUES(?,?,?,?,?,?)',
               (kind, key, scope, tokens(title), tokens(body), ''))


def compile_data(db, pins):
    names = {p.relative_to(ROOT).as_posix() for p in DATA.glob('*.json')
             if p.name != 'knowledge.manifest.json'}
    if names != set(pins):
        raise ValueError(f'Unreviewed data inventory: {sorted(names ^ set(pins))}')
    for name, digest in pins.items():
        data = json.loads(checked_bytes(ROOT, name, digest))
        key = Path(name).stem
        db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?)',
                   (name, 'json', None, digest, encode(digest), encode(name)))
        db.execute('INSERT INTO records VALUES(?,?,?,?,?,?)',
                   (name, 'data', key, 'public', key, compressed(data)))
        if key == 'catalog':
            operators = data['operators']
        elif key == 'operator-profiles':
            profiles = data['operators']
            profile_bundle = name
        elif key == 'current-event-directory':
            for row in data['rows']:
                add_document(db, name, 'event', row['id'], row['title'], row)
                for group in row['catalogue_groups']:
                    db.execute('INSERT INTO edges VALUES(?,?,?,?,?,?)',
                               ('event', row['id'], 'catalogue', 'group', group['id'], encode(group)))

    for actor, row in profiles.items():
        details = operators.get(actor, {})
        words = dict.fromkeys(row.get('aliases', []))
        groups = list(details.get('talents', []))
        groups.extend(skill['levels'] for skill in details.get('skills', []))
        for group in groups:
            for level in group:
                for field in ('name', 'description'):
                    if value := level.get(field):
                        words[value] = None
        add_document(db, profile_bundle, 'operator', actor, row['name'], row, ' '.join(words))


def verify_historical_reader(name, digest, current):
    filename = name + '.py'
    raw = checked_bytes(ROOT, 'research/knowledge-source-originals/' + filename + '.txt', digest)
    original = ModuleType('rouge.historical_' + name)
    original.__package__ = 'rouge.data_ref'
    original.__file__ = str(ROOT / 'rouge' / filename)
    # The archived readers import battle_data from its original module.
    # Adapt only that import after verifying the intact historical bytes.
    source = raw.replace(b'from .battle_preview import battle_data',
                         b'from .battle_data import battle_data')
    exec(compile(source, original.__file__, 'exec'), original.__dict__)
    previous = original._packet()
    if previous is None or encode(packet_value(previous, {})) != encode(packet_value(current, {})):
        raise ValueError(f'Historical reader differs: {name}')


def compile_packets(db, registry, historical_readers):
    from rouge.data_ref import expansion_reference
    manifests = {}
    verified = set()
    with source_validation(cache=True) as packets:
        for module_path, entry in registry.items():
            name = module_path.rsplit('.', 1)[1]
            module = import_module(module_path)
            manifest = json.loads(checked_bytes(ROOT, module.MANIFEST, module.MANIFEST_SHA256))
            commit = manifest.get('game_commit', manifest.get('current_commit'))
            if commit is not None and commit != expansion_reference.NEW_COMMIT:
                raise ValueError(f'Wrong revision: {name}')
            for path, digest, size in source_pins(manifest):
                historical = manifest.get('historical_recipe_code_sources', {}).get(path)
                if historical and historical['sha256'] == digest:
                    if path == 'rouge/event_named_reward_links.py':
                        path = 'research/remaining-runtime-guards-20261031/baseline/event_named_reward_links.py'
                    elif path in ('rouge/node_catalog.py', 'rouge/event_planning.py'):
                        path = 'research/runtime-reference-loaders-20261031/baseline/historical-299/' + path
                if path == 'rouge/node_rewards.py':
                    path = 'research/knowledge-source-originals/node_rewards.py.txt'
                if (path, digest, size) not in verified:
                    checked_bytes(ROOT, path, digest, size)
                    verified.add((path, digest, size))
            for field in ('primary_complete_table_build_check', 'primary_table_build_check'):
                if field in manifest:
                    pin = manifest[field]
                    checked_bytes(ROOT, 'research/p3-future-region-effects-300/game-topic-complete.json',
                                  pin['sha256'], pin['bytes'])
            if 'historical_compatibility_rebinding' in manifest:
                binding = manifest['historical_compatibility_rebinding']
                checked_bytes(ROOT, binding['original_manifest'], binding['original_sha256'])
            if name == 'spawn_candidates':
                for stage in module.STAGE_IDS:
                    packet = module._packet(stage)
                    if packet is None:
                        raise ValueError(f'Invalid spawn reference: {stage}')
                    selected = dict(stage=packet['stage'], expected_stage=packet['expected_stage'],
                                    battle={'source': packet['battle']['source']},
                                    manifest=Ext(2, name.encode()))
                    db.execute('INSERT INTO records VALUES(?,?,?,?,?,?)',
                               (name, 'spawn', stage, 'public', None, compressed(selected)))
                packets[name] = manifest
            elif name == 'named_reward_items':
                for event in module.EVENT_IDS:
                    packet = module._verified_packet(event)
                    if packet is None or (name in packets and packets[name] != packet):
                        raise ValueError(f'Invalid reward reference: {event}')
                    packets[name] = packet
            else:
                current = getattr(module, entry)()
                if current is None:
                    raise ValueError(f'Original validation failed: {name}')
                if name in historical_readers:
                    verify_historical_reader(name, historical_readers[name], current)
            manifests[name] = (module.MANIFEST_SHA256, manifest, commit)
        shared = {}
        for name, packet in packets.items():
            digest, manifest, commit = manifests[name]
            identity = packet.get('source_identity',packet.get('identity',digest)) if isinstance(packet,dict) else digest
            db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?)',
                       (name, manifest.get('schema',str(manifest.get('schema_version'))), commit, digest, compressed(packet_value(identity, {})), encode(manifest)))
            db.execute('INSERT INTO records VALUES(?,?,?,?,?,?)',
                       (name, 'packet', name, 'public', None, compressed(packet_value(packet, shared))))
            if isinstance(packet, dict):
                shared[id(packet)] = name
        for scope in ('baseline','current'):
            tables = expansion_reference._tables(packets['expansion_reference'][scope])
            for kind in ('stages','scenes','choices','relics','regions'):
                for key, row in tables[kind].items():
                    item = row.get('item') or row
                    title = item.get('name') or item.get('title') or key
                    body = ' '.join(v for v in item.values() if isinstance(v,str))
                    add_document(db,'expansion_reference',kind,key,title,row,body,scope)
    return packets


def compile_proofs(db, assets):
    from rouge.data_ref import panel_native_finalization as panel, sp_recovery_attribute_reference as recovery
    from rouge.data_ref import skill_data_cost_consensus_reference as joint
    from rouge.data_ref import public_archive, public_node_statistics
    from rouge.data_ref import enemy_portrait_supplement as portraits
    originals = 'research/knowledge-source-originals/'
    disabled = {}
    with source_validation():
        for name, digest in assets.items():
            raw = checked_bytes(ROOT, name, digest)
            db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?)',
                       (name, 'asset', None, digest, encode(digest), encode(name)))
            db.execute('INSERT INTO records VALUES(?,?,?,?,?,?)',
                       (name, 'asset', name, 'public', None, compressed(raw)))
        public_archive.load()
        public_node_statistics.load()
        book = json.loads(checked_bytes(ROOT, portraits.BOOK, portraits.BOOK_SHA256))
        for identity, expected in book['images'].items():
            if portraits.portrait({'id': identity}) != expected:
                raise ValueError(f'Invalid portrait binding: {identity}')
            db.execute('INSERT INTO records VALUES(?,?,?,?,?,?)',
                       (portraits.BOOK, 'portrait', identity, 'public', None, compressed(expected)))
        for name, path, digest, field in (
            ('panel_native_finalization', ROOT / panel.SOURCE, panel.SOURCE_SHA256, 'files'),
            ('sp_recovery_attribute_reference', recovery.SOURCE_DIRECTORY / 'source_manifest.json',
             recovery.MANIFEST_SHA256, 'files_sha256'),
        ):
            proof = json.loads(checked_bytes(ROOT, path.relative_to(ROOT), digest))
            for member, expected in proof[field].items():
                if member.startswith('rouge/') and member.endswith('.py'):
                    member = originals + Path(member).name + '.txt'
                checked_bytes(ROOT, member, expected)
            disabled[name] = 'Historical catalog.py differs from the active calculation source'
        for key, (filename, expected) in joint.DEPENDENCY_CORES.items():
            raw = checked_bytes(ROOT, originals + filename + '.txt', expected)
            checked_bytes(ROOT, 'rouge/data_ref/' + filename, joint.MIGRATED_CORES[key])
            historical = ModuleType('historical_' + key)
            historical.__file__ = str(ROOT / 'rouge' / filename)
            exec(compile(raw, historical.__file__, 'exec'), historical.__dict__)
            current = import_module('rouge.data_ref.' + Path(filename).stem)
            sample = historical.public_example()
            operation = Path(filename).stem
            if getattr(historical, operation)(sample) != getattr(current, operation)(sample):
                raise ValueError(f'Historical calculation differs: {key}')
        for name in ('skill_data_cost_reference', 'skill_cost_rounding_consensus',
                     'skill_sp_cost_reference', 'skill_sp_increment_reference',
                     'skill_data_cost_consensus_reference'):
            module = import_module('rouge.data_ref.' + name)
            proof = module.source_data()
            if not proof['valid']:
                raise ValueError(f'Invalid proof: {name}: {proof["status"]}')
            digest = module.MANIFEST_SHA256
            db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?)',
                       (name, 'cost-proof', None, digest, encode(digest), encode(proof)))
            db.execute('INSERT INTO records VALUES(?,?,?,?,?,?)',
                       (name, 'packet', name, 'public', None, compressed(proof)))
    return disabled


def build(directory):
    sources = json.loads(SOURCES.read_bytes())
    path = directory / 'knowledge.sqlite'
    with closing(sqlite3.connect(path)) as db:
        db.executescript(SQL)
        with db:
            db.execute('INSERT INTO meta VALUES(?,?)', ('version', b'1'))
            compile_data(db, sources['data'])
            disabled = compile_proofs(db, sources['assets'])
            packets = compile_packets(db, sources['validators'], sources['historical_readers'])
            bundles = dict(db.execute('SELECT bundle_id,manifest_sha256 FROM bundles'))
            db.execute("INSERT INTO search_fts(search_fts) VALUES('optimize')")
        db.execute('VACUUM')
    with path.open('rb') as stream:
        digest = file_digest(stream,'sha256').hexdigest()
    manifest = dict(version=1, source_base=sources['base'], sqlite_sha256=digest,
                    sqlite_bytes=path.stat().st_size, disabled=disabled,
                    bundles=bundles | dict.fromkeys(disabled))
    raw = (json.dumps(manifest, sort_keys=True, indent=2)+'\n').encode()
    (directory/'knowledge.manifest.json').write_bytes(raw)
    pin = directory/'knowledge.sha256'
    pin.write_bytes((sha256(raw).hexdigest()+'\n').encode())
    with closing(KnowledgeStore(directory,pin)) as reader:
        for name, expected in packets.items():
            actual = reader.packet(name,bundles[name])
            if encode(packet_value(actual, {})) != encode(packet_value(expected, {})):
                raise ValueError(f'Round-trip mismatch: {name}')
    print(len(bundles),'bundles,',path.stat().st_size,'bytes,',digest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    with TemporaryDirectory(dir=ROOT) as tmp:
        directory = Path(tmp)
        build(directory)
        for target in (DATA/'knowledge.sqlite', DATA/'knowledge.manifest.json', PACK_PIN):
            candidate = directory/target.name
            if args.check:
                if candidate.read_bytes() != target.read_bytes():
                    raise SystemExit(f'Outdated: {target.name}')
            else:
                candidate.replace(target)


if __name__ == '__main__':
    main()
