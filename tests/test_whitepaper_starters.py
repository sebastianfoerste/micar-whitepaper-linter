"""The starter files of templates/whitepaper-starter/ and their check, scripts/check_whitepaper_starter.py."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from micar_linter import cli
from micar_linter.linter import lint_whitepaper
from micar_linter.rules import RULESETS
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_whitepaper_starter as check  # noqa: E402

TEMPLATE = ROOT / "templates" / "whitepaper-starter"
STARTERS = {name: TEMPLATE / "starters" / f"{name}.json" for name in ("other", "art", "emt")}
REGIMES = pytest.mark.parametrize("name", ["other", "art", "emt"])


def _sections_the_rules_read(name: str) -> set[str]:
    # The format gate has no drafting section: ixbrl_tagging is the key its finding is reported under.
    return {rule.section for rule in RULESETS[WhitepaperType(name)]} - {"ixbrl_tagging"}


# --- The starter files ---


@REGIMES
def test_an_untouched_starter_passes_no_rule_and_warns_about_no_key(name: str):
    report = lint_whitepaper(load_whitepaper(STARTERS[name]))
    assert report.whitepaper_type is WhitepaperType(name)
    assert [f.rule.rule_id for f in report.findings if f.passed] == []
    assert [warning for warning in report.warnings if "Unrecognized section key" in warning] == []


@REGIMES
def test_an_untouched_starter_reports_every_drafting_section_as_missing(name: str):
    # ANNEX_II.G.DEPOSIT_FLOOR_REVIEW asks for a review where the draft does not characterise the reserve.
    report = lint_whitepaper(load_whitepaper(STARTERS[name]))
    assert {f.rule.rule_id for f in report.findings if f.status != "missing"} <= {
        "ANNEX_II.G.DEPOSIT_FLOOR_REVIEW"
    }


@REGIMES
@pytest.mark.parametrize("lead", ["", "Draft. REPLACE: ", "**REPLACE:** "])
def test_a_note_whose_marker_no_longer_opens_it_passes_no_content_rule(tmp_path: Path, name: str, lead: str):
        # The linter knows a note by the marker that opens it. A user who removes the marker, or writes before it, and
        # leaves the note must not read a Pass for a disclosure nobody wrote. The future-value and absolute-claims
        # rules pass where the draft makes no such assertion, and the notes make none.
    starter = json.loads(STARTERS[name].read_text(encoding="utf-8"))
    starter["sections"] = {
        key: lead + text.removeprefix("REPLACE:").strip() for key, text in starter["sections"].items()
    }
    path = tmp_path / "whitepaper.json"
    path.write_text(json.dumps(starter, ensure_ascii=False), encoding="utf-8")
    report = lint_whitepaper(load_whitepaper(path))
    passed = {f.rule.rule_id for f in report.findings if f.passed}
    assert passed <= {"ANNEX_I.FUTURE_VALUE", "ANNEX_II.FUTURE_VALUE", "COMMON.ABSOLUTE_CLAIMS"}


def test_the_operator_note_names_every_person_of_art_6_1_second_subparagraph():
    # Art. 6(1), second subparagraph, MiCAR and field C.13 of Table 2 ask for the reason only where the white paper
    # is drawn up by a person other than the four named here.
    starter = json.loads(STARTERS["other"].read_text(encoding="utf-8"))
    note = starter["sections"]["trading_platform_operator"]
    assert (
        "other than the offeror, the person seeking admission to trading, the issuer and the operator" in note
    )


@REGIMES
def test_a_starter_holds_exactly_the_sections_its_rules_read(name: str):
    starter = json.loads(STARTERS[name].read_text(encoding="utf-8"))
    assert set(starter) == {"title", "type", "sections"}
    assert starter["type"] == name
    assert starter["title"].startswith("REPLACE:")
    assert set(starter["sections"]) == _sections_the_rules_read(name)


@REGIMES
def test_an_untouched_starter_fails_every_gate_with_every_gate_acknowledged(tmp_path: Path, name: str):
    draft = STARTERS[name]
    gates = ["COMMON.IXBRL_TAGGING"] + (["ANNEX_II.G.DEPOSIT_FLOOR_REVIEW"] if name == "art" else [])
    signoff = tmp_path / "signoff.json"
    signoff.write_text(
        json.dumps(
            {
                "schema": "micar-whitepaper-linter.signoff.v1",
                "acknowledgements": [
                    {
                        "rule_id": gate,
                        "sha256": hashlib.sha256(draft.read_bytes()).hexdigest(),
                        "reviewer": "Example reviewer",
                        "date": "2026-12-01",
                        "note": "Checked outside the linter (synthetic test entry).",
                    }
                    for gate in gates
                ],
            }
        ),
        encoding="utf-8",
    )
    for gate in (["--strict"], ["--fail-on", "blocker"], ["--fail-on", "major"], ["--fail-on", "minor"]):
        assert cli.main([str(draft), *gate]) == 1
        assert cli.main([str(draft), *gate, "--signoff", str(signoff)]) == 1


def test_the_default_draft_is_the_starter_of_its_type():
    assert (TEMPLATE / "whitepaper.json").read_bytes() == STARTERS["art"].read_bytes()


def test_the_readme_names_every_starter_and_the_sections_are_not_added_by_hand():
    readme = (TEMPLATE / "README.md").read_text(encoding="utf-8")
    for name in STARTERS:
        assert f"`starters/{name}.json`" in readme
    assert "Add those sections" not in readme


# --- The check of the starter template (make template-check) ---


def test_the_check_mirrors_the_sections_the_rules_read():
    # The check runs under the system python3 without the package, so it holds a copy of the section keys.
    assert {name: set(keys) for name, keys in check.SECTION_KEYS.items()} == {
        whitepaper_type.value: _sections_the_rules_read(whitepaper_type.value) for whitepaper_type in RULESETS
    }


def test_the_check_runs_without_the_package():
    completed = subprocess.run(
        [sys.executable, "-S", "-E", str(SCRIPTS_DIR / "check_whitepaper_starter.py")],
        capture_output=True,
        text=True,
        check=False,
    )
    assert (completed.returncode, completed.stdout, completed.stderr) == (
        0,
        "whitepaper starter contract passed\n",
        "",
    )


@pytest.fixture
def template(tmp_path: Path) -> Path:
    copy = tmp_path / "template"
    shutil.copytree(TEMPLATE, copy)
    return copy


def _edit(path: Path, change: Callable[[dict[str, Any]], object]) -> None:
    payload = json.loads(path.read_text(encoding="utf-8"))
    change(payload)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_the_check_accepts_the_template(template: Path):
    check.check_template(template)


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda draft: draft.update(title="Example Token White Paper"), "title must open with 'REPLACE:'"),
        (lambda draft: draft.update(title=None), "title must open with 'REPLACE:'"),
        (lambda draft: draft.update(ixbrl_validated=True), "top-level keys must be sections, title, type"),
        (lambda draft: draft.pop("title"), "top-level keys must be sections, title, type"),
        (lambda draft: draft.update(type="art"), "type must be 'emt'"),
        (lambda draft: draft["sections"].pop("safeguarding"), "missing section(s) safeguarding"),
        (lambda draft: draft["sections"].update(redemption="REPLACE: x"), "unread section(s) redemption"),
        (
            lambda draft: draft["sections"].update(emt="The Example e-money token."),
            "section(s) emt must open with 'REPLACE:'",
        ),
        (lambda draft: draft["sections"].update(emt="REPLACE:"), "section(s) emt must open with 'REPLACE:'"),
        (lambda draft: draft["sections"].update(emt="REPLACE:  "), "section(s) emt must open with 'REPLACE:'"),
        (lambda draft: draft["sections"].update(emt=["REPLACE:"]), "section(s) emt must open with"),
        (lambda draft: draft.update(sections={}), "missing section(s) emt, environmental_impact"),
        (lambda draft: draft.update(sections=[]), "sections must be an object"),
    ],
)
def test_the_check_refuses_a_starter_that_could_mislead(
    template: Path, change: Callable[[dict[str, Any]], object], message: str
):
    _edit(template / "starters" / "emt.json", change)
    with pytest.raises(SystemExit) as error:
        check.check_template(template)
    assert "starters/emt.json" in str(error.value)
    assert message in str(error.value)


def test_the_check_refuses_a_starter_that_is_no_object(template: Path):
    (template / "starters" / "other.json").write_text("[]", encoding="utf-8")
    with pytest.raises(SystemExit, match=r"starters/other\.json: must be a JSON object"):
        check.check_template(template)


@pytest.mark.parametrize("name", ["starters/emt.json", "whitepaper.json"])
@pytest.mark.parametrize("content", [b"{", b'{"title": "\xff"}'])
def test_the_check_names_a_file_that_is_no_json(template: Path, name: str, content: bytes):
    (template / name).write_bytes(content)
    with pytest.raises(SystemExit, match=f"{name}: is no readable JSON"):
        check.check_template(template)


@pytest.mark.parametrize("content", ["[]", '{"type": "casp"}', '{"type": ["art"]}'])
def test_the_check_refuses_a_default_draft_of_no_type(template: Path, content: str):
    (template / "whitepaper.json").write_text(content, encoding="utf-8")
    with pytest.raises(SystemExit, match=r"whitepaper\.json type must be art, emt or other"):
        check.check_template(template)


def test_the_check_refuses_a_default_draft_that_differs_from_its_starter(template: Path):
    _edit(template / "whitepaper.json", lambda draft: draft["sections"].update(risks="REPLACE: Other text."))
    with pytest.raises(SystemExit, match=r"whitepaper\.json must be a copy of starters/art\.json"):
        check.check_template(template)


def test_the_default_draft_may_be_another_starter(template: Path):
    shutil.copy(template / "starters" / "emt.json", template / "whitepaper.json")
    check.check_template(template)


@pytest.mark.parametrize("name", ["other", "art", "emt"])
def test_the_check_refuses_a_missing_starter(template: Path, name: str):
    (template / "starters" / f"{name}.json").unlink()
    with pytest.raises(SystemExit, match=rf"missing template files: starters/{name}\.json"):
        check.check_template(template)


def test_the_check_refuses_a_starter_for_no_type(template: Path):
    shutil.copy(template / "starters" / "emt.json", template / "starters" / "casp.json")
    with pytest.raises(SystemExit, match=r"unknown starter files: casp\.json"):
        check.check_template(template)


def test_the_check_keeps_the_workflow_contract(template: Path):
    workflow = template / ".github" / "workflows" / "micar-lint.yml"
    workflow.write_text(
        workflow.read_text(encoding="utf-8").replace("strict: 'false'", "strict: 'true'"), encoding="utf-8"
    )
    with pytest.raises(SystemExit, match="template workflow contract changed: strict: 'false'"):
        check.check_template(template)


# --- The README of the public template against the canonical one ---


@pytest.fixture
def repository(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A repository with two committed versions of the template README and a third in the working tree."""
    root = tmp_path / "repository"
    readme = root / "templates" / "whitepaper-starter" / "README.md"
    readme.parent.mkdir(parents=True)

    def git(*arguments: str) -> None:
        identity = ["-c", "user.name=Example", "-c", "user.email=example@example.invalid"]
        subprocess.run(
            ["git", *identity, "-c", "commit.gpgsign=false", *arguments],
            cwd=root,
            check=True,
            capture_output=True,
        )

    git("init", "--quiet")
    for text in ("First version\n", "Second version\n"):
        readme.write_text(text, encoding="utf-8")
        git("add", "--all")
        git("commit", "--quiet", "--message", text)
    readme.write_text("Third version\n", encoding="utf-8")
    monkeypatch.setattr(check, "ROOT", root)
    monkeypatch.setattr(check, "TEMPLATE", root / "templates" / "whitepaper-starter")
    return root


def _released(repository: Path, text: str) -> Path:
    path = repository.parent / "released.md"
    path.write_text(text, encoding="utf-8")
    return path


def test_a_released_readme_equal_to_the_canonical_one_passes(repository: Path, capsys):
    check.check_released_readme(_released(repository, "Third version\n"))
    assert capsys.readouterr().out == "the released README equals the canonical one\n"


def test_a_released_readme_from_an_earlier_commit_passes_and_shows_the_difference(repository: Path, capsys):
    check.check_released_readme(_released(repository, "First version\n"))
    output = capsys.readouterr().out
    assert "-First version" in output
    assert "+Third version" in output
    assert "the released README is an earlier committed version" in output


def test_a_readme_changed_in_the_public_repository_alone_fails(repository: Path, capsys):
    with pytest.raises(SystemExit, match="matches no committed version"):
        check.check_released_readme(_released(repository, "First version, edited there\n"))
    assert "-First version, edited there" in capsys.readouterr().out


def test_a_released_readme_that_cannot_be_read_fails(repository: Path):
    with pytest.raises(SystemExit, match="cannot read the released README"):
        check.check_released_readme(repository / "absent.md")


def test_the_command_compares_the_released_readme_after_the_contract(capsys):
    assert check.main(["--released-readme", str(TEMPLATE / "README.md")]) == 0
    assert capsys.readouterr().out == (
        "whitepaper starter contract passed\nthe released README equals the canonical one\n"
    )
