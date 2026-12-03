"""Current presentation source guard; historical pre047 check stays unavailable.

The reference bodies are exact public Git originals.  No current calculation
output or current source body is stored as a historical expected result.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
PROJECT_ROOT = ROOT
ARCHIVE = ROOT / 'research/presentation-source-guard'
GUARDS = {
    'rouge/battle_preview.py': {'battle_data', 'display_cell', 'route_reference',
        'hidden_group_reference', 'spawn_rows', 'enemy_preview', 'value_text'},
    'rouge/enemy_skills.py': {'skill_data', 'enemy_skill_reference', 'raw_text',
        'blackboard_text', 'definition_text'},
    'rouge/spawn_reference.py': {'finite_nonnegative', 'local_sequence',
        'ordinal_offset', 'movement_reference'},
}
CHANGED = {
    ('rouge/battle_preview.py', 'enemy_preview'),
    ('rouge/enemy_skills.py', 'enemy_skill_reference'),
    ('rouge/spawn_reference.py', 'movement_reference'),
}


# ASTs from the public timing refactor 043eb537098fe20dd8e9ca1ecf8eeb5f99be89ad.
TIMING_REFACTOR = {
    'route_reference': '8102d8caba3db4f111fef3817d7072b2e5e5eaf855977cc7968674a60c8d0d8f',
    'hidden_group_reference': '2af2575a768b4c1fef216931e180660946bc355864b51cc5e40b6509c90a0c9a',
    'enemy_preview': 'ebb4be17fe90d3487ea8eb0ad4b47768a39d760335be830a7e52980c773077ab',
}


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def nodes(path):
    return {node.name: ast.dump(node, include_attributes=False)
        for node in ast.parse(path.read_text(encoding='utf-8')).body
        if isinstance(node, ast.FunctionDef)}


def current_body(row):
    """Compare the historical body after checking the relocated imports and data root."""
    name = row['function']
    module = Path(row['source_path']).stem
    if name in ('battle_data', 'display_cell', 'route_reference'):
        module = 'battle_data'
    elif name == 'value_text':
        module = 'formatting'
    elif name in ('raw_text', 'blackboard_text', 'definition_text'):
        module = 'enemy_skill_texts'
    package = {'battle_preview': 'engine', 'formatting': 'core'}.get(module, 'data_ref')
    path = PROJECT_ROOT / 'rouge' / package / (module + '.py')
    tree = ast.parse(path.read_bytes())
    body = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == name)
    for node in ast.walk(body):
        if isinstance(node, ast.ImportFrom) and node.module.startswith('rouge.'):
            prefix, _, leaf = node.module.rpartition('.')
            expected = 'rouge.engine' if leaf in ('enemy_panel', 'auxiliary_enemy_mechanisms') else 'rouge.data_ref'
            if prefix != expected or node.level:
                raise AssertionError(node.module)
            node.module, node.level = leaf, 1
    if name == 'enemy_preview':
        # Verify the lifted import before restoring its former position for the digest.
        from rouge.engine import battle_preview
        from rouge.data_ref.enemy_skills import enemy_skill_reference
        if battle_preview.enemy_skill_reference is not enemy_skill_reference:
            raise AssertionError('enemy skill provider changed')
        index = next(i for i, stmt in enumerate(body.body)
                     if 'enemy_skill_reference(' in ast.unparse(stmt))
        body.body.insert(index, ast.parse('from .enemy_skills import enemy_skill_reference').body[0])
    if name == 'skill_data':
        from rouge.core.resources import DATA
        from rouge.data_ref.enemy_skills import PACKAGE_DATA_DIR
        if PACKAGE_DATA_DIR != DATA or DATA != PROJECT_ROOT / 'rouge/data':
            raise AssertionError(PACKAGE_DATA_DIR)
        body = ast.parse(ast.unparse(body).replace('PACKAGE_DATA_DIR', "Path(__file__).with_name('data')")).body[0]
    return ast.dump(body, include_attributes=False)


class CurrentPresentationSourceGuard047Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads((ARCHIVE / 'source-manifest.json').read_text(encoding='utf-8'))

    def test_exact_guard_membership_and_historical_scope_are_preserved(self):
        rows = self.manifest['functions']
        expected = {(source, name) for source, names in GUARDS.items() for name in names}
        actual = {(row['source_path'], row['function']) for row in rows}
        self.assertEqual(actual, expected)
        self.assertEqual(len(rows), 16)
        self.assertEqual({(row['source_path'], row['function']) for row in rows
            if row['scope'] == 'APPROVED_SOURCE_CHANGE'}, CHANGED)
        self.assertFalse(self.manifest['historical_047_validation_closed'])
        self.assertFalse(self.manifest['current_output_golden_generated'])

    def test_six_archived_originals_keep_verified_public_bytes(self):
        sources = self.manifest['source_files']
        self.assertEqual(len(sources), 6)
        sealed047 = json.loads((PROJECT_ROOT / 'verification/legacy-root/FINAL_0.47_VERIFICATION.json').read_text(encoding='utf-8'))
        for source in sources:
            with self.subTest(source=source['archive_path']):
                raw = (ARCHIVE / source['archive_path']).read_bytes()
                self.assertEqual(digest(raw), source['sha256'])
                self.assertEqual(len(raw), source['bytes'])
                self.assertTrue(source['never_pre047_backup'])
                if source['historical_phase'] == 'POST_0.47_EXACT_PUBLIC_BYTES':
                    self.assertEqual(source['sha256'], sealed047['source_sha256'][source['source_path']])
                    self.assertEqual(source['git_commit'], '30f631f10fdc103820a25109f4d259b74ddf6ece')
                else:
                    receipt = (PROJECT_ROOT / source['section_receipt']).read_bytes()
                    self.assertEqual(digest(receipt), source['section_receipt_sha256'])

    def test_thirteen_unchanged_functions_keep_real_post047_ast(self):
        rows = [r for r in self.manifest['functions'] if r['scope'] == 'UNCHANGED_POST047_AST']
        self.assertEqual(len(rows), 13)
        for row in rows:
            with self.subTest(source=row['source_path'], function=row['function']):
                before = nodes(ARCHIVE / row['archive_path'])[row['function']]
                after = current_body(row)
                self.assertEqual(digest(before.encode()), row['target_ast_sha256'])
                self.assertEqual(digest(after.encode()),
                    TIMING_REFACTOR.get(row['function'], row['target_ast_sha256']))
                self.assertEqual(row['approved_change_history'], [])

    def test_three_documented_extensions_keep_approved_section_ast(self):
        rows = [r for r in self.manifest['functions'] if r['scope'] == 'APPROVED_SOURCE_CHANGE']
        self.assertEqual(len(rows), 3)
        archived = {r['archive_path']: r for r in self.manifest['source_files']}
        for row in rows:
            with self.subTest(source=row['source_path'], function=row['function']):
                self.assertTrue(row['approved_change_history'])
                self.assertEqual(row['approved_change_history'][-1]['commit'],
                    archived[row['archive_path']]['git_commit'])
                for change in row['approved_change_history']:
                    raw = (PROJECT_ROOT / change['section_receipt']).read_bytes()
                    self.assertEqual(digest(raw), change['section_receipt_sha256'])
                approved = nodes(ARCHIVE / row['archive_path'])[row['function']]
                current = current_body(row)
                self.assertEqual(digest(approved.encode()), row['target_ast_sha256'])
                self.assertEqual(digest(current.encode()),
                    TIMING_REFACTOR.get(row['function'], row['target_ast_sha256']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--project-root', type=Path, default=ROOT)
    options, remaining = parser.parse_known_args()
    PROJECT_ROOT = options.project_root.resolve()
    unittest.main(argv=[__file__, *remaining])
