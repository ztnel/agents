#!/usr/bin/env python3
"""Validate a reviewed GitHub issue draft and build its ``issue_write`` payload.

Human approval happens in the conversation; this script cannot observe it.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any


class DuplicateIssueError(ValueError):
    """Raised when a fresh duplicate search finds an open issue."""


def _issue_draft_module():
    existing = sys.modules.get("issue_draft")
    if existing is not None:
        return existing
    path = Path(__file__).resolve().with_name("issue_draft.py")
    spec = importlib.util.spec_from_file_location("issue_draft", path)
    if spec is None or spec.loader is None:
        raise ModuleNotFoundError(f"cannot load issue_draft from {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules["issue_draft"] = module
    spec.loader.exec_module(module)
    return module


def _normalize_repo(value: Any, *, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} is required")
    owner, sep, name = value.strip().partition("/")
    if not sep or not owner.strip() or not name.strip() or "/" in name:
        raise ValueError(f"{field_name} must be 'owner/repo'")
    return f"{owner.strip()}/{name.strip()}"


def guard_duplicate_search(matches: list[dict[str, Any]]) -> None:
    """Refuse publication if a fresh duplicate search finds an open issue."""
    for match in matches:
        if str(match.get("state", "")).strip().lower() == "open":
            number = match.get("number", "?")
            raise DuplicateIssueError(f"duplicate issue #{number} is already open")


def _validate_string_list(name: str, value: Any) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) and item.strip() for item in value):
        raise ValueError(f"{name} must be a list of non-blank strings")
    return [item.strip() for item in value]


def validate_metadata(metadata: dict[str, Any]) -> dict[str, Any]:
    """Validate MCP issue metadata before publication."""
    if not isinstance(metadata, dict):
        raise ValueError("metadata must be a mapping")
    validated: dict[str, Any] = {"repo": _normalize_repo(metadata.get("repo"), field_name="metadata.repo")}

    string_fields = ("issue_type", "milestone", "project", "template")
    list_fields = ("assignees", "labels")
    for field in string_fields:
        if field in metadata:
            value = metadata[field]
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"metadata.{field} must be a non-blank string")
            validated[field] = value.strip()
    for field in list_fields:
        if field in metadata:
            validated[field] = _validate_string_list(f"metadata.{field}", metadata[field])
    return validated


def prepare_issue_payload(
    *,
    draft_markdown: str,
    metadata: dict[str, Any],
    duplicate_matches: list[dict[str, Any]],
) -> dict[str, Any]:
    """Prepare the final payload for the MCP ``issue_write`` call."""
    guard_duplicate_search(duplicate_matches)
    payload = validate_metadata(metadata)
    payload["title"], payload["body"] = _issue_draft_module().publication_sections(draft_markdown)
    return payload


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    subparsers = parser.add_subparsers(dest="command", required=True)
    prepare = subparsers.add_parser(
        "prepare", help="Print the issue_write payload, keeping the provenance table in the body.")
    prepare.add_argument("draft_file")
    prepare.add_argument("metadata_file")
    prepare.add_argument("duplicates_file", help="JSON list of issues from a fresh duplicate search.")
    return parser


def _read_json(path: str) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    payload = prepare_issue_payload(
        draft_markdown=Path(args.draft_file).read_text(encoding="utf-8"),
        metadata=_read_json(args.metadata_file),
        duplicate_matches=_read_json(args.duplicates_file),
    )
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
