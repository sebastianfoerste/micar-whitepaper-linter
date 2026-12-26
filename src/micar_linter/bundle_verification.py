"""Verification of a review bundle against its manifest (``micar-lint BUNDLE --verify-bundle``).

``write_review_bundle`` (review_bundle.py) writes the files of a review bundle and a ``manifest.json`` that
records the SHA-256 of each of them, the SHA-256 of the white paper they were written for and an overall
digest of the manifest (artifact_manifest.py). This module reads such a manifest again and says whether the
files beside it are still the files it lists.

What is compared:

- the manifest is a JSON object with the schema of artifact_manifest.py;
- its ``overall_digest`` equals the digest of its other keys, computed by the function that wrote it.
  ``bundle_schema`` is left out as well: write_review_bundle adds that key after the digest is taken, so the
  digest never covered it;
- each file the manifest lists is in the bundle directory and has the recorded SHA-256. A file is looked up by
  the last part of its recorded path, beside the manifest. The manifest records each path as it was given when
  the bundle was written ("dist/review-bundle/review-table.md"), which says nothing once the bundle is moved
  or unpacked elsewhere, and a path taken from a manifest must never make the check read a file outside the
  bundle directory;
- with a white paper given, that its SHA-256 is the one the manifest records as the source.

Files in the directory that the manifest does not list are named, because the manifest says nothing about
them.

A manifest is not signed. A match shows that the files are the ones this manifest lists. Whoever can change a
file can also write a new manifest, so a match does not show who wrote the bundle, or that bundle and manifest
were not replaced together; compare the overall digest with one received another way for that.

Standard library only. The result names files, roles and states and holds no text of the white paper.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from micar_linter.artifact_manifest import MANIFEST_SCHEMA, _overall_digest, file_sha256
from micar_linter.review_bundle import REVIEW_BUNDLE_SCHEMA

VERIFICATION_SCHEMA = "micar-whitepaper-linter.bundle-verification.v1"
MANIFEST_NAME = "manifest.json"

MATCH = "match"
CHANGED = "changed"
MISSING = "missing"
INVALID = "invalid_entry"
NOT_CHECKED = "not_checked"

VERIFICATION_NOTICE = (
    "Verification compares local files with the SHA-256 values in the manifest. The manifest is not signed: "
    "a match shows that the files are the ones this manifest lists, not who wrote them. It is not a legal "
    "opinion, signature, notification, or filing approval."
)

# A manifest of a bundle is a few kilobytes. A larger file is no manifest, and is not read into memory.
_MAX_MANIFEST_BYTES = 8 * 1024 * 1024
# The most unlisted file names the result holds; the summary counts them all.
_MAX_UNLISTED = 100
_SHA256 = re.compile(r"^[0-9a-f]{64}$")
_SEPARATORS = re.compile(r"[\\/]")
_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_MAX_SHOWN_NAME = 200


def _file_name(recorded: object) -> str | None:
    """The last part of a recorded path, whichever separator it was written with, or None where the entry
    names no file ("", "..", a path that ends in a separator)."""
    if not isinstance(recorded, str):
        return None
    name = _SEPARATORS.split(recorded)[-1]
    return None if name in ("", ".", "..") or "\x00" in name else name


def _hash_state(path: Path, recorded: object) -> str:
    """Whether the file has the recorded SHA-256: match, changed, missing (no readable regular file) or an
    invalid entry (the recorded value is no SHA-256)."""
    if not isinstance(recorded, str) or not _SHA256.fullmatch(recorded):
        return INVALID
    try:
        if not path.is_file():
            return MISSING
        return MATCH if file_sha256(path) == recorded else CHANGED
    except (OSError, ValueError):
        return MISSING


def _read_manifest(path: Path) -> tuple[dict[str, Any] | None, str]:
    """The manifest as a JSON object, or None and the reason it cannot be read."""
    try:
        if not path.is_file():
            return None, "no manifest file was found at this path"
        if path.stat().st_size > _MAX_MANIFEST_BYTES:
            return None, "the file is too large to be a manifest"
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, RecursionError):
        return None, "the manifest cannot be read as JSON"
    if not isinstance(loaded, dict):
        return None, "the manifest is no JSON object"
    return loaded, ""


def _text(value: object) -> str | None:
    return value if isinstance(value, str) else None


def verify_review_bundle(path: Path, *, source_path: Path | None = None) -> dict[str, Any]:
    """Compare the files of a review bundle with its manifest.

    ``path`` is the bundle directory or its manifest file; ``source_path`` the white paper the bundle was
    written for, whose SHA-256 is then compared with the one the manifest records. The result is verified only
    where the manifest is read, its overall digest matches, it lists at least one file, every listed file
    matches and a white paper that was given matches. Nothing in the result depends on the time of the run.
    """
    try:
        is_directory = path.is_dir()
    except (OSError, ValueError):
        is_directory = False
    manifest_path = path / MANIFEST_NAME if is_directory else path
    directory = manifest_path.parent
    problems: list[str] = []
    files: list[dict[str, Any]] = []
    unlisted: list[str] = []
    record: dict[str, Any] = {"path": str(manifest_path)}
    source: dict[str, Any] = {"status": NOT_CHECKED}

    manifest, reason = _read_manifest(manifest_path)
    if manifest is None:
        problems.append(f"Manifest: {reason}.")
    elif manifest.get("schema") != MANIFEST_SCHEMA:
        problems.append(f"Manifest: its schema is not {MANIFEST_SCHEMA}.")
        manifest = None

    if manifest is not None:
        record["schema"] = MANIFEST_SCHEMA
        record["generated_at"] = _text(manifest.get("generated_at"))
        bundle_schema = manifest.get("bundle_schema")
        record["bundle_schema"] = _text(bundle_schema)
        if bundle_schema is not None and bundle_schema != REVIEW_BUNDLE_SCHEMA:
            problems.append(f"Manifest: its bundle schema is not {REVIEW_BUNDLE_SCHEMA}.")

        recorded_digest = manifest.get("overall_digest")
        covered = {key: value for key, value in manifest.items() if key != "bundle_schema"}
        try:
            digest_matches = (
                isinstance(recorded_digest, str) and _overall_digest(covered) == recorded_digest
            )
        except (TypeError, ValueError, RecursionError):
            digest_matches = False
        record["overall_digest"] = MATCH if digest_matches else CHANGED
        if not digest_matches:
            problems.append(
                "Manifest: the overall digest does not match the manifest's content, so the manifest was "
                "changed after it was written."
            )

        outputs = manifest.get("outputs")
        if not isinstance(outputs, list):
            problems.append("Manifest: it holds no list of output files.")
            outputs = []
        elif not outputs:
            problems.append("Manifest: it lists no file, so there is nothing to verify.")
        seen: set[str] = set()
        for position, entry in enumerate(outputs, start=1):
            entry = entry if isinstance(entry, dict) else {}
            name = _file_name(entry.get("path"))
            if name is None:
                files.append({"name": None, "role": _text(entry.get("role")), "status": INVALID})
                problems.append(f"Listed file {position}: the entry names no file.")
                continue
            state = _hash_state(directory / name, entry.get("sha256"))
            files.append({"name": name, "role": _text(entry.get("role")), "status": state})
            shown = f"Listed file {position} ({_shown(name)})"
            if name in seen:
                problems.append(f"{shown}: the manifest lists this file name more than once.")
            seen.add(name)
            if state == INVALID:
                problems.append(f"{shown}: the entry records no SHA-256.")
            elif state == MISSING:
                problems.append(f"{shown}: the file is not in the bundle directory.")
            elif state == CHANGED:
                problems.append(f"{shown}: the file's SHA-256 differs from the one the manifest records.")

        try:
            present = sorted(
                (item.name + "/" if item.is_dir() else item.name)
                for item in directory.iterdir()
                if item.name != manifest_path.name and item.name not in seen
            )
        except OSError:
            present = []
        unlisted = present

        recorded_source = manifest.get("source")
        recorded_source = recorded_source if isinstance(recorded_source, dict) else {}
        if source_path is not None:
            source["status"] = _hash_state(source_path, recorded_source.get("sha256"))
            if source["status"] == INVALID:
                problems.append("White paper: the manifest records no SHA-256 for its source.")
            elif source["status"] == MISSING:
                problems.append("White paper: the file given cannot be read.")
            elif source["status"] == CHANGED:
                problems.append(
                    "White paper: the SHA-256 of the file given differs from the one the manifest records, "
                    "so the bundle was written for another file or another version of it."
                )

    states = [entry["status"] for entry in files]
    return {
        "schema": VERIFICATION_SCHEMA,
        "manifest": record,
        "verified": manifest is not None and not problems,
        "summary": {
            "listed_files": len(files),
            "matching_files": states.count(MATCH),
            "changed_files": states.count(CHANGED),
            "missing_files": states.count(MISSING),
            "invalid_entries": states.count(INVALID),
            "unlisted_files": len(unlisted),
        },
        "files": files,
        "unlisted_files": unlisted[:_MAX_UNLISTED],
        "source": source,
        "problems": problems,
        "review_notice": VERIFICATION_NOTICE,
    }


def render_bundle_verification(payload: dict[str, Any]) -> str:
    """Serialize the result of a bundle verification to formatted JSON."""
    return json.dumps(payload, indent=2, ensure_ascii=False) + "\n"


def _shown(value: object) -> str:
    """A name from a manifest on one line of a terminal: control characters replaced, length capped."""
    text = _CONTROL.sub("?", str(value))
    return text if len(text) <= _MAX_SHOWN_NAME else text[:_MAX_SHOWN_NAME] + "..."


_SOURCE_LINES = {
    NOT_CHECKED: "not checked (name the white paper with --whitepaper to compare its SHA-256)",
    MATCH: "match",
    CHANGED: "changed",
    MISSING: "missing",
    INVALID: "no SHA-256 recorded",
}


def render_bundle_verification_summary(payload: dict[str, Any]) -> str:
    """A console summary of a bundle verification: one line per listed file, then the result."""
    summary = payload["summary"]
    lines = [f"Review bundle verification: {_shown(payload['manifest']['path'])}"]
    width = max((len(entry["status"]) for entry in payload["files"]), default=0)
    for entry in payload["files"]:
        name = "(no file name)" if entry["name"] is None else _shown(entry["name"])
        role = f" ({_shown(entry['role'])})" if entry["role"] else ""
        lines.append(f"  {entry['status'].ljust(width)}  {name}{role}")
    if "overall_digest" in payload["manifest"]:
        lines.append(f"Manifest digest: {payload['manifest']['overall_digest']}")
        lines.append(f"Source white paper: {_SOURCE_LINES[payload['source']['status']]}")
    if summary["unlisted_files"]:
        named = ", ".join(_shown(name) for name in payload["unlisted_files"][:10])
        rest = summary["unlisted_files"] - min(len(payload["unlisted_files"]), 10)
        lines.append(
            f"Not listed in the manifest, which says nothing about them ({summary['unlisted_files']}): "
            f"{named}{f' and {rest} more' if rest > 0 else ''}"
        )
    for problem in payload["problems"]:
        lines.append(f"  - {problem}")
    if payload["verified"]:
        lines.append(
            f"Result: verified. {summary['matching_files']} of {summary['listed_files']} listed files match "
            "the manifest."
        )
    else:
        lines.append(
            f"Result: not verified. {summary['matching_files']} of {summary['listed_files']} listed files "
            "match the manifest."
        )
    lines.append(payload["review_notice"])
    return "\n".join(lines) + "\n"


__all__ = [
    "VERIFICATION_SCHEMA",
    "render_bundle_verification",
    "render_bundle_verification_summary",
    "verify_review_bundle",
]
