"""Tests for the offline-safe Super Productivity adapter."""

from __future__ import annotations

import io
import json
import os
import shutil
import stat
import tempfile
import unittest
import urllib.error
from datetime import date
from unittest.mock import Mock, patch
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))

from forge_tasks_world import superproductivity as sp_mod  # noqa: E402
from forge_tasks_world.superproductivity import (  # noqa: E402
    DEFAULT_ENDPOINT,
    SuperProductivityClient,
    SuperProductivityConfig,
    SuperProductivityError,
    SpTaskStore,
    INBOX_PROJECT_ID,
    combine_notes,
    config_from_yaml_text,
    defer_blocks_export,
    keychain_token,
    load_ledger,
    merge_snapshots,
    save_ledger,
    split_notes,
    sync_snapshot,
    task_from_remote,
    remote_payload_from_snapshot,
    clear_due_payload,
)
from forge_tasks_world.toml_io import TaskRecord  # noqa: E402


class SuperProductivityTests(unittest.TestCase):
    def test_schedule_is_not_a_deadline_and_real_deadline_is_preserved(self):
        task = task_from_remote({"id": "abc", "title": "Prepare", "dueDay": "2026-11-17", "deadlineDay": "2026-11-20"})
        self.assertEqual(task.planned, "2026-11-17")
        self.assertEqual(task.due, "2026-11-20")
        scheduled_only = task_from_remote({"id": "def", "title": "Read", "dueWithTime": 1_788_678_000_000})
        self.assertIsNone(scheduled_only.due)
        self.assertIsNotNone(scheduled_only.planned)

    def test_export_keeps_planned_work_and_deadline_independent(self):
        payload = remote_payload_from_snapshot({"title": "Prepare", "section_open": True,
            "planned": "2026-11-17", "due": "2026-11-20", "notes": ""}, task_id="local")
        self.assertEqual(payload.get("dueDay"), "2026-11-17")
        self.assertEqual(payload.get("deadlineDay"), "2026-11-20")
        self.assertNotIn("plannedAt", payload)
        self.assertEqual(clear_due_payload(), {"deadlineDay": None, "deadlineWithTime": None})

    def test_brief_exposes_scheduled_work_without_counting_it_as_overdue(self):
        client = Mock()
        client.config.endpoint = DEFAULT_ENDPOINT
        client.projects.return_value = [{"id": "p", "title": "Demo"}]
        client.tasks.side_effect = lambda pid, **kwargs: ([
            {"id": "scheduled", "title": "Prepare", "dueDay": date.today().isoformat()},
            {"id": "old-plan", "title": "Old plan", "dueDay": "2020-01-01"},
            {"id": "deadline", "title": "Submit", "deadlineDay": date.today().isoformat()},
        ] if pid == "p" else [])
        rows, status = SpTaskStore(Path("/unused"), client).due_tasks(horizon_days=7)
        self.assertEqual([row.task_id for row in rows], ["deadline"])
        self.assertEqual([row["task_id"] for row in status["scheduled_tasks"]], ["scheduled"])

    def test_yaml_comments_and_quoted_colons(self):
        config = config_from_yaml_text('''
superproductivity:
  enabled: false # intentionally disabled
  project_ids:
    "Study: phase 2": "abc" # project ID
''')
        self.assertFalse(config.enabled)
        self.assertEqual(config.project_ids, {"Study: phase 2": "abc"})

    def test_yaml_rejects_non_boolean_enabled(self):
        with self.assertRaises(ValueError):
            config_from_yaml_text('superproductivity: {enabled: "false"}')

    def test_due_tasks_include_inbox_even_when_projects_omit_it(self):
        client = Mock()
        client.config.endpoint = DEFAULT_ENDPOINT
        client.projects.return_value = [{"id": "project", "title": "Demo"}]
        today = date.today().isoformat()
        client.tasks.side_effect = lambda project_id, **kwargs: (
            [{"id": "due-inbox", "title": "Reply", "deadlineDay": today},
             {"id": "done", "title": "Finished", "deadlineDay": today, "isDone": True}]
            if project_id == INBOX_PROJECT_ID else []
        )
        rows, status = SpTaskStore(Path("/unused"), client).due_tasks(horizon_days=7)
        self.assertEqual([row.task_id for row in rows], ["due-inbox"])
        self.assertEqual(rows[0].project_name, "Inbox")
        self.assertEqual(status["open_tasks"], 1)

    def test_config_rejects_non_loopback(self):
        with self.assertRaises(ValueError):
            SuperProductivityConfig.from_mapping({"endpoint": "https://example.test"})

    def test_config_defaults_to_loopback(self):
        self.assertEqual(SuperProductivityConfig.from_mapping({}).endpoint, DEFAULT_ENDPOINT)

    def test_config_parses_nested_project_ids(self):
        text = """
superproductivity:
  enabled: true
  endpoint: http://127.0.0.1:3876
  project_ids:
    Forge: "abc"
    CausalDynamics.jl: "def"
"""
        config = config_from_yaml_text(text)
        self.assertTrue(config.enabled)
        self.assertEqual(config.project_ids["Forge"], "abc")
        self.assertEqual(config.project_ids["CausalDynamics.jl"], "def")

    def test_config_parses_quoted_project_ids(self):
        text = """
superproductivity:
  enabled: true
  project_ids:
    "Forge": "abc"
    "CausalDynamics.jl": "def"
"""
        config = config_from_yaml_text(text)
        self.assertEqual(config.project_ids["Forge"], "abc")
        self.assertEqual(config.project_ids["CausalDynamics.jl"], "def")

    def test_remote_task_preserves_dates_and_external_identity(self):
        task = task_from_remote(
            {
                "id": "abc",
                "title": "Write",
                "plannedAt": 1_788_678_000_000,
                "deadlineDay": "2026-09-10",
                "timeEstimate": 30 * 60_000,
                "timeSpent": 5 * 60_000,
                "notes": "Body\n\n<!-- forge:id:local1 -->",
            }
        )
        self.assertEqual(task.id, "local1")
        self.assertEqual(task.external_id, "abc")
        self.assertEqual(task.due, "2026-09-10")
        self.assertEqual(task.estimate_minutes, 30)
        self.assertEqual(task.recorded_minutes, 5)
        self.assertEqual(task.notes, "Body")

    def test_notes_marker_round_trip(self):
        notes = combine_notes("Hello", "task1")
        user, forge_id = split_notes(notes)
        self.assertEqual(user, "Hello")
        self.assertEqual(forge_id, "task1")

    def test_merge_snapshots_three_way(self):
        baseline = {"title": "A", "section_open": True, "due": None, "planned": None,
                    "estimate_minutes": None, "recorded_minutes": None, "notes": None}
        local = dict(baseline, title="Local")
        remote = dict(baseline, title="Remote")
        merged, push, pull, conflicts = merge_snapshots(local, remote, baseline)
        self.assertEqual(conflicts, ["title"])
        self.assertEqual(merged["title"], "Local")
        self.assertEqual(push, [])
        self.assertEqual(pull, [])

        remote_only = dict(baseline, title="Remote")
        merged, push, pull, conflicts = merge_snapshots(baseline, remote_only, baseline)
        self.assertEqual(pull, ["title"])
        self.assertEqual(merged["title"], "Remote")
        self.assertEqual(conflicts, [])

        local_only = dict(baseline, title="Local")
        merged, push, pull, conflicts = merge_snapshots(local_only, baseline, baseline)
        self.assertEqual(push, ["title"])
        self.assertEqual(merged["title"], "Local")

    def test_defer_blocks_export(self):
        task = TaskRecord(id="t1", title="Later", section="next", defer="2099-01-01")
        self.assertTrue(defer_blocks_export(task))
        task2 = TaskRecord(id="t2", title="Now", section="next", defer="2000-01-01")
        self.assertFalse(defer_blocks_export(task2))

    def test_ledger_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            ledger = load_ledger(home)
            ledger["tasks"]["sp:abc"] = {"fingerprint": "x"}
            save_ledger(home, ledger)
            self.assertEqual(load_ledger(home)["tasks"]["sp:abc"]["fingerprint"], "x")

    def test_sync_snapshot_ignores_marker(self):
        task = TaskRecord(
            id="t1",
            title="X",
            section="next",
            notes=combine_notes("Body", "t1"),
            external_id="abc",
            external_backend="super-productivity",
        )
        self.assertEqual(sync_snapshot(task)["notes"], "Body")

    def test_task_id_path_params_are_url_encoded(self):
        client = SuperProductivityClient(SuperProductivityConfig(enabled=True), token="tok")
        with patch.object(client, "request", return_value={}) as req_mock:
            client.update_task("../projects/evil?x=1", {"isDone": True})
            client.start_task("a/b#c")
            client.delete_task("a/b?c=1")
            store = SpTaskStore(Path("/unused"), client)
            store.get_open_link("a/b?c=1")

        self.assertEqual(
            [call.args[:2] for call in req_mock.call_args_list],
            [
                ("PATCH", "/tasks/..%2Fprojects%2Fevil%3Fx%3D1"),
                ("POST", "/tasks/a%2Fb%23c/start"),
                ("DELETE", "/tasks/a%2Fb%3Fc%3D1"),
                ("GET", "/tasks/a%2Fb%3Fc%3D1"),
            ],
        )

    def test_stash_file_rejects_traversal_and_uses_copy2(self):
        with tempfile.TemporaryDirectory() as tmp:
            forge_home = Path(tmp) / "forge"
            forge_home.mkdir()
            src = Path(tmp) / "note.txt"
            src.write_text("payload", encoding="utf-8")
            store = SpTaskStore(forge_home, Mock())

            for bad_id in ("", "   ", ".", "..", "../escape", "a/b", "a\\b", "/abs"):
                with self.subTest(bad_id=bad_id):
                    with self.assertRaises(ValueError):
                        store._stash_file(bad_id, src)

            # Symlink inside inbox_dir pointing outside must also be rejected.
            outside = Path(tmp) / "outside"
            outside.mkdir()
            store.inbox_dir.mkdir(parents=True, exist_ok=True)
            (store.inbox_dir / "sym").symlink_to(outside)
            with self.assertRaises(ValueError):
                store._stash_file("sym", src)

            with patch.object(sp_mod.shutil, "copy2", wraps=shutil.copy2) as copy2_mock:
                stashed = store._stash_file("task_123", src)
            copy2_mock.assert_called_once_with(src, stashed)
            self.assertEqual(stashed, (store.inbox_dir / "task_123" / "note.txt").resolve())
            self.assertEqual(stashed.read_text(encoding="utf-8"), "payload")

    def test_redacts_instance_token_when_env_unset(self):
        secret = "file-or-keychain-secret-token-xyz"
        client = SuperProductivityClient(SuperProductivityConfig(enabled=True), token=secret)
        clean_env = {k: v for k, v in os.environ.items() if k != "FORGE_SP_TOKEN"}

        with patch.dict(os.environ, clean_env, clear=True):
            # 1. HTTPError body containing the token
            http_err = urllib.error.HTTPError(
                DEFAULT_ENDPOINT + "/tasks",
                401,
                "Unauthorized",
                hdrs={},
                fp=io.BytesIO(json.dumps({"error": {"message": f"bad token {secret}"}}).encode()),
            )
            fake_opener = Mock()
            fake_opener.open.side_effect = http_err
            with patch.object(sp_mod.urllib.request, "build_opener", return_value=fake_opener):
                with self.assertRaises(SuperProductivityError) as ctx:
                    client.request("GET", "/tasks")
            self.assertNotIn(secret, str(ctx.exception))
            self.assertIn("[redacted]", str(ctx.exception))

            # 2. URLError containing the token
            fake_opener.open.side_effect = urllib.error.URLError(f"failed for {secret}")
            with patch.object(sp_mod.urllib.request, "build_opener", return_value=fake_opener):
                with self.assertRaises(SuperProductivityError) as ctx:
                    client.request("GET", "/tasks")
            self.assertNotIn(secret, str(ctx.exception))
            self.assertIn("[redacted]", str(ctx.exception))

            # 3. Envelope error response containing the token
            fake_resp = Mock()
            fake_resp.geturl.return_value = DEFAULT_ENDPOINT + "/tasks"
            fake_resp.read.return_value = json.dumps(
                {"ok": False, "error": {"message": f"denied {secret}"}}
            ).encode()
            fake_resp.__enter__ = Mock(return_value=fake_resp)
            fake_resp.__exit__ = Mock(return_value=False)
            fake_opener.open.side_effect = None
            fake_opener.open.return_value = fake_resp
            with patch.object(sp_mod.urllib.request, "build_opener", return_value=fake_opener):
                with self.assertRaises(SuperProductivityError) as ctx:
                    client.request("GET", "/tasks")
            self.assertNotIn(secret, str(ctx.exception))
            self.assertIn("[redacted]", str(ctx.exception))

    def test_fallback_token_file_created_with_0600_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = Path(tmp)
            clean_env = {k: v for k, v in os.environ.items() if k != "FORGE_SP_TOKEN"}
            failed_proc = Mock(returncode=1, stdout="")
            open_calls: list[tuple] = []
            real_open = os.open

            def spy_open(path, flags, mode=0o777, *args, **kwargs):
                open_calls.append((Path(path), flags, mode))
                return real_open(path, flags, mode, *args, **kwargs)

            with (
                patch.dict(os.environ, clean_env, clear=True),
                patch.object(sp_mod.Path, "home", return_value=fake_home),
                patch.object(sp_mod.subprocess, "run", return_value=failed_proc),
                patch("getpass.getpass", return_value="secret-token-value"),
                patch.object(sp_mod.os, "open", side_effect=spy_open),
            ):
                tok = keychain_token(prompt=True)

            self.assertEqual(tok, "secret-token-value")
            token_path = fake_home / ".config" / "forge" / "superproductivity.token"
            self.assertEqual(token_path.read_text(encoding="utf-8"), "secret-token-value\n")
            self.assertEqual(stat.S_IMODE(token_path.stat().st_mode), 0o600)
            self.assertEqual(
                open_calls,
                [(token_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)],
            )


if __name__ == "__main__":
    unittest.main()
