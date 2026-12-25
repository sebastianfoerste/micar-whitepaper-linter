"""--verify-bundle: the files of a review bundle compared with its manifest (bundle_verification.py)."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import UTC, datetime
from pathlib import Path

import pytest

from micar_linter.artifact_manifest import MANIFEST_SCHEMA
from micar_linter.bundle_verification import (
    VERIFICATION_NOTICE,
    VERIFICATION_SCHEMA,
    render_bundle_verification,
    render_bundle_verification_summary,
    verify_review_bundle,
)
from micar_linter.cli import _VERIFY_SUPPORTED, build_parser, main
from micar_linter.linter import lint_whitepaper
from micar_linter.review_bundle import REVIEW_BUNDLE_SCHEMA, write_review_bundle
from micar_linter.whitepaper import load_whitepaper

REPOSITORY = Path(__file__).resolve().parent.parent
SAMPLE_BUNDLE = REPOSITORY / "examples" / "review-bundle"
BUNDLE_FILES = (
    "compliance-checklist.md",
    "remediation-checklist.json",
    "coverage-matrix.json",
    "review-table.json",
    "review-table.md",
    "reviewer-signoff.md",
)
DRAFT = {
    "title": "Synthetic draft for bundle verification",
    "type": "other",
    "sections": {"summary": "Sample summary of a fictional crypto-asset."},
}


def _bundle(tmp_path: Path) -> tuple[Path, Path]:
    """A fresh review bundle for a synthetic draft: the bundle directory and the draft it was written for."""
    source = tmp_path / "draft.json"
    source.write_text(json.dumps(DRAFT), encoding="utf-8")
    directory = tmp_path / "bundle"
    write_review_bundle(
        lint_whitepaper(load_whitepaper(source)),
        source_path=source,
        directory=directory,
        generated_at=datetime(2026, 12, 25, 9, 0, tzinfo=UTC),
    )
    return directory, source


def _rewrite(manifest_path: Path, change) -> None:
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    change(manifest)
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def _redigest(manifest: dict) -> None:
    """Give a changed manifest the digest its writer would give it, as someone who rewrites a bundle can."""
    body = {key: value for key, value in manifest.items() if key not in ("overall_digest", "bundle_schema")}
    encoded = json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    manifest["overall_digest"] = hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def test_a_fresh_bundle_is_verified(tmp_path: Path):
    directory, _source = _bundle(tmp_path)

    result = verify_review_bundle(directory)

    assert result["schema"] == VERIFICATION_SCHEMA
    assert result["verified"] is True
    assert result["problems"] == []
    assert result["manifest"] == {
        "path": str(directory / "manifest.json"),
        "schema": MANIFEST_SCHEMA,
        "generated_at": "2026-12-25T09:00:00+00:00",
        "bundle_schema": REVIEW_BUNDLE_SCHEMA,
        "overall_digest": "match",
    }
    assert [entry["name"] for entry in result["files"]] == list(BUNDLE_FILES)
    assert {entry["status"] for entry in result["files"]} == {"match"}
    assert result["summary"] == {
        "listed_files": 6,
        "matching_files": 6,
        "changed_files": 0,
        "missing_files": 0,
        "invalid_entries": 0,
        "unlisted_files": 0,
    }
    assert result["unlisted_files"] == []
    assert result["source"] == {"status": "not_checked"}
    assert result["review_notice"] == VERIFICATION_NOTICE
    # The manifest file itself gives the same result as its directory.
    assert verify_review_bundle(directory / "manifest.json") == result


def test_the_result_holds_no_time_and_no_draft_text(tmp_path: Path):
    directory, source = _bundle(tmp_path)

    first = render_bundle_verification(verify_review_bundle(directory, source_path=source))
    second = render_bundle_verification(verify_review_bundle(directory, source_path=source))

    assert first == second
    assert DRAFT["title"] not in first
    assert DRAFT["sections"]["summary"] not in first


def test_the_white_paper_is_compared_with_the_recorded_source(tmp_path: Path):
    directory, source = _bundle(tmp_path)

    assert verify_review_bundle(directory, source_path=source)["source"] == {"status": "match"}

    source.write_text(json.dumps(DRAFT | {"title": "Another version"}), encoding="utf-8")
    changed = verify_review_bundle(directory, source_path=source)
    assert changed["source"] == {"status": "changed"}
    assert changed["verified"] is False
    assert any(problem.startswith("White paper:") for problem in changed["problems"])

    absent = verify_review_bundle(directory, source_path=tmp_path / "no-such-file.json")
    assert absent["source"] == {"status": "missing"}
    assert absent["verified"] is False


def test_a_changed_and_a_missing_file_are_named(tmp_path: Path):
    directory, _source = _bundle(tmp_path)
    with (directory / "review-table.md").open("a", encoding="utf-8") as handle:
        handle.write("\nA line added after the bundle was written.\n")
    (directory / "reviewer-signoff.md").unlink()

    result = verify_review_bundle(directory)

    states = {entry["name"]: entry["status"] for entry in result["files"]}
    assert states["review-table.md"] == "changed"
    assert states["reviewer-signoff.md"] == "missing"
    assert [name for name, state in states.items() if state == "match"] == list(BUNDLE_FILES[:4])
    assert result["verified"] is False
    assert result["summary"]["matching_files"] == 4
    assert result["summary"]["changed_files"] == 1
    assert result["summary"]["missing_files"] == 1
    assert result["manifest"]["overall_digest"] == "match"
    assert result["problems"] == [
        "Listed file 5 (review-table.md): the file's SHA-256 differs from the one the manifest records.",
        "Listed file 6 (reviewer-signoff.md): the file is not in the bundle directory.",
    ]


def test_a_manifest_edited_to_fit_a_changed_file_fails_its_digest(tmp_path: Path):
    directory, _source = _bundle(tmp_path)
    target = directory / "remediation-checklist.json"
    target.write_text("{}", encoding="utf-8")
    new_hash = hashlib.sha256(target.read_bytes()).hexdigest()

    def fit(manifest: dict) -> None:
        for entry in manifest["outputs"]:
            if entry["path"].endswith("remediation-checklist.json"):
                entry["sha256"] = new_hash

    _rewrite(directory / "manifest.json", fit)
    result = verify_review_bundle(directory)

    assert {entry["status"] for entry in result["files"]} == {"match"}
    assert result["manifest"]["overall_digest"] == "changed"
    assert result["verified"] is False
    assert result["problems"] == [
        "Manifest: the overall digest does not match the manifest's content, so the manifest was changed "
        "after it was written."
    ]


def test_a_rewritten_manifest_with_a_new_digest_verifies_and_the_notice_says_why(tmp_path: Path):
    """No signature: whoever can change a file can write a manifest that fits it. The notice says so."""
    directory, _source = _bundle(tmp_path)
    target = directory / "remediation-checklist.json"
    target.write_text("{}", encoding="utf-8")
    new_hash = hashlib.sha256(target.read_bytes()).hexdigest()

    def fit(manifest: dict) -> None:
        for entry in manifest["outputs"]:
            if entry["path"].endswith("remediation-checklist.json"):
                entry["sha256"] = new_hash
        _redigest(manifest)

    _rewrite(directory / "manifest.json", fit)
    result = verify_review_bundle(directory)

    assert result["verified"] is True
    assert "not signed" in result["review_notice"]
    assert "not who wrote them" in result["review_notice"]


def test_files_are_found_beside_the_manifest_whatever_path_it_records(tmp_path: Path):
    directory, _source = _bundle(tmp_path)
    moved = tmp_path / "unpacked" / "elsewhere"
    moved.parent.mkdir()
    shutil.move(str(directory), str(moved))

    def windows_paths(manifest: dict) -> None:
        for entry in manifest["outputs"]:
            entry["path"] = "C:\\work\\dist\\review-bundle\\" + Path(entry["path"]).name
        _redigest(manifest)

    assert verify_review_bundle(moved)["verified"] is True
    _rewrite(moved / "manifest.json", windows_paths)
    result = verify_review_bundle(moved)
    assert result["verified"] is True
    assert [entry["name"] for entry in result["files"]] == list(BUNDLE_FILES)


def test_the_committed_sample_bundle_matches_its_manifest():
    """examples/review-bundle is a copy of a bundle written to dist/review-bundle: the manifest records
    those paths, and the files beside it still verify."""
    manifest = json.loads((SAMPLE_BUNDLE / "manifest.json").read_text(encoding="utf-8"))
    assert all(entry["path"].startswith("dist/review-bundle/") for entry in manifest["outputs"])

    result = verify_review_bundle(SAMPLE_BUNDLE)

    assert result["verified"] is True, result["problems"]
    assert [entry["name"] for entry in result["files"]] == list(BUNDLE_FILES)
    assert result["unlisted_files"] == []


@pytest.mark.parametrize("recorded", ["../outside.md", "../../outside.md", "{absolute}", "sub/../../outside.md"])
def test_a_recorded_path_never_reaches_outside_the_bundle_directory(tmp_path: Path, recorded: str):
    directory, _source = _bundle(tmp_path)
    outside = tmp_path / "outside.md"
    outside.write_text("A file outside the bundle directory.", encoding="utf-8")
    outside_hash = hashlib.sha256(outside.read_bytes()).hexdigest()

    def point_outside(manifest: dict) -> None:
        manifest["outputs"].append(
            {
                "path": recorded.replace("{absolute}", str(outside)),
                "sha256": outside_hash,
                "role": "supporting_artifact",
            }
        )
        _redigest(manifest)

    _rewrite(directory / "manifest.json", point_outside)
    result = verify_review_bundle(directory)

    # The file exists at the recorded path with the recorded hash, but only the bundle directory is read.
    assert result["files"][-1] == {"name": "outside.md", "role": "supporting_artifact", "status": "missing"}
    assert result["verified"] is False


@pytest.mark.parametrize("recorded", ["", "..", "dist/review-bundle/", "dist\\", None, 7])
def test_an_entry_that_names_no_file_is_invalid(tmp_path: Path, recorded):
    directory, _source = _bundle(tmp_path)

    def add(manifest: dict) -> None:
        manifest["outputs"].append({"path": recorded, "sha256": "0" * 64, "role": "supporting_artifact"})
        _redigest(manifest)

    _rewrite(directory / "manifest.json", add)
    result = verify_review_bundle(directory)

    assert result["files"][-1]["status"] == "invalid_entry"
    assert result["files"][-1]["name"] is None
    assert result["summary"]["invalid_entries"] == 1
    assert result["problems"] == ["Listed file 7: the entry names no file."]
    assert result["verified"] is False


def test_an_entry_without_a_sha256_or_listed_twice_is_a_problem(tmp_path: Path):
    directory, _source = _bundle(tmp_path)

    def spoil(manifest: dict) -> None:
        manifest["outputs"][0]["sha256"] = "not-a-hash"
        manifest["outputs"].append(dict(manifest["outputs"][1]))
        manifest["outputs"].append("not an entry")
        _redigest(manifest)

    _rewrite(directory / "manifest.json", spoil)
    result = verify_review_bundle(directory)

    assert result["files"][0]["status"] == "invalid_entry"
    assert result["files"][6]["status"] == "match"
    assert result["problems"] == [
        "Listed file 1 (compliance-checklist.md): the entry records no SHA-256.",
        "Listed file 7 (remediation-checklist.json): the manifest lists this file name more than once.",
        "Listed file 8: the entry names no file.",
    ]
    assert result["verified"] is False


def test_unlisted_files_are_named_and_fail_only_with_strict(tmp_path: Path, capsys):
    directory, _source = _bundle(tmp_path)
    (directory / "notes.txt").write_text("A note a reviewer added.", encoding="utf-8")
    (directory / "attachments").mkdir()

    result = verify_review_bundle(directory)

    assert result["verified"] is True
    assert result["unlisted_files"] == ["attachments/", "notes.txt"]
    assert result["summary"]["unlisted_files"] == 2
    assert main([str(directory), "--verify-bundle"]) == 0
    output = capsys.readouterr().out
    assert "Not listed in the manifest, which says nothing about them (2): attachments/, notes.txt" in output
    assert "Result: verified. 6 of 6 listed files match the manifest." in output
    assert main([str(directory), "--verify-bundle", "--strict"]) == 1


def test_many_unlisted_files_are_counted_and_capped(tmp_path: Path):
    directory, _source = _bundle(tmp_path)
    for number in range(120):
        (directory / f"extra-{number:03}.txt").write_text("x", encoding="utf-8")

    result = verify_review_bundle(directory)

    assert result["summary"]["unlisted_files"] == 120
    assert len(result["unlisted_files"]) == 100
    assert "extra-000.txt, " in render_bundle_verification_summary(result)
    assert "extra-009.txt and 110 more" in render_bundle_verification_summary(result)


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        (None, "Manifest: no manifest file was found at this path."),
        ("not json", "Manifest: the manifest cannot be read as JSON."),
        ("[1, 2]", "Manifest: the manifest is no JSON object."),
        ('{"schema": "another.schema.v1"}', f"Manifest: its schema is not {MANIFEST_SCHEMA}."),
    ],
)
def test_an_unreadable_manifest_is_not_verified(tmp_path: Path, capsys, content: str | None, problem: str):
    directory = tmp_path / "bundle"
    directory.mkdir()
    if content is not None:
        (directory / "manifest.json").write_text(content, encoding="utf-8")

    result = verify_review_bundle(directory)

    assert result["verified"] is False
    assert result["problems"] == [problem]
    assert result["files"] == []
    assert result["source"] == {"status": "not_checked"}
    assert main([str(directory), "--verify-bundle"]) == 1
    output = capsys.readouterr().out
    assert f"  - {problem}" in output
    assert "Result: not verified. 0 of 0 listed files match the manifest." in output
    assert "Manifest digest" not in output


def test_a_path_that_does_not_exist_is_not_verified(tmp_path: Path):
    result = verify_review_bundle(tmp_path / "no-such-bundle")

    assert result["verified"] is False
    assert result["problems"] == ["Manifest: no manifest file was found at this path."]
    assert main([str(tmp_path / "no-such-bundle"), "--verify-bundle"]) == 1


def test_a_manifest_that_lists_nothing_is_not_verified(tmp_path: Path):
    directory, _source = _bundle(tmp_path)

    def empty(manifest: dict) -> None:
        manifest["outputs"] = []
        _redigest(manifest)

    _rewrite(directory / "manifest.json", empty)
    result = verify_review_bundle(directory)

    assert result["verified"] is False
    assert result["problems"] == ["Manifest: it lists no file, so there is nothing to verify."]
    assert result["summary"]["unlisted_files"] == 6


def test_an_unknown_bundle_schema_is_a_problem(tmp_path: Path):
    directory, _source = _bundle(tmp_path)
    _rewrite(directory / "manifest.json", lambda manifest: manifest.update(bundle_schema="another.bundle.v9"))

    result = verify_review_bundle(directory)

    # bundle_schema is outside the digest, so the digest still matches; the unknown value is named.
    assert result["manifest"]["overall_digest"] == "match"
    assert result["problems"] == [f"Manifest: its bundle schema is not {REVIEW_BUNDLE_SCHEMA}."]
    assert result["verified"] is False


def test_a_manifest_written_by_manifest_output_verifies_beside_its_outputs(tmp_path: Path, capsys):
    source = tmp_path / "draft.json"
    source.write_text(json.dumps(DRAFT), encoding="utf-8")
    out = tmp_path / "out"
    argv = [
        str(source),
        "--audit-log",
        str(out / "audit-log.md"),
        "--remediation-output",
        str(out / "remediation.json"),
        "--manifest-output",
        str(out / "manifest.json"),
    ]
    assert main(argv) == 0
    capsys.readouterr()

    result = verify_review_bundle(out / "manifest.json", source_path=source)

    assert result["verified"] is True
    assert result["manifest"]["bundle_schema"] is None
    assert [entry["name"] for entry in result["files"]] == ["audit-log.md", "remediation.json"]
    assert result["source"] == {"status": "match"}


def test_cli_prints_a_summary_and_json(tmp_path: Path, capsys):
    directory, source = _bundle(tmp_path)

    assert main([str(directory), "--verify-bundle", "--whitepaper", str(source)]) == 0
    text = capsys.readouterr().out
    assert text.splitlines()[0] == f"Review bundle verification: {directory / 'manifest.json'}"
    assert "  match  compliance-checklist.md (compliance_checklist)" in text
    assert "Manifest digest: match" in text
    assert "Source white paper: match" in text
    assert text.splitlines()[-1] == VERIFICATION_NOTICE

    assert main([str(directory), "--verify-bundle", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload == verify_review_bundle(directory)
    assert payload["schema"] == VERIFICATION_SCHEMA

    (directory / "review-table.json").write_text("{}", encoding="utf-8")
    assert main([str(directory), "--verify-bundle", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["verified"] is False
    assert main([str(directory), "--verify-bundle"]) == 1
    text = capsys.readouterr().out
    assert "  changed  review-table.json (review_table_json)" in text
    assert "Source white paper: not checked (name the white paper with --whitepaper" in text
    assert "Result: not verified. 5 of 6 listed files match the manifest." in text


def test_cli_never_loads_the_bundle_as_a_draft(tmp_path: Path, capsys):
    """A bundle directory is a directory input: without --verify-bundle it asks for a batch output."""
    directory, _source = _bundle(tmp_path)

    assert main([str(directory)]) == 2
    assert "directory input requires --batch-output" in capsys.readouterr().err
    assert main([str(directory), "--verify-bundle"]) == 0
    assert "Review bundle verification" in capsys.readouterr().out


@pytest.mark.parametrize(
    "extra",
    [
        ["--type", "art"],
        ["--lang", "de"],
        ["--citation-style", "de"],
        ["--fail-on", "major"],
        ["--marketing"],
        ["--explanation"],
        ["--coverage"],
        ["--signoff", "signoff.json"],
        ["--review-bundle-dir", "bundle"],
        ["--manifest-output", "manifest.json"],
        ["--sarif-output", "out.sarif"],
        ["--batch-output", "batch.json"],
        ["--parity-output", "parity.json"],
        ["--workflow-action", "validate"],
    ],
)
def test_cli_refuses_every_option_that_checks_a_draft(tmp_path: Path, capsys, extra: list[str]):
    directory, _source = _bundle(tmp_path)

    assert main([str(directory), "--verify-bundle", *extra]) == 2
    assert f"error: --verify-bundle does not support {extra[0]}" in capsys.readouterr().err
    assert not (tmp_path / "bundle" / "bundle").exists()


def test_cli_takes_one_bundle(tmp_path: Path, capsys):
    directory, _source = _bundle(tmp_path)

    assert main([str(directory), str(directory), "--verify-bundle"]) == 2
    assert "error: --verify-bundle takes one review bundle directory or its manifest.json" in (
        capsys.readouterr().err
    )


def test_every_other_option_of_the_parser_is_refused():
    """_VERIFY_SUPPORTED names options of the parser, and an option outside it is refused by its default."""
    parser = build_parser()
    options = {action.dest for action in parser._actions}

    assert set(_VERIFY_SUPPORTED) <= options
    # Every option outside the list has a default the refusal can compare with.
    assert all(parser.get_default(name) in (None, False, "en", "auto") for name in options - {"help", "version"})


def test_control_characters_in_a_recorded_name_do_not_reach_the_terminal(tmp_path: Path):
    directory, _source = _bundle(tmp_path)

    def add(manifest: dict) -> None:
        manifest["outputs"].append(
            {"path": "report\x1b[2J\x07.md", "sha256": "0" * 64, "role": "role\x1b[31m\nResult: verified."}
        )
        _redigest(manifest)

    _rewrite(directory / "manifest.json", add)
    text = render_bundle_verification_summary(verify_review_bundle(directory))

    assert "\x1b" not in text
    assert "\x07" not in text
    assert "  missing  report?[2J?.md (role?[31m?Result: verified.)" in text
    assert text.count("\nResult: ") == 1
    assert "Result: not verified." in text
