"""Published documentation links must point at generated HTML pages."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[2]

@unittest.skipUnless(importlib.util.find_spec('markdown'), 'Install docs/requirements.txt for documentation checks')
class DocsLinksTests(unittest.TestCase):
    def test_runtime_and_task_documentation_links(self):
        spec=importlib.util.spec_from_file_location('forge_docs_build',ROOT/'docs/build_site.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        for source,target in [('docs/superproductivity.md','superproductivity.html'),
                              ('superproductivity.md#setup','superproductivity.html#setup'),
                              ('docs/nexus.md','nexus.html'),('BUILD.md','build.html')]:
            with self.subTest(source=source):
                self.assertEqual(module._rewrite_internal_links('<a href="'+source+'">Read</a>'),
                                 '<a href="'+target+'">Read</a>')

if __name__=='__main__':unittest.main()
