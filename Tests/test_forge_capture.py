"""Tests for Forge inbox capture."""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge_tasks_world.capture import (
    CaptureStore,
    ensure_mail_open_html,
    extract_uri_from_notes,
    format_sp_note_attachment,
    format_sp_note_link,
    infer_link_kind,
    message_uri,
    sniff_clipboard_link,
    task_db_path,
    uri_from_mail_open_file,
)
from forge_tasks_world.mail_open_http import (
    _html_trampoline,
    mail_open_record_path,
    read_mail_open_record,
    render_mail_trampoline,
)


class CaptureTests(unittest.TestCase):
    def test_infer_and_sniff(self) -> None:
        self.assertEqual(infer_link_kind("message://abc"), "mail")
        self.assertEqual(infer_link_kind("https://example.com"), "url")
        self.assertEqual(
            sniff_clipboard_link("message://%3cabc%3e"),
            ("mail", "message://%3cabc%3e"),
        )
        self.assertIsNone(sniff_clipboard_link("not a link with spaces"))
        self.assertEqual(message_uri("abc@example.com"), "message://%3cabc@example.com%3e")
        self.assertEqual(
            message_uri("weird id with space"),
            "message://%3cweird%20id%20with%20space%3e",
        )

    def test_sp_note_link_wrap_and_extract(self) -> None:
        http = "https://example.com/path(1)"
        http_line = format_sp_note_link(http, kind="url")
        self.assertEqual(http_line, "[example.com](https://example.com/path(1%29)")
        self.assertEqual(
            extract_uri_from_notes(http_line),
            "https://example.com/path(1)",
        )
        self.assertEqual(
            extract_uri_from_notes("<message://%3cid%3e>"),
            "message://%3cid%3e",
        )
        self.assertEqual(
            extract_uri_from_notes("message://%3cold%3e"),
            "message://%3cold%3e",
        )

    def test_sp_mail_notes_include_clickable_mid_link(self) -> None:
        mail = message_uri("id@example.com")
        with tempfile.TemporaryDirectory() as tmp:
            forge_home = Path(tmp)
            lines = format_sp_note_attachment(mail, kind="mail", forge_home=forge_home)
            joined = "\n".join(lines)
            self.assertEqual(lines[0], f"<!-- forge:uri:{mail} -->")
            self.assertEqual(lines[1], "[Open in Mail](mid:id@example.com)")
            self.assertEqual(extract_uri_from_notes(joined), mail)
            # Sidecar HTML may exist for tooling, but must not appear in notes.
            htmls = list((forge_home / ".forge" / "mail-open").glob("*.html"))
            self.assertEqual(len(htmls), 1)
            self.assertIn(mail, htmls[0].read_text(encoding="utf-8"))
            self.assertNotIn("forge:mail-html", joined)
            self.assertNotIn(".html)", joined)
            self.assertNotIn("http://127.0.0.1", joined)
            self.assertNotIn("message://", lines[1])

    def test_capture_assign_complete(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            forge_home = Path(tmp)
            store = CaptureStore(forge_home)
            item = store.capture(
                "Reply to student",
                link="message://demo",
                kind="mail",
                source="assistant",
            )
            self.assertEqual(item.section, "inbox")
            self.assertEqual(item.links[0]["kind"], "mail")

            inbox = store.list_inbox()
            self.assertEqual(len(inbox), 1)
            self.assertEqual(inbox[0].title, "Reply to student")

            project_dir = forge_home / "projects" / "Demo"
            project_dir.mkdir(parents=True)
            store.assign(item.task_id, project_dir, "Demo", section="next")
            self.assertEqual(store.list_inbox(), [])

            row = store.db.get_task(item.task_id)
            assert row is not None
            self.assertEqual(row["section"], "next")
            self.assertEqual(row["project_path"], str(project_dir))

            tasks_path = project_dir / "TASKS.toml"
            self.assertTrue(tasks_path.is_file())
            text = tasks_path.read_text(encoding="utf-8")
            self.assertIn("Reply to student", text)
            self.assertIn("[[next]]", text)
            self.assertIn(item.task_id, text)

            store.complete(item.task_id)
            row = store.db.get_task(item.task_id)
            assert row is not None
            self.assertEqual(row["section"], "done")
            done_text = tasks_path.read_text(encoding="utf-8")
            self.assertIn("[[done]]", done_text)
            self.assertNotIn("[[next]]", done_text)
            store.close()

            self.assertTrue(task_db_path(forge_home).is_file())

    def test_link_only_file_unless_stash(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            forge_home = Path(tmp)
            source = forge_home / "notes.txt"
            source.write_text("hello", encoding="utf-8")
            store = CaptureStore(forge_home)
            linked = store.capture("Read notes", file_path=source, stash=False)
            self.assertTrue(linked.links[0]["uri"].startswith("file:"))
            self.assertFalse((forge_home / ".forge" / "inbox").exists())

            stashed = store.capture("Archive notes", file_path=source, stash=True)
            stash_uri = stashed.links[0]["uri"]
            self.assertIn("/.forge/inbox/", stash_uri)
            store.close()

    def test_mail_trampoline_escapes_script_breakout_and_cr(self) -> None:
        uri = "message://%3cfoo'</script><script>alert(1)</script>\r\u2028\u2029%3e"
        rendered = render_mail_trampoline(uri)
        self.assertEqual(_html_trampoline(uri), rendered.encode("utf-8"))

        # Must not allow </script> breakout or raw CR inside the <script> tag.
        script_line = next(line for line in rendered.splitlines() if "<script>" in line)
        self.assertNotIn("</script><script>", script_line)
        self.assertIn("\\u003c/script>", script_line)
        self.assertNotIn("\r", script_line)
        self.assertIn("\\r", script_line)
        self.assertNotIn("\u2028", script_line)
        self.assertNotIn("\u2029", script_line)

        with tempfile.TemporaryDirectory() as tmp:
            forge_home = Path(tmp)
            html_path = ensure_mail_open_html(forge_home, uri)
            self.assertEqual(html_path.read_text(encoding="utf-8"), rendered)
            # Without JSON sidecar, HTML fallback still recovers the original URI.
            html_path.with_suffix(".json").unlink()
            self.assertEqual(uri_from_mail_open_file(html_path), uri)

    def test_mail_trampoline_and_record_reject_non_message_schemes(self) -> None:
        for bad_uri in (
            "javascript:alert(1)",
            "https://example.com",
            "file:///etc/passwd",
            "data:text/html,<script>alert(1)</script>",
            "",
        ):
            with self.subTest(bad_uri=bad_uri):
                with self.assertRaises(ValueError):
                    render_mail_trampoline(bad_uri)
                with self.assertRaises(ValueError):
                    _html_trampoline(bad_uri)
                with tempfile.TemporaryDirectory() as tmp:
                    forge_home = Path(tmp)
                    with self.assertRaises(ValueError):
                        ensure_mail_open_html(forge_home, bad_uri)
                    digest = "0123456789abcdef"
                    record_path = mail_open_record_path(forge_home, digest)
                    record_path.write_text(
                        json.dumps({"uri": bad_uri, "digest": digest}),
                        encoding="utf-8",
                    )
                    self.assertIsNone(read_mail_open_record(forge_home, digest))

        with tempfile.TemporaryDirectory() as tmp:
            forge_home = Path(tmp)
            digest = "fedcba9876543210"
            record_path = mail_open_record_path(forge_home, digest)
            record_path.write_text(
                json.dumps({"uri": "MESSAGE://%3cvalid@example.com%3e", "digest": digest}),
                encoding="utf-8",
            )
            self.assertEqual(
                read_mail_open_record(forge_home, digest),
                "MESSAGE://%3cvalid@example.com%3e",
            )

    def test_reveal_superproductivity_inbox_passes_paths_as_argv(self) -> None:
        script_path = Path(__file__).parents[1] / "scripts" / "forge-capture.py"
        spec = importlib.util.spec_from_file_location("forge_capture_mod", script_path)
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)

        tricky_python = '/tmp/py "quoted" $(touch /tmp/pwned)/python3'
        tricky_script_file = '/tmp/dir with spaces/$(id)/forge-capture.py'
        expected_focus = str(Path(tricky_script_file).resolve().parent / "forge-sp-focus-project.py")

        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch.object(module.sys, "platform", "darwin"),
                patch.object(module.sys, "executable", tricky_python),
                patch.object(module, "__file__", tricky_script_file),
                patch.object(module.subprocess, "Popen") as popen_mock,
            ):
                module.reveal_superproductivity_inbox(Path(tmp))

            popen_mock.assert_called_once()
            argv = popen_mock.call_args.args[0]
            self.assertEqual(argv[:2], ["/bin/bash", "-c"])
            helper_script = argv[2]
            self.assertIn('"$1" "$2" "$3"', helper_script)
            self.assertNotIn(tricky_python, helper_script)
            self.assertNotIn(expected_focus, helper_script)
            self.assertNotIn("$(touch", helper_script)
            self.assertNotIn("$(id)", helper_script)
            self.assertEqual(argv[3:], ["_", tricky_python, expected_focus, module.INBOX_PROJECT_ID])


if __name__ == "__main__":
    unittest.main()
