import json
from importlib import import_module
from pathlib import Path
import shutil
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import msgspec

from rouge.data_ref import current_cave
from rouge.core.json_eq import same
from rouge.core.resources import DATA
from rouge.core import vision_protocol as protocol
from rouge.data_ref.knowledge_store import KnowledgeStore, PACK_PIN
from scripts import build_knowledge_pack as compiler


class KnowledgeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.reader = KnowledgeStore(self.root, self.root / PACK_PIN.name)
        self.addCleanup(self.reader.close)
        for source in (DATA/'knowledge.sqlite', DATA/'knowledge.manifest.json', PACK_PIN):
            shutil.copyfile(source, self.root / source.name)

    def test_short_chinese_queries_return_the_matching_record_after_vacuum(self):
        for query, expected in [('中介','临时中介所'), ('酒神','酒神'), ('望','望')]:
            with self.subTest(query=query):
                hit = self.reader.search(query)[0]
                self.assertEqual(hit['title'], expected)
                value = self.reader.record(hit['kind'],hit['record_id'],hit['version_scope'])
                self.assertEqual(value.get('name') or value.get('title'), expected)
        self.assertEqual(self.reader.search('" OR *'), [])
        for query in ('酒神 损伤', '损伤  酒神', '酒神\t损伤'):
            self.assertEqual(self.reader.search(query)[0]['record_id'], 'char_1042_phatm2')
        self.assertEqual(self.reader.search('酒神 不存在的词条'), [])

    def test_read_only_without_sidecars(self):
        before = set(self.root.iterdir())
        db = self.reader.refresh_reference()
        with self.assertRaisesRegex(sqlite3.OperationalError, 'readonly'):
            db.execute('DELETE FROM bundles')
        self.assertEqual(set(self.root.iterdir()), before)
        for name in ('missing', 'panel_native_finalization', 'sp_recovery_attribute_reference'):
            self.assertIsNone(self.reader.refresh_reference(name))
            self.assertIsNone(self.reader.connection)

    def test_bad_manifest_closes_warm_connection_then_recovers(self):
        db = self.reader.refresh_reference()
        original = self.reader.manifest.read_bytes()
        changed = json.loads(original)
        changed['bundles']['current_cave'] = None
        self.reader.manifest.write_text(json.dumps(changed), encoding='utf8')
        self.assertIsNone(self.reader.search('望'))
        with self.assertRaises(sqlite3.ProgrammingError):
            db.execute('SELECT 1')
        self.reader.manifest.write_bytes(original)
        self.assertEqual(self.reader.search('望')[0]['title'], '望')

    def test_disabled_partition_releases_connection_without_rehashing_same_files(self):
        from hashlib import file_digest
        with patch('rouge.data_ref.knowledge_store.file_digest', wraps=file_digest) as digest:
            for _ in range(3):
                self.assertIsNotNone(self.reader.refresh_reference('current_cave'))
                self.assertIsNone(self.reader.refresh_reference('panel_native_finalization'))
                self.assertIsNone(self.reader.connection)
            self.assertEqual(digest.call_count, 1)
        self.reader.pin.write_text('invalid', encoding='ascii')
        self.assertIsNone(self.reader.refresh_reference('current_cave'))

    def test_disabled_historical_results_stay_unavailable_in_player_build(self):
        from rouge.data_ref import panel_native_finalization, sp_recovery_attribute_reference
        self.assertIsNone(panel_native_finalization.source_data())
        self.assertFalse(sp_recovery_attribute_reference.source_data()['valid'])

    def test_refresh_evicts_hot_calculation_tables_and_reloads_after_repair(self):
        from rouge.data_ref.catalog import catalog
        catalog.cache_clear()
        self.addCleanup(catalog.cache_clear)
        with patch('rouge.data_ref.knowledge_store.store', return_value=self.reader):
            original = catalog()
            self.assertIs(catalog(), original)
            self.reader.manifest.unlink()
            self.assertIsNone(self.reader.refresh_reference())
            with self.assertRaises(FileNotFoundError):
                catalog()
            shutil.copyfile(DATA/'knowledge.manifest.json', self.reader.manifest)
            self.assertEqual(catalog(), original)

    def test_refresh_withdraws_real_card_and_restores_after_repair(self):
        from PySide6.QtWidgets import QApplication
        from rouge.ui.current_cave_view import CurrentCavePanel
        gui = QApplication.instance() or QApplication([])
        with patch('rouge.data_ref.knowledge_store.store',return_value=self.reader):
            panel = CurrentCavePanel()
            self.addCleanup(panel.close)
            self.assertIsNotNone(panel.result)
            self.reader.manifest.unlink()
            panel.refresh_reference()
            self.assertIsNone(panel.result)
            self.assertIsNone(panel.document)
            self.assertIn(current_cave.UNAVAILABLE,panel.notice.text())
            shutil.copyfile(DATA/'knowledge.manifest.json',self.reader.manifest)
            panel.refresh_reference()
            self.assertIsNotNone(panel.result)
            gui.processEvents()

    def test_database_corruption_and_loss(self):
        self.assertIsNotNone(self.reader.refresh_reference())
        with self.reader.database.open('r+b') as stream:
            stream.write(b'broken')
        self.assertIsNone(self.reader.search('中介'))
        self.reader.database.unlink()
        self.assertIsNone(self.reader.record('data','catalog'))

    def test_compiler_rejects_changed_manifest_and_member_at_same_size(self):
        name = current_cave.MANIFEST
        source = Path(current_cave.ROOT)
        members = json.loads((source / name).read_bytes())['files']
        member = next(iter(members))
        for relative in (name, member):
            target = self.root / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / relative, target)
        with patch.object(compiler, 'ROOT', self.root):
            for relative in (name, member):
                with self.subTest(relative=relative):
                    target = self.root / relative
                    raw = target.read_bytes()
                    target.write_bytes(b'!' + raw[1:])
                    with self.assertRaisesRegex(ValueError, 'Source mismatch: ' + relative):
                        compiler.compile_packets(None, {current_cave.__name__: 'packet'}, {})
                    target.write_bytes(raw)

    def test_compiler_rejects_modified_and_missing_manifest_pinned_builders(self):
        validators = json.loads(compiler.SOURCES.read_bytes())['validators']
        builders = {
            'choice_recruitment_results': 'build_choice_recruitment_results_290.py',
            'event_named_reward_links': 'build_event_named_reward_links_289.py',
            'peace_guardian_results': 'build_peace_guardian_results_291.py',
            'resting_corner_results': 'build_resting_corner_results_293.py',
            'stage_entry_reference': 'build_stage_entry_configuration_296.py',
        }
        original_check = compiler.checked_bytes
        for module, builder in builders.items():
            qualified = 'rouge.data_ref.' + module
            registry = {qualified: validators[qualified]}
            relative = 'scripts/' + builder
            target = self.root / relative
            target.parent.mkdir(exist_ok=True)
            raw = (compiler.ROOT / relative).read_bytes()

            def check_selected(root, name, digest, size=None):
                return original_check(self.root if name == relative else root, name, digest, size)

            with patch.object(compiler, 'checked_bytes', side_effect=check_selected):
                with self.subTest(builder=builder, failure='modified'):
                    target.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
                    with self.assertRaisesRegex(ValueError, 'Source mismatch: ' + relative):
                        compiler.compile_packets(None, registry, {})
                with self.subTest(builder=builder, failure='missing'):
                    target.unlink()
                    with self.assertRaises(FileNotFoundError) as missing:
                        compiler.compile_packets(None, registry, {})
                    self.assertEqual(Path(missing.exception.filename), target)

    def test_installed_readers_match_original_generated_results(self):
        sources = json.loads(compiler.SOURCES.read_bytes())
        for name, digest in sources['historical_readers'].items():
            with self.subTest(name=name):
                current = import_module('rouge.data_ref.' + name)._packet()
                compiler.verify_historical_reader(name, digest, current)

    def test_same_timestamp_replacement_withdraws_and_reopens(self):
        import os
        self.assertIsNotNone(self.reader.refresh_reference())
        target = self.reader.manifest
        original = target.read_bytes()
        stamp = target.stat().st_mtime_ns
        other = self.root / 'replacement'
        other.write_bytes(b'!' + original[1:])
        os.utime(other, ns=(stamp, stamp))
        other.replace(target)
        self.assertIsNone(self.reader.search('望'))
        self.assertIsNone(self.reader.connection)
        target.write_bytes(original)
        self.assertEqual(self.reader.search('望')[0]['title'], '望')

    def test_strict_nested_identity(self):
        self.assertFalse(same({True:1},{1:1}))
        self.assertFalse(same({1:1},{1:1}))
        self.assertFalse(same({'x':[1]}, {'x':[True]}))
        self.assertFalse(same({'x':(1,)}, {'x':[1]}))
        self.assertTrue(same({'x':(1,), 'y':None},{'y':None, 'x':(1,)}))

    def test_wire_round_trip_keeps_sample_identity(self):
        event = protocol.ObservationReady(1,2,3,4,'preview',5.5,True,{'page':'地图'})
        command = protocol.BindGameWindow(7,8,9)
        for value, kind in ((event, protocol.VisionEvent),(command, protocol.VisionCommand)):
            self.assertEqual(msgspec.msgpack.decode(msgspec.msgpack.encode(value),type=kind),value)
