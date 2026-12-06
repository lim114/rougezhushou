from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication, QDialogButtonBox, QLineEdit

from rouge.engine.personal_statistics import statistics
from rouge.engine.statistics_samples import sample_rows
from rouge.ui.player_history_store import RunHistoryStore
from rouge.ui.player_replay import ReplayPanel
from rouge.ui.player_replay_archive import imported_inventory_text, open_session
from rouge.ui.run_share import decode_share, encode_share


class SettlementTests(unittest.TestCase):
    def test_archive_metadata_is_independent_and_stats_are_opt_in(self):
        with TemporaryDirectory() as folder:
            store = RunHistoryStore(Path(folder))
            state = {'id': 'run-484', 'resources': {'valuation': {'value': 17, 'captured_at': 10}}}
            archive = store.archive(state)
            original = archive.read_bytes()
            metadata = {'outcome': 'failed', 'score': 2100, 'real_domain': 0, 'seed': 'AB12-34'}
            store.save_settlement(archive, metadata)
            records, issues = store.records()
            self.assertEqual(issues, [])
            self.assertEqual(archive.read_bytes(), original)
            self.assertEqual(records[0]['state'], state)
            self.assertEqual(records[0]['settlement'], metadata)
            actual = statistics(records)
            self.assertEqual(actual['measures']['valuation']['mean'], 17)
            self.assertIsNone(actual['measures']['score']['mean'])
            self.assertIn('当前未纳入', sample_rows(records, 'score')[0]['reason'])
            manual = statistics(records, include_manual=True)
            self.assertEqual(manual['measures']['score']['mean'], 2100)
            self.assertEqual(manual['measures']['real_domain']['mean'], 0)
            self.assertEqual(sample_rows(records, 'real_domain', include_manual=True)[0]['reason'], '手动记录')

            with self.assertRaises(ValueError):
                store.save_settlement(archive, {'score': True})
            self.assertEqual(store.records()[0][0]['settlement'], metadata)
            archive.with_suffix('.settlement').write_text('{}')
            records, issues = store.records()
            self.assertEqual(len(issues), 1)
            self.assertEqual(records[0]['state'], state)
            self.assertNotIn('settlement', records[0])

    def test_share_uses_explicit_manual_provenance_and_keeps_unread_separate(self):
        state = {'id': 'local-only', 'seed': 'PRIVATE', 'resources': {'valuation': {'value': 0, 'captured_at': 10}}}
        legacy = decode_share(encode_share(state))['run']['summary']
        self.assertIsNone(legacy['seed'])
        self.assertNotIn('settlement_source', legacy)
        exported = encode_share(state, settlement={'score': 0, 'seed': 'AB1234'})
        share = decode_share(exported)
        summary = share['run']['summary']
        self.assertEqual(summary['score'], 0)
        self.assertEqual(summary['valuation'], 0)
        self.assertEqual(summary['valuation_source'], 'screen_read')
        self.assertEqual(summary['settlement_source'], 'manual_note')
        self.assertNotIn('real_domain', summary)
        self.assertNotIn(b'PRIVATE', exported)
        self.assertIn('结算分 0（手动记录）', imported_inventory_text(share))
        self.assertIn('实托邦未读到', imported_inventory_text(share))
        state['resources']['valuation'].pop('captured_at')
        self.assertNotIn('valuation', decode_share(encode_share(state))['run']['summary'])
        with self.assertRaises(ValueError):
            encode_share(state, settlement={'seed': 'C:/Users/private'})

    def test_archived_replay_draft_stays_local_and_visible_after_save(self):
        app = QApplication.instance() or QApplication([])
        with TemporaryDirectory() as folder:
            path = Path(folder)
            store = RunHistoryStore(path / 'run-history')
            store.archive({'id': 'finished-484', 'resources': {'valuation': {'value': 12, 'captured_at': 10}}})
            current = {'id': 'active', 'history': []}
            panel = ReplayPanel(SimpleNamespace(state=current, file=path / 'run.json'))
            self.assertTrue(panel.settlement_button.isHidden())
            open_session(panel, 'archive:finished-484')
            self.assertFalse(panel.settlement_button.isHidden())

            def save():
                dialog = app.activeModalWidget()
                score = next(widget for widget in dialog.findChildren(QLineEdit)
                             if widget.accessibleName() == '结算分')
                score.setText('42')
                dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save).click()

            QTimer.singleShot(0, save)
            panel.settlement_button.click()
            self.assertIn('结算分 42（手动记录）', panel.reading_label.text())
            self.assertIsNone(panel.statistics.result['measures']['score']['mean'])
            panel.statistics.include_manual.setChecked(True)
            self.assertEqual(panel.statistics.result['measures']['score']['mean'], 42)
            self.assertEqual(current, {'id': 'active', 'history': []})
            panel.close()
