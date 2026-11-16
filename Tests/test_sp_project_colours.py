#!/usr/bin/env python3
"""Unit tests for Super Productivity project colour family matching."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from forge_tasks_world.sp_project_colours import (  # noqa: E402
    assign_colour,
    assignment_status,
    match_path_prefix,
    normalise_primary,
    project_colour_config_from_mapping,
)


def _sample_config(docs_root: Path):
    """Flat Work / Teaching / Sanctum / Software family map."""
    return project_colour_config_from_mapping(
        {
            "docs_root": str(docs_root),
            "families": [
                {
                    "id": "teaching",
                    "label": "Teaching",
                    "primary": "#f9e2af",
                    "path_prefixes": ["Work/Teaching/"],
                },
                {
                    "id": "software",
                    "label": "Software",
                    "primary": "#89b4fa",
                    "path_prefixes": ["Software/", "Work/Packages/"],
                },
                {
                    "id": "sanctum",
                    "label": "Sanctum",
                    "primary": "#b4befe",
                    "path_prefixes": ["Sanctum/"],
                },
                {
                    "id": "work",
                    "label": "Work",
                    "primary": "#a6e3a1",
                    "path_prefixes": ["Work/", "Home/"],
                },
            ],
            "overrides": {"Special": "software"},
            "skip_titles": ["Inbox"],
        },
        default_docs_root=docs_root,
    )


class NormalisePrimaryTests(unittest.TestCase):
    """Hex / rgb normalisation."""

    def test_hex_and_rgb(self) -> None:
        self.assertEqual(normalise_primary("#29A1AA"), "#29a1aa")
        self.assertEqual(normalise_primary("29a1aa"), "#29a1aa")
        self.assertEqual(normalise_primary("rgb(144, 187, 165)"), "#90bba5")


class LongestPrefixTests(unittest.TestCase):
    """Teaching and Packages beat the broader Work prefix."""

    def test_teaching_beats_work(self) -> None:
        docs = Path("/tmp/docs-root")
        cfg = _sample_config(docs)
        matched = match_path_prefix("Work/Teaching/2026-2027/PGT", cfg)
        self.assertIsNotNone(matched)
        assert matched is not None
        self.assertEqual(matched[0].id, "teaching")

    def test_packages_are_software(self) -> None:
        docs = Path("/tmp/docs-root")
        cfg = _sample_config(docs)
        matched = match_path_prefix("Work/Packages/owned/DAGMakie.jl", cfg)
        self.assertIsNotNone(matched)
        assert matched is not None
        self.assertEqual(matched[0].id, "software")

    def test_projects_are_work(self) -> None:
        docs = Path("/tmp/docs-root")
        cfg = _sample_config(docs)
        matched = match_path_prefix(
            "Work/Projects/Rodents/Apodemus luxury",
            cfg,
        )
        self.assertIsNotNone(matched)
        assert matched is not None
        self.assertEqual(matched[0].id, "work")


class AssignColourTests(unittest.TestCase):
    """End-to-end assignment including overrides and skip."""

    def test_assign_and_status(self) -> None:
        docs = Path("/tmp/docs-root")
        cfg = _sample_config(docs)
        path = docs / "Work/Projects/Insects/Mozzies Open Philanthropy"
        assignment = assign_colour(
            title="Mozzies Open Philanthropy",
            path=path,
            config=cfg,
        )
        self.assertEqual(assignment.family_id, "work")
        self.assertEqual(assignment.source, "prefix")
        self.assertEqual(assignment_status(assignment, "#94e2d5"), "would-change")
        self.assertEqual(assignment_status(assignment, "#a6e3a1"), "unchanged")

    def test_override_and_inbox(self) -> None:
        docs = Path("/tmp/docs-root")
        cfg = _sample_config(docs)
        special = assign_colour(title="Special", path=None, config=cfg)
        self.assertEqual(special.source, "override")
        self.assertEqual(special.family_id, "software")
        inbox = assign_colour(title="Inbox", path=None, config=cfg)
        self.assertEqual(inbox.source, "skipped")
        self.assertEqual(assignment_status(inbox, "#90bba5"), "skipped")


if __name__ == "__main__":
    unittest.main()
