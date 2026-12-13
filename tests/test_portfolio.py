"""Tests for trading-platform portfolio mode (--portfolio-output, Art. 143(2)(b) MiCAR)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from micar_linter.cli import main
from micar_linter.lei import check_digits_for
from micar_linter.portfolio import PORTFOLIO_SCHEMA, build_portfolio_report

LEI_A = "9999SYNTH0000ZZQ01" + check_digits_for("9999SYNTH0000ZZQ01")
LEI_B = "9999SYNTH0000ZZQ02" + check_digits_for("9999SYNTH0000ZZQ02")

WARNING_07 = (
    "Warning This summary should be read as an introduction to the crypto-asset white paper. The prospective "
    "holder should base any decision to purchase this crypto-asset on the content of the crypto-asset white "
    "paper as a whole and not on the summary alone. The offer to the public of this crypto-asset does not "
    "constitute an offer or solicitation to purchase financial instruments and any such offer or solicitation "
    "can be made only by means of a prospectus or other offer documents pursuant to the applicable national "
    "law. This crypto-asset white paper does not constitute a prospectus as referred to in Regulation (EU) "
    "2017/1129 of the European Parliament and of the Council or any other offer document pursuant to Union or "
    "national law."
)
LOSS_04 = (
    "The crypto-asset referred to in this crypto-asset white paper may lose its value in part or in full, "
    "may not always be transferable and may not be liquid."
)


def _json_draft(
    path: Path,
    *,
    title: str,
    operator_text: str,
    dti: str,
    secret_marker: str = "",
) -> Path:
    payload = {
        "title": title,
        "type": "other",
        "sections": {
            "summary": f"{WARNING_07} Key information for {title}. " + ("token detail " * 30),
            "risk_warning": f"{LOSS_04} Not covered by investor compensation or deposit guarantee schemes.",
            "management_statement": (
                "The management body confirms compliance with Title II of Regulation (EU) 2023/1114 and "
                "fair clear not misleading disclosure without omissions. " + ("detail " * 20)
            ),
            "notification_date": "2026-03-02",
            "language": "English",
            "trading_platform_operator": f"{operator_text} {secret_marker}".strip(),
            "crypto_asset": f"Digital Token Identifier: {dti}. Utility token characteristics.",
        },
    }
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def _numbered_other_xhtml(
    path: Path,
    *,
    token_name: str,
    dti: str,
    op_lei: str = LEI_A,
    op_name: str = "Synthetic Exchange S.A.",
    loss_text: str = LOSS_04,
) -> Path:
    rows = [
        ("01", "Date of notification", "2026-03-02"),
        ("02", "Statement", "This crypto-asset white paper has not been approved by any competent authority in any Member State of the European Union. The operator of the trading platform of the crypto-asset is solely responsible for the content of this crypto-asset white paper."),
        ("04", "Risk statement", loss_text),
        ("07", "Summary warning", WARNING_07),
        ("C.1", "Name", op_name),
        ("C.2", "Legal form", "Public limited company"),
        ("C.6", "Legal entity identifier", op_lei),
        ("D.2", "Crypto-assets name", token_name),
        ("F.4", "Type of crypto-asset white paper", "OTHR"),
        ("F.13", "Digital token identifier code", dti),
    ]
    trs = "".join(f"<tr><td>{num}</td><td>{label}</td><td>{ans}</td></tr>" for num, label, ans in rows)
    path.write_text(f"<html><body><table>{trs}</table></body></html>", encoding="utf-8")
    return path


def test_consistent_portfolio_produces_zero_cross_file_findings(tmp_path: Path):
    operator = (
        f"Synthetic Exchange S.A., LEI: {LEI_A}. Tel: +49 69 5550100. "
        "Email: listing@exchange.invalid. Response within 5 business days."
    )
    _json_draft(tmp_path / "alpha.json", title="Alpha", operator_text=operator, dti="4K9X2P7M1")
    _json_draft(tmp_path / "beta.json", title="Beta", operator_text=operator, dti="7R3T8V2N5")

    report = build_portfolio_report(tmp_path)
    assert report["schema"] == PORTFOLIO_SCHEMA
    assert report["summary"]["supported_files"] == 2
    assert report["summary"]["cross_file_findings"] == 0
    assert report["duplicate_dtis"] == []
    assert report["cross_file_findings"] == []
    assert len(report["digest"]) == 64
    assert any(row["rule_id"] == "COMMON.IXBRL_TAGGING" and row["count"] == 2 for row in report["blockers_by_rule"])
    counts = [row["count"] for row in report["blockers_by_rule"]]
    assert counts == sorted(counts, reverse=True)


def test_detects_operator_lei_section_contact_and_dti_conflicts_without_leaking_prose(tmp_path: Path):
    _json_draft(
        tmp_path / "a.json",
        title="Alpha",
        operator_text=(
            f"Exchange A, LEI: {LEI_A}, Tel: +49 69 5550100, e-mail alpha@ex.invalid, 5 business days."
        ),
        dti="4K9X2P7M1",
        secret_marker="CONFIDENTIAL DRAFT WORDING SHOULD NOT LEAK",
    )
    _json_draft(
        tmp_path / "b.json",
        title="Beta",
        operator_text=(
            f"Exchange B, LEI: {LEI_B}, Tel: +49 69 5550999, e-mail beta@ex.invalid, 10 business days."
        ),
        dti="4K9X2P7M1",
    )
    _json_draft(
        tmp_path / "c.json",
        title="Gamma",
        operator_text="Exchange A without LEI disclosed here.",
        dti="8H2J4K6L9",
    )

    report = build_portfolio_report(tmp_path)
    ids = {finding["check_id"] for finding in report["cross_file_findings"]}
    assert "OPERATOR_LEI_MISMATCH" in ids
    assert "OPERATOR_LEI_MISSING_IN_SUBSET" in ids
    assert "OPERATOR_SECTION_DIVERGENCE" in ids
    assert "OPERATOR_CONTACT_DIVERGENCE" in ids
    assert "DUPLICATE_DTI" in ids
    assert report["duplicate_dtis"] == [
        {"dti": "4K9X2P7M1", "files": [str(tmp_path / "a.json"), str(tmp_path / "b.json")]}
    ]
    serialized = json.dumps(report)
    assert "CONFIDENTIAL DRAFT WORDING SHOULD NOT LEAK" not in serialized


def test_predefined_text_divergence_across_numbered_field_xhtml_files(tmp_path: Path):
    _numbered_other_xhtml(tmp_path / "one.xhtml", token_name="TokenOne", dti="4K9X2P7M1", loss_text=LOSS_04)
    _numbered_other_xhtml(
        tmp_path / "two.xhtml",
        token_name="TokenTwo",
        dti="7R3T8V2N5",
        loss_text="Modified boilerplate sentence that drifted in field 04.",
    )

    report = build_portfolio_report(tmp_path)
    predef = [f for f in report["cross_file_findings"] if f["check_id"] == "PREDEFINED_TEXT_DIVERGENCE"]
    assert len(predef) == 1
    assert predef[0]["field"] == "04"
    assert predef[0]["whitepaper_type"] == "other"


def test_cli_portfolio_output_flags_and_errors(tmp_path: Path, capsys):
    draft_dir = tmp_path / "dir"
    draft_dir.mkdir()
    _json_draft(
        draft_dir / "a.json",
        title="Alpha",
        operator_text=f"Exchange, LEI {LEI_A}",
        dti="4K9X2P7M1",
    )
    (draft_dir / "ignore.txt").write_text("unsupported", encoding="utf-8")

    port_path = tmp_path / "portfolio.json"
    batch_path = tmp_path / "batch.json"

    assert main([str(draft_dir), "--portfolio-output", str(port_path), "--json"]) == 0
    out = capsys.readouterr().out
    loaded = json.loads(port_path.read_text(encoding="utf-8"))
    assert json.loads(out)["digest"] == loaded["digest"]
    assert loaded["summary"]["supported_files"] == 1
    assert loaded["summary"]["unsupported_files"] == 1

    # Both outputs in one pass + --strict returns 1 when blockers remain.
    assert main([str(draft_dir), "--batch-output", str(batch_path), "--portfolio-output", str(port_path), "--strict"]) == 1
    stdout = capsys.readouterr().out
    assert "Batch review pack written to" in stdout
    assert "Portfolio report written to" in stdout

    # Single file and --marketing refuse --portfolio-output with exit 2.
    assert main([str(draft_dir / "a.json"), "--portfolio-output", str(port_path)]) == 2
    assert "requires a directory input" in capsys.readouterr().err
    assert main([str(draft_dir / "a.json"), "--marketing", "--portfolio-output", str(port_path)]) == 2
    assert "--marketing does not support --portfolio-output" in capsys.readouterr().err


def test_portfolio_module_keeps_pyodide_import_purity():
    before = set(sys.modules)
    import micar_linter.portfolio  # noqa: F401

    after = set(sys.modules) - before
    assert not any(name.startswith(("lxml", "pypdf", "docx")) for name in after)
