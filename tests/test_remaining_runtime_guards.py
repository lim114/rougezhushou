"""Source-data separation preserves every captured public result and data guard."""
from pathlib import Path
from hashlib import sha256
import json,unittest
from tests.reference_guard_cases import MODELS,cases,normalize,builder_reads

ROOT=Path(__file__).resolve().parents[1]
RECORD=ROOT/'verification/maintenance/remaining-runtime-guards-20261031/candidate-probe.json'


def recorded_name(module_name):
    return 'rouge.' + module_name.rsplit('.', 1)[-1]


class RemainingRuntimeGuardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.record=json.loads(RECORD.read_bytes())

    def test_all_original_nonprogram_runtime_bytes_and_historical_provenance_are_kept(self):
        for model, _ in MODELS:
            with self.subTest(module=model.__name__):
                old = self.record['old_bindings'][recorded_name(model.__name__)]
                raw = (ROOT / old['path']).read_bytes()
                self.assertEqual(sha256(raw).hexdigest(), old['sha256'])
                original = json.loads(raw)
                manifest = json.loads((ROOT / model.MANIFEST).read_bytes())
                expected = {name: pin for name, pin in original.get('runtime_files', original['files']).items()
                            if not name.endswith('.py')}
                self.assertEqual(manifest.get('runtime_files', manifest['files']), expected)
                self.assertEqual(manifest['historical_recipe_manifest']['sha256'], old['sha256'])
                self.assertTrue(manifest['historical_recipe_code_sources'])
                for name, pin in expected.items():
                    raw = (ROOT / name).read_bytes()
                    self.assertEqual((len(raw), sha256(raw).hexdigest()), (pin['bytes'], pin['sha256']), name)

    def test_all_255_captured_source_and_public_results_match_after_actual_promotion(self):
        actual = cases()
        # The receipt predates the package split. Its packet keys identify the
        # same modules by their former flat names. All packet values stay intact.
        actual['source_packets'] = {recorded_name(name): packet
                                    for name, packet in actual['source_packets'].items()}
        self.assertEqual({key: len(value) for key, value in actual.items()}, self.record['case_counts'])
        for key, value in actual.items():
            with self.subTest(group=key):
                self.assertEqual(sha256(normalize(value, self.record)).hexdigest(),
                                 self.record['normalized_output_sha256'][key])

    def test_installed_packets_do_not_read_build_scripts(self):
        reads = builder_reads(ROOT, self.record)
        self.assertTrue(reads)
        self.assertFalse({name: count for name, count in reads.items() if count})

if __name__=='__main__':unittest.main()
