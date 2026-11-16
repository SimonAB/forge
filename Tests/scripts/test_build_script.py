"""Exercise build.sh with a fake toolchain and disposable output paths."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "build.sh"

class BuildScriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix="forge build test ")
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.source = self.root / "source with spaces"
        self.source.mkdir()
        shutil.copy2(SCRIPT, self.source / "build.sh")
        tools = self.root / "tools"
        tools.mkdir()
        self.log = self.root / "calls.txt"
        self.output = self.root / "compiled products"
        self.output.mkdir()
        swift = tools / "swift"
        swift.write_text('''#!/bin/sh
printf '%s\\n' "$*" >> "$FORGE_TEST_LOG"
if [ "$1" = package ]; then
    if [ "${FORGE_TEST_CLEAN_FAIL:-0}" = 1 ]; then exit 9; fi
elif [ "$1" = build ]; then
    case "$*" in
        *--show-bin-path*) printf '%s\\n' "$FORGE_TEST_BIN_PATH" ;;
        *)
            for product in forge forge-menubar; do
                printf '#!/bin/sh\\necho test-version\\n' > "$FORGE_TEST_BIN_PATH/$product"
                chmod +x "$FORGE_TEST_BIN_PATH/$product"
            done ;;
    esac
fi
''')
        swift.chmod(0o755)
        self.env = dict(os.environ, PATH=str(tools) + ":" + os.environ["PATH"],
            FORGE_BUILD_DIR=str(self.root / "local build"), FORGE_TEST_LOG=str(self.log),
            FORGE_TEST_BIN_PATH=str(self.output))

    def run_build(self, *args):
        return subprocess.run(["zsh", str(self.source / "build.sh"), *args],
            cwd=self.root, env=self.env, text=True, capture_output=True)

    def test_no_install_uses_explicit_local_scratch_and_preserves_source_build(self):
        old = self.source / ".build"
        old.mkdir()
        (old / "keep.txt").write_text("existing artefact")
        result = self.run_build("--no-clean", "--no-install")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.log.read_text().splitlines()
        self.assertTrue(all("--scratch-path " + str(Path(self.env["FORGE_BUILD_DIR"]).resolve()) in line for line in calls))
        self.assertEqual((old / "keep.txt").read_text(), "existing artefact")
        self.assertIn("installation skipped", result.stdout.lower())

    def test_stale_symlink_cannot_redirect_the_build(self):
        stale = self.root / "missing old cache"
        (self.source / ".build").symlink_to(stale)
        result = self.run_build("--no-clean", "--no-install")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(os.readlink(self.source / ".build"), str(stale))
        self.assertIn("--scratch-path " + str(Path(self.env["FORGE_BUILD_DIR"]).resolve()), self.log.read_text())

    def test_clean_failure_stops_before_build(self):
        self.env["FORGE_TEST_CLEAN_FAIL"] = "1"
        result = self.run_build("--no-install")
        self.assertNotEqual(result.returncode, 0)
        calls = self.log.read_text()
        self.assertIn("clean", calls)
        self.assertNotIn("build -c", calls)

    def test_help_has_no_filesystem_side_effects(self):
        result = self.run_build("--help")
        self.assertEqual(result.returncode, 0)
        self.assertFalse(Path(self.env["FORGE_BUILD_DIR"]).exists())
        self.assertFalse(self.log.exists())

    def test_default_clean_and_build_use_same_scratch_directory(self):
        result = self.run_build("--no-install")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        calls = self.log.read_text().splitlines()
        self.assertTrue(calls[0].startswith("package --scratch-path "))
        self.assertTrue(calls[0].endswith(" clean"))
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(str(Path(self.env["FORGE_BUILD_DIR"]).resolve()) in line for line in calls))

    def test_source_directory_cannot_be_used_as_scratch(self):
        self.env["FORGE_BUILD_DIR"] = str(self.source)
        result = self.run_build("--no-install")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("must not be the source directory", result.stderr)
        self.assertFalse(self.log.exists())

if __name__ == "__main__":
    unittest.main()
