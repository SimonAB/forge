"""File-status commands must preserve content and unrelated filename text."""
import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/forge-file-status.py'
spec = importlib.util.spec_from_file_location('file_status_migration', ROOT / 'scripts/forge-file-status-migrate.py')
migration = importlib.util.module_from_spec(spec)
spec.loader.exec_module(migration)

class FileStatusTests(unittest.TestCase):
    def run_tool(self, *args):
        return subprocess.run([sys.executable, str(SCRIPT), *map(str,args)],capture_output=True,text=True)

    def test_existing_destination_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'report.txt';target=Path(tmp)/'report--sent.txt'
            source.write_text('original');target.write_text('keep me')
            result=self.run_tool('add',source,'sent')
            self.assertNotEqual(result.returncode,0)
            self.assertEqual(source.read_text(),'original')
            self.assertEqual(target.read_text(),'keep me')

    def test_migration_preserves_unknown_filename_suffixes(self):
        self.assertEqual(migration.destination(Path('/tmp/report--draft.txt'),['sent']),Path('/tmp/report--draft--sent.txt'))

    def test_symlink_source_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'original.txt';source.write_text('keep')
            link=Path(tmp)/'alias.txt';link.symlink_to(source)
            self.assertNotEqual(self.run_tool('add',link,'sent').returncode,0)
            self.assertTrue(source.exists())
            self.assertTrue(link.is_symlink())

    def test_add_remove_round_trip_preserves_content_and_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'report--draft.txt';source.write_text('keep')
            source.chmod(0o640)
            self.assertEqual(self.run_tool('add',source,'sent').returncode,0)
            target=source.with_name('report--draft--sent.txt')
            self.assertEqual(target.read_text(),'keep')
            self.assertEqual(target.stat().st_mode & 0o777,0o640)
            self.assertEqual(self.run_tool('remove',target,'sent').returncode,0)
            self.assertEqual(source.read_text(),'keep')

    def test_preview_cannot_rename_forge_state(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp)/'.forge/kanban.toml';source.parent.mkdir();source.write_text('schema = 2')
            preview=Path(tmp)/'preview.json';preview.write_text(json.dumps({'changes':[{'path':str(source),'destination':str(source.with_name('kanban--sent.toml')),'status':'ready'}]}))
            result=subprocess.run([sys.executable,str(ROOT/'scripts/forge-file-status-migrate.py'),'--apply-preview',str(preview)],capture_output=True)
            self.assertNotEqual(result.returncode,0)
            self.assertTrue(source.exists())

if __name__=='__main__':unittest.main()
