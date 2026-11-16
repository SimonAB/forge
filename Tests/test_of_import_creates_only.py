"""The explicit creates-only import mode must not move existing SP tasks."""
import contextlib
import importlib.util
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('of_import_creates_only', ROOT/'scripts/of-to-sp.py')
module=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=module
spec.loader.exec_module(module)

class CreatesOnlyTests(unittest.TestCase):
    def test_creates_only_leaves_previously_imported_tasks_unmoved(self):
        rows=[SimpleNamespace(action=action,project_id='p',of_id=action,title=action,destination='Demo')
              for action in ('create','rehome','blocked')]
        client=Mock();client.projects.return_value=[]
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            stack.enter_context(patch.object(sys,'argv',['of-to-sp.py','--forge-home',tmp,'--apply','--creates-only','--allow-while-primary']))
            for name,value in {'config_from_file':SimpleNamespace(enabled=True,project_ids={}),
                'export_omnifocus':{},'load_forge_board':({},{}),'open_client':client,
                'collect_imported_tasks':{},'plan_import':rows,
                'summarise':{'projects_to_create':[],'actions':{'blocked':1}},
                'create_sp_task':'new-task'}.items():
                stack.enter_context(patch.object(module,name,return_value=value))
            stack.enter_context(patch.object(module,'refuse_of_import_while_primary'))
            stack.enter_context(patch.object(module,'print_human'))
            rehome=stack.enter_context(patch.object(module,'rehome_sp_task'))
            stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
            stack.enter_context(contextlib.redirect_stderr(io.StringIO()))
            self.assertEqual(module.main(),0)
            module.create_sp_task.assert_called_once_with(client,rows[0])
            rehome.assert_not_called()

if __name__=='__main__':unittest.main()
