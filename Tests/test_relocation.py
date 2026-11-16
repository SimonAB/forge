"""Regression coverage for portable mutations without native metadata."""
import argparse
import importlib.machinery
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts/linux'))
import forge_sidecar
import forge_tags

forge = importlib.machinery.SourceFileLoader('forge_relocation_cli', str(ROOT / 'scripts/linux/forge')).load_module()

class RelocationTests(unittest.TestCase):
    def fixture(self, home):
        folder = home / 'projects/Demo'
        folder.mkdir(parents=True)
        (home / 'config.yaml').write_text("""project_roots: [projects]
board:
  columns:
    - {id: plan, name: Plan, tag: 'Plan 📐', colour: 4}
    - {id: watch, name: Watch, tag: 'Watch 👁️', colour: 2}
  meta_tags: [{id: urgent, tag: 'URGENT ⚠️'}]
project_tag: '🔥 Forge'
nexus: {sidecar_enabled: true}
""")
        state = forge_sidecar.KanbanSidecar(column='plan', workflow_tag=None,
            meta=('urgent',), assignees=('alice',), updated_at=forge_sidecar.now(), source='migrate', schema=2)
        forge_sidecar.save(folder, state)
        return folder, state

    def test_move_preserves_portable_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder, _ = self.fixture(home)
            with patch.dict(os.environ, FORGE_HOME=str(home)), patch.object(forge_tags, 'read_tags', return_value=[]), patch.object(forge_tags, 'write_tags'):
                forge.main(['move', 'Demo', 'Watch', '--json'])
            state = forge_sidecar.load(folder)
            self.assertEqual(state.column, 'watch')
            self.assertEqual(state.meta, ('urgent',))
            self.assertEqual(state.assignees, ('alice',))

    def test_conflict_blocks_every_writer(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder, state = self.fixture(home)
            original = forge_sidecar.path_for(folder).read_bytes()
            (folder / '.forge/kanban conflict.toml').write_text('schema = 2')
            with self.assertRaises(ValueError):
                forge_sidecar.save(folder, state)
            with patch.dict(os.environ, FORGE_HOME=str(home)), patch.object(forge_tags, 'read_tags', return_value=[]), patch.object(forge_tags, 'write_tags') as paint:
                with self.assertRaises(ValueError):
                    forge.main(['move', 'Demo', 'Watch'])
                paint.assert_not_called()
            self.assertEqual(original, forge_sidecar.path_for(folder).read_bytes())

    def test_invalid_state_is_not_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder, _ = self.fixture(home)
            forge_sidecar.path_for(folder).write_text('schema = 99\nmeta = []\nassignees = []')
            with self.assertRaises(ValueError):
                forge_sidecar.load(folder)

    def test_invalid_ids_never_paint(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            folder, state = self.fixture(home)
            invalid = forge_sidecar.KanbanSidecar(column='unknown', workflow_tag=None,
                meta=state.meta, assignees=(), updated_at=state.updated_at, source='migrate', schema=2)
            with self.assertRaises(ValueError):
                forge.tags_from_sidecar(['Unrelated'], invalid, forge.load_config(home))

if __name__ == '__main__':
    unittest.main()
