"""The severity threshold of the exit code, --fail-on (ADR 0016).

--strict is --fail-on blocker. Every level counts blockers, so no level is looser than --strict, and the
conditions of ADR 0008 (output files, a file that could not be linted, no file linted) hold at each level.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_signoff import FILLER, gate_only_draft, signoff

from micar_linter import cli, review_table, workspace
from micar_linter.cli import main
from micar_linter.linter import Report, lint_explanation, lint_marketing, lint_whitepaper
from micar_linter.review_table import build_review_table, open_rows
from micar_linter.rules.base import Finding, Rule, Severity
from micar_linter.signoff import Acknowledgement
from micar_linter.whitepaper import (
    WhitepaperType,
    load_explanation,
    load_marketing_communication,
    load_whitepaper,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
INCOMPLETE = EXAMPLES / "incomplete.json"
OTHER = EXAMPLES / "other-crypto-asset.json"
LEVELS = ("blocker", "major", "minor")
GATE = "COMMON.IXBRL_TAGGING"


def _finding(severity: Severity, status: str, rule_id: str | None = None) -> Finding:
    rule = Rule(rule_id or f"SYNTHETIC.{severity.name}.{status}", "", "summary", "", severity=severity)
    return Finding(rule, status, 0)


def _report(*findings: Finding, acknowledged: tuple[str, ...] = ()) -> Report:
    acks = tuple(Acknowledgement(rule_id, "0" * 64, "Reviewer", "2026-12-22", "Note") for rule_id in acknowledged)
    return Report("Synthetic", WhitepaperType.OTHER, findings, acknowledged=acks)


def _open_only(tmp_path: Path, severity: str | None) -> Path:
    """The draft whose sole open blocker is the format gate, with its other open findings of `severity` only
    (None: with none)."""
    path = gate_only_draft(tmp_path)
    draft = json.loads(path.read_text(encoding="utf-8"))
    sections = draft["sections"]
    if severity != "MAJOR":
        sections["issuer"] += " The registered address of the issuer is the registered address of the offeror."
        sections["environmental_impact"] += FILLER * 2
    if severity == "MINOR":
        del sections["trading_platform_operator"]
    path.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    findings = lint_whitepaper(load_whitepaper(path)).findings
    assert {name for rule_id, name in _open(findings).items() if rule_id != GATE} == (
        {severity} if severity else set()
    )
    return path


def _open(findings: tuple[Finding, ...]) -> dict[str, str]:
    return {f.rule.rule_id: f.rule.severity.name for f in findings if not f.passed}


# --- Severity ranking ---------------------------------------------------------------------------------------


@pytest.mark.parametrize("status", ["review", "missing"])
def test_a_level_counts_open_findings_of_its_severity_and_above(status: str):
    report = _report(*(_finding(severity, status) for severity in Severity))
    counted = {level: {f.rule.severity.name for f in report.open_at(level)} for level in Severity}
    assert counted == {
        Severity.BLOCKER: {"BLOCKER"},
        Severity.MAJOR: {"BLOCKER", "MAJOR"},
        Severity.MINOR: {"BLOCKER", "MAJOR", "MINOR"},
    }


@pytest.mark.parametrize("level", Severity)
def test_no_level_counts_a_pass_or_an_acknowledged_gate(level: Severity):
    passed = tuple(_finding(severity, "pass") for severity in Severity)
    gate = _finding(Severity.BLOCKER, "missing", GATE)
    assert _report(*passed, gate).open_at(level) == (gate,)
    assert _report(*passed, gate, acknowledged=(GATE,)).open_at(level) == ()


def test_open_blockers_is_the_blocker_level():
    findings = tuple(_finding(severity, "review") for severity in Severity)
    report = _report(*findings, _finding(Severity.BLOCKER, "missing", GATE), acknowledged=(GATE,))
    assert report.open_blockers == report.open_at(Severity.BLOCKER)


def test_open_rows_of_a_review_table_follow_the_report():
    report = lint_whitepaper(load_whitepaper(INCOMPLETE))
    table = build_review_table(report)
    for level in Severity:
        assert [row["rule_id"] for row in open_rows(table, level)] == [
            finding.rule.rule_id for finding in report.open_at(level)
        ]
    assert len(open_rows(table, Severity.BLOCKER)) == table["summary"]["blockers"]


# --- Command line, one white paper --------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["critical", "MAJOR", "2", ""])
def test_an_unknown_level_exits_2(value: str, capsys):
    with pytest.raises(SystemExit) as exc:
        main([str(INCOMPLETE), "--fail-on", value])
    assert exc.value.code == 2
    assert "--fail-on: invalid choice" in capsys.readouterr().err


def test_the_help_names_the_levels_and_the_alias(capsys):
    with pytest.raises(SystemExit):
        main(["--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "--fail-on {blocker,major,minor}" in text
    assert "--strict is the same as --fail-on blocker" in text


@pytest.mark.parametrize("level", LEVELS)
def test_the_format_gate_keeps_every_level_failing_without_a_signoff(tmp_path: Path, level: str):
    draft = _open_only(tmp_path, None)
    assert main([str(draft)]) == 0
    assert main([str(draft), "--fail-on", level]) == 1


@pytest.mark.parametrize(
    ("open_severity", "codes"),
    [
        (None, {"blocker": 0, "major": 0, "minor": 0}),
        ("MINOR", {"blocker": 0, "major": 0, "minor": 1}),
        ("MAJOR", {"blocker": 0, "major": 1, "minor": 1}),
    ],
)
def test_exit_code_per_level_with_an_acknowledged_gate(tmp_path: Path, open_severity, codes):
    draft = _open_only(tmp_path, open_severity)
    args = [str(draft), "--signoff", str(signoff(tmp_path, draft, GATE))]
    assert main(args) == 0
    assert {level: main([*args, "--fail-on", level]) for level in LEVELS} == codes
    # --strict beside a level neither loosens nor tightens it.
    assert {level: main([*args, "--strict", "--fail-on", level]) for level in LEVELS} == codes
    assert main([*args, "--strict"]) == codes["blocker"]


@pytest.mark.parametrize("level", LEVELS)
def test_a_changed_file_voids_the_signoff_at_every_level(tmp_path: Path, level: str):
    draft = _open_only(tmp_path, None)
    sign = signoff(tmp_path, draft, GATE)
    draft.write_text(draft.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    assert main([str(draft), "--signoff", str(sign), "--fail-on", level]) == 1


@pytest.mark.parametrize("level", LEVELS)
def test_a_content_blocker_fails_every_level_beside_acknowledged_gates(tmp_path: Path, level: str):
    draft = tmp_path / "art.json"
    shutil.copy(EXAMPLES / "art-stablecoin.json", draft)
    sign = signoff(tmp_path, draft, GATE, "ANNEX_II.G.DEPOSIT_FLOOR_REVIEW")
    assert main([str(draft), "--signoff", str(sign), "--fail-on", level]) == 1


def test_the_flag_changes_no_output(tmp_path: Path, capsys):
    outputs = []
    for index, flags in enumerate(([], ["--strict"], ["--fail-on", "minor"])):
        files = [tmp_path / f"{index}.{suffix}" for suffix in ("sarif", "md", "txt")]
        names = ("--sarif-output", "--summary-output", "--annotations-output")
        args = [part for name, path in zip(names, files, strict=True) for part in (name, str(path))]
        assert main([str(INCOMPLETE), "--json", *args, *flags]) == (1 if flags else 0)
        outputs.append((capsys.readouterr().out, *(path.read_text(encoding="utf-8") for path in files)))
    assert outputs[0] == outputs[1] == outputs[2]


# --- --strict is --fail-on blocker in every mode with a severity ----------------------------------------------


def _alias_cases(tmp_path: Path) -> dict[str, list[str]]:
    drafts = tmp_path / "drafts"
    drafts.mkdir()
    shutil.copy(INCOMPLETE, drafts / "incomplete.json")
    marketing, explanation = EXAMPLES / "marketing-other.md", EXAMPLES / "explanation-other.md"
    return {
        "single": [str(INCOMPLETE)],
        "coverage": [str(INCOMPLETE), "--coverage"],
        "marketing-clean": [str(marketing), "--marketing", "--whitepaper", str(OTHER)],
        "marketing-open": [str(EXAMPLES / "marketing-incomplete.md"), "--marketing"],
        "explanation-clean": [str(explanation), "--explanation", "--whitepaper", str(OTHER)],
        "explanation-open": [str(EXAMPLES / "explanation-incomplete.md"), "--explanation"],
        "comparison": [str(INCOMPLETE), str(OTHER), "--compare-review-table-output", str(tmp_path / "c.json")],
        "workspace": [str(INCOMPLETE), "--workspace-output", str(tmp_path / "w.json")],
        "batch": [str(drafts), "--batch-output", str(tmp_path / "b.json")],
        "portfolio": [str(drafts), "--portfolio-output", str(tmp_path / "p.json")],
    }


@pytest.mark.parametrize(
    ("case", "code"),
    [
        ("single", 1),
        ("coverage", 1),
        ("marketing-clean", 0),
        ("marketing-open", 1),
        ("explanation-clean", 0),
        ("explanation-open", 1),
        ("comparison", 1),
        ("workspace", 1),
        ("batch", 1),
        ("portfolio", 1),
    ],
)
def test_strict_is_fail_on_blocker_in_every_mode(tmp_path: Path, capsys, case: str, code: int):
    args = _alias_cases(tmp_path)[case]
    assert main(args) == 0
    capsys.readouterr()
    assert main([*args, "--strict"]) == code
    strict = capsys.readouterr()
    assert main([*args, "--fail-on", "blocker"]) == code
    assert capsys.readouterr() == strict
    for level in ("major", "minor"):
        assert main([*args, "--fail-on", level]) == code


# --- Marketing communications and explanations ----------------------------------------------------------------


def test_marketing_level_follows_the_severity_of_the_open_finding(tmp_path: Path):
    text = (EXAMPLES / "marketing-other.md").read_text(encoding="utf-8")
    path = tmp_path / "marketing.md"
    path.write_text(text + "\nThe token offers guaranteed returns.\n", encoding="utf-8")
    findings = lint_marketing(load_marketing_communication(path)).findings
    assert _open(findings) == {"MARKETING.MISLEADING_CLAIMS": "MAJOR"}
    args = [str(path), "--marketing"]
    assert [main([*args, "--fail-on", level]) for level in LEVELS] == [0, 1, 1]


def test_explanation_level_follows_the_severity_of_the_open_finding(tmp_path: Path):
    path = tmp_path / "explanation.md"
    text = (EXAMPLES / "explanation-other.md").read_text(encoding="utf-8")
    path.write_text(text.replace("2026-02-27", "TBD"), encoding="utf-8")
    findings = lint_explanation(load_explanation(path)).findings
    assert _open(findings) == {"EXPLANATION.ISSUE_DATE": "MAJOR"}
    args = [str(path), "--explanation"]
    assert [main([*args, "--fail-on", level]) for level in LEVELS] == [0, 1, 1]


# --- The conditions of ADR 0008 at every level ------------------------------------------------------------------


@pytest.mark.parametrize("level", LEVELS)
def test_coverage_keeps_the_level_and_the_output_files(tmp_path: Path, capsys, level: str):
    sarif = tmp_path / "out.sarif"
    assert main([str(INCOMPLETE), "--coverage", "--fail-on", level, "--sarif-output", str(sarif)]) == 1
    assert "Coverage Matrix" in capsys.readouterr().out
    assert json.loads(sarif.read_text(encoding="utf-8"))["version"] == "2.1.0"


@pytest.mark.parametrize("output", ["--batch-output", "--portfolio-output"])
@pytest.mark.parametrize("level", LEVELS)
def test_a_directory_run_that_linted_no_file_fails_every_level(tmp_path: Path, level: str, output: str):
    source = tmp_path / "drafts"
    source.mkdir()
    args = [str(source), output, str(tmp_path / "out.json")]
    assert main(args) == 0
    assert main([*args, "--fail-on", level]) == 1


def _scan(monkeypatch, *findings: Finding, warnings: tuple[str, ...] = ()) -> None:
    """Let a directory run see one linted file with these findings. A never-pass gate stays open in every
    scanned white paper, so only a report built here can show what the level and a failed file each do."""
    monkeypatch.setattr(
        cli,
        "collect_batch_entries",
        lambda root: (
            [(OTHER, "0" * 64, load_whitepaper(OTHER), _report(*findings))],
            list(warnings),
        ),
    )


@pytest.mark.parametrize("output", ["--batch-output", "--portfolio-output"])
@pytest.mark.parametrize("level", LEVELS)
def test_a_file_that_could_not_be_linted_fails_every_level(tmp_path: Path, monkeypatch, level: str, output: str):
    args = [str(tmp_path), output, str(tmp_path / "out.json"), "--fail-on", level]
    clean = _finding(Severity.BLOCKER, "pass")
    _scan(monkeypatch, clean)
    assert main(args) == 0
    _scan(monkeypatch, clean, warnings=("lint-failed:draft.xhtml:needs --type",))
    assert main(args) == 1


@pytest.mark.parametrize("output", ["--batch-output", "--portfolio-output"])
@pytest.mark.parametrize(
    ("severity", "codes"),
    [(Severity.BLOCKER, [1, 1, 1]), (Severity.MAJOR, [0, 1, 1]), (Severity.MINOR, [0, 0, 1])],
)
def test_directory_level_follows_the_severity(tmp_path: Path, monkeypatch, severity, codes, output: str):
    _scan(monkeypatch, _finding(severity, "review"))
    args = [str(tmp_path), output, str(tmp_path / "out.json")]
    assert [main([*args, "--fail-on", level]) for level in LEVELS] == codes
    assert main([*args, "--strict"]) == codes[0]


# --- Several drafts in one comparison or workspace --------------------------------------------------------------


@pytest.mark.parametrize("mode", ["comparison", "workspace"])
@pytest.mark.parametrize(
    ("severity", "codes"),
    [(Severity.BLOCKER, [1, 1, 1]), (Severity.MAJOR, [0, 1, 1]), (Severity.MINOR, [0, 0, 1])],
)
def test_several_drafts_follow_the_severity_open_in_any_of_them(
    tmp_path: Path, monkeypatch, severity, codes, mode: str
):
    # As in _scan, only a report built here can lack an open blocker. The open finding is in the second draft.
    def lint(whitepaper):
        is_second = whitepaper.type is WhitepaperType.EMT
        return _report(_finding(severity, "review" if is_second else "pass", "SYNTHETIC.RULE"))

    monkeypatch.setattr(review_table, "lint_whitepaper", lint)
    monkeypatch.setattr(workspace, "lint_whitepaper", lint)
    option = {"comparison": "--compare-review-table-output", "workspace": "--workspace-output"}[mode]
    args = [str(OTHER), str(EXAMPLES / "emt-token.json"), option, str(tmp_path / "out.json")]
    assert main(args) == 0
    assert [main([*args, "--fail-on", level]) for level in LEVELS] == codes
    assert main([*args, "--strict"]) == codes[0]


@pytest.mark.parametrize("option", ["--compare-review-table-output", "--workspace-output", "--batch-output"])
def test_modes_for_several_drafts_take_no_signoff_at_any_level(tmp_path: Path, capsys, option: str):
    draft = gate_only_draft(tmp_path)
    sign = signoff(tmp_path, draft, GATE)
    paths = [str(tmp_path)] if option == "--batch-output" else [str(draft), str(draft)]
    args = [*paths, option, str(tmp_path / "out.json"), "--signoff", str(sign)]
    for level in LEVELS:
        assert main([*args, "--fail-on", level]) == 2
        assert "--signoff applies to a single white paper file" in capsys.readouterr().err


# --- Modes whose results have no severity ---------------------------------------------------------------------


@pytest.mark.parametrize("level", LEVELS)
def test_modes_without_severities_refuse_a_level(tmp_path: Path, capsys, level: str):
    out = tmp_path / "out.json"
    parity = [str(OTHER), str(OTHER), "--parity-output", str(out), "--fail-on", level]
    modification = [str(OTHER), "--previous", str(OTHER), "--modification-output", str(out), "--fail-on", level]
    for args, name in ((parity, "--parity-output"), (modification, "--modification-output")):
        assert main(args) == 2
        assert f"error: {name} does not support --fail-on" in capsys.readouterr().err
        assert not out.exists()
