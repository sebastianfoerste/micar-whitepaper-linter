"""Synthetic Word drafts for the CLI loader and the browser bridge. No real issuer text."""

from __future__ import annotations

import base64
import json
import runpy
from pathlib import Path

import docx
import pytest

from micar_linter.linter import lint_whitepaper
from micar_linter.report import render_json, render_text
from micar_linter.whitepaper import WhitepaperType, load_whitepaper

ROOT = Path(__file__).resolve().parents[1]


def _heading_draft(path: Path, *, german: bool = False) -> Path:
    document = docx.Document()
    if german:
        document.add_heading("Zusammenfassung", level=1)
        document.add_paragraph("Der fiktive Token SynthCoin dient nur als Testdatei.")
        document.add_heading("Risikohinweis", level=1)
        document.add_paragraph("Der Kryptowert kann seinen Wert ganz oder teilweise verlieren.")
        document.add_heading("Sprache", level=1)
        document.add_paragraph("Deutsch")
        document.add_heading("Angaben zum Emittenten", level=1)
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "Emittent"
        table.cell(0, 1).text = "Synth Issuer GmbH, eine fiktive Gesellschaft."
        document.add_paragraph("Weitere Angaben stehen in der Tabelle.")
    else:
        document.add_heading("Plain-Language Summary", level=1)
        document.add_paragraph("SynthCoin is a fictional other crypto-asset used only as a test draft.")
        document.add_heading("Mandatory Risk Warning Statement", level=1)
        document.add_paragraph("The crypto-asset may lose its value in part or in full.")
        document.add_heading("Language", level=1)
        document.add_paragraph("English")
        document.add_heading("Information about the Issuer", level=1)
        table = document.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Name"
        table.cell(0, 1).text = "Synth Issuer GmbH"
        table.cell(1, 0).text = "Legal form"
        table.cell(1, 1).text = "GmbH, a fictional company."
        document.add_heading("Risk Factors", level=1)
        document.add_paragraph("Holders may lose the full amount paid.")
    document.save(path)
    return path


def _numbered_table_draft(path: Path) -> Path:
    document = docx.Document()
    rows = [
        ("01", "Date of notification", "2026-03-02"),
        ("02", "Statement in accordance with Article 6(3) of Regulation (EU) 2023/1114",
         "This crypto-asset white paper has not been approved by any competent authority."),
        ("03", "Compliance statement in accordance with Article 6(6) of Regulation (EU) 2023/1114",
         "The management body confirms this white paper is fair, clear and not misleading."),
        ("07", "Warning in accordance with Article 6(7), second subparagraph, of Regulation (EU) 2023/1114",
         "The crypto-asset may lose its value in part or in full."),
        ("A.1", "Name", "Synth Offeror GmbH"),
        ("A.2", "Legal form", "GmbH"),
        ("A.3", "Registered address", "Fictional Street 1, Berlin"),
        ("B.1", "Name", "Synth Issuer GmbH"),
        ("B.2", "Legal form", "GmbH"),
        ("C.1", "Name", "N/A"),
        ("D.1", "Project name", "SynthCoin"),
        ("E.1", "Public offer", "OTPC"),
        ("F.1", "Name", "SynthCoin"),
        ("F.4", "Type of crypto-asset white paper", "OTHR"),
        ("G.1", "Rights", "Holders may redeem against the offeror."),
        ("H.1", "Technology", "A fictional distributed ledger."),
        ("I.1", "Risks", "Holders may lose the full amount."),
        ("J.1", "Environmental impact", "The consensus mechanism uses proof of stake."),
    ]
    table = document.add_table(rows=len(rows), cols=3)
    for index, (number, label, answer) in enumerate(rows):
        table.cell(index, 0).text = number
        table.cell(index, 1).text = label
        table.cell(index, 2).text = answer
    document.save(path)
    return path


def _subheading_draft(path: Path) -> Path:
    document = docx.Document()
    document.add_heading("Information about the Issuer", level=1)
    document.add_paragraph("Synth Issuer GmbH, a fictional company.")
    document.add_heading("Identity", level=2)
    document.add_paragraph("N/A")
    document.add_heading("Business address", level=2)
    document.add_paragraph("Fictional Street 1, Berlin")
    document.save(path)
    return path


def test_heading_docx_reads_table_cells_into_the_open_section(tmp_path: Path):
    path = _heading_draft(tmp_path / "synth-heading.docx")
    sections = load_whitepaper(path, WhitepaperType.OTHER).sections
    assert "Synth Issuer GmbH" in sections["issuer"]
    assert "GmbH, a fictional company." in sections["issuer"]
    assert "SynthCoin is a fictional" in sections["summary"]


def test_german_heading_docx_maps_german_headings_and_table_text(tmp_path: Path):
    path = _heading_draft(tmp_path / "synth-german.docx", german=True)
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert "Synth Issuer GmbH" in whitepaper.sections.get("issuer", "")
    assert whitepaper.language == "de"


def test_numbered_table_docx_runs_the_field_level_checks(tmp_path: Path):
    path = _numbered_table_draft(tmp_path / "synth-numbered.docx")
    whitepaper = load_whitepaper(path, WhitepaperType.OTHER)
    assert "numbered_fields" in whitepaper.metadata
    assert whitepaper.metadata["numbered_fields"]["A.1"] == "Synth Offeror GmbH"
    report = lint_whitepaper(whitepaper)
    assert not report.not_run
    assert any(finding.rule.rule_id == "ANNEX_I.A.P1" for finding in report.findings)


def test_subheadings_stay_inside_the_issuer_section(tmp_path: Path):
    path = _subheading_draft(tmp_path / "synth-sub.docx")
    issuer = load_whitepaper(path, WhitepaperType.OTHER).sections["issuer"]
    assert "Fictional Street 1, Berlin" in issuer
    assert "Synth Issuer GmbH" in issuer


def test_unsupported_docx_content_is_named_without_draft_text(tmp_path: Path):
    path = tmp_path / "synth-picture.docx"
    document = docx.Document()
    document.add_heading("Plain-Language Summary", level=1)
    document.add_paragraph("SynthCoin is a fictional token.")
    document.add_picture(str(_tiny_png(tmp_path / "dot.png")))
    document.save(path)
    notes = load_whitepaper(path, WhitepaperType.OTHER).metadata["extraction_notes"]
    joined = " ".join(notes)
    assert "drawing or a picture" in joined
    assert "SynthCoin" not in joined


def _tiny_png(path: Path) -> Path:
    # 1x1 PNG, generated here so the fixture stays synthetic.
    path.write_bytes(
        bytes.fromhex(
            "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
            "0000000a49444154789c63000100000500010d0a2db40000000049454e44ae426082"
        )
    )
    return path


def test_a_non_docx_file_fails_closed(tmp_path: Path):
    path = tmp_path / "legacy.docx"
    path.write_bytes(b"not a zip")
    with pytest.raises(SystemExit, match="could not be read as a Word document"):
        load_whitepaper(path)


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    lint = runpy.run_path(str(ROOT / "docs/playground/lint.py"))
    workdir = tmp_path / "work"
    monkeypatch.setitem(lint["lint_draft"].__globals__, "WORKDIR", workdir)
    monkeypatch.setitem(lint["preview_docx"].__globals__, "WORKDIR", workdir)
    return lint, workdir


def test_browser_docx_report_matches_the_cli(bridge, tmp_path: Path):
    lint, workdir = bridge
    path = _heading_draft(tmp_path / "synth-heading.docx")
    payload = base64.b64encode(path.read_bytes()).decode()
    preview = json.loads(lint["preview_docx"](payload, "synth-heading.docx"))
    assert "Synth Issuer GmbH" in preview["preview"]
    result = json.loads(lint["lint_draft"](payload, "docx", "other", "synth-heading.docx"))
    expected = lint_whitepaper(load_whitepaper(path, WhitepaperType.OTHER))
    assert result["report"] == json.loads(render_json(expected))
    assert result["text"] == render_text(expected)
    assert not list(workdir.iterdir())


def test_browser_refuses_a_legacy_doc_named_as_docx(bridge):
    lint, workdir = bridge
    error = json.loads(lint["preview_docx"](base64.b64encode(b"OLE").decode(), "legacy.docx"))["error"]
    assert "not a Word document" in error
    assert not list(workdir.iterdir())


def test_vendored_python_docx_wheel_matches_the_lockfile():
    import hashlib

    wheel = ROOT / "docs/playground/vendor/python_docx-1.2.0-py3-none-any.whl"
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    assert digest == "3fd478f3250fbbbfd3b94fe1e985955737c145627498896a8a6bf81f4baf66c7"
    assert (ROOT / "web/vendor/python_docx-1.2.0-py3-none-any.whl").read_bytes() == wheel.read_bytes()
    gzip_size = __import__("gzip").compress(wheel.read_bytes())
    assert len(gzip_size) < 1_500_000
