"""Offline unit tests for scripts/citation_watch.py and .github/workflows/citation-watch.yml."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from micar_linter.citations import ACT_URLS

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import citation_watch  # noqa: E402

BASELINE_PATH = SCRIPTS_DIR / "citation_watch_baseline.json"
WORKFLOW_PATH = ROOT / ".github" / "workflows" / "citation-watch.yml"

_SAMPLE_CELLAR_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<NOTICE type="branch">
  <WORK>
    <RESOURCE_LEGAL_AMENDED_BY_RESOURCE_LEGAL>
      <SAMEAS><URI><VALUE>http://publications.europa.eu/resource/celex/32023R2869</VALUE></URI></SAMEAS>
    </RESOURCE_LEGAL_AMENDED_BY_RESOURCE_LEGAL>
    <RESOURCE_LEGAL_CORRECTED_BY_RESOURCE_LEGAL>
      <SAMEAS><URI><VALUE>http://publications.europa.eu/resource/celex/32023R1114R%2801%29</VALUE></URI></SAMEAS>
    </RESOURCE_LEGAL_CORRECTED_BY_RESOURCE_LEGAL>
    <RESOURCE_LEGAL_AMENDMENT_PROPOSED_BY_RESOURCE_LEGAL>
      <SAMEAS><URI><VALUE>http://publications.europa.eu/resource/celex/52025PC0943</VALUE></URI></SAMEAS>
    </RESOURCE_LEGAL_AMENDMENT_PROPOSED_BY_RESOURCE_LEGAL>
    <RESOURCE_LEGAL_CONSOLIDATED_BY_ACT_CONSOLIDATED>
      <SAMEAS><URI><VALUE>http://publications.europa.eu/resource/celex/02023R1114-20240109</VALUE></URI></SAMEAS>
      <SAMEAS><URI><VALUE>http://publications.europa.eu/resource/celex/02023R1114-20240109.ENG.pdf</VALUE></URI></SAMEAS>
      <SAMEAS><URI><VALUE>http://publications.europa.eu/resource/celex/02010R1093-20241230</VALUE></URI></SAMEAS>
    </RESOURCE_LEGAL_CONSOLIDATED_BY_ACT_CONSOLIDATED>
    <EMBEDDED_NOTICE>
      <RESOURCE_LEGAL_AMENDED_BY_RESOURCE_LEGAL>
        <SAMEAS><URI><VALUE>http://publications.europa.eu/resource/celex/39999R9999</VALUE></URI></SAMEAS>
      </RESOURCE_LEGAL_AMENDED_BY_RESOURCE_LEGAL>
    </EMBEDDED_NOTICE>
  </WORK>
</NOTICE>
"""


def test_baseline_covers_every_act_in_citations():
    baseline = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    act_celex = baseline["act_celex"]
    assert set(act_celex) == set(ACT_URLS)
    for celex in act_celex.values():
        assert celex in baseline["cellar"]


def test_parse_cellar_branch_ignores_nested_embedded_and_manifestations():
    parsed = citation_watch.parse_cellar_branch(_SAMPLE_CELLAR_XML, "32023R1114")
    assert parsed == {
        "amended_by": ["32023R2869"],
        "corrected_by": ["32023R1114R(01)"],
        "proposed_amendments": ["52025PC0943"],
        "consolidated": ["02023R1114-20240109"],
    }


def test_parse_esma_links_normalizes_and_detects_new_taxonomy_year():
    html = """
    <html><body>
      <a href="/sites/default/files/2025-08/mica_taxonomy_2025.zip">Zip</a>
      <a href="/sites/default/files/2027-01/mica_taxonomy_2027.zip">New Zip</a>
      <a href="https://www.esma.europa.eu/news/other">Ignore</a>
    </body></html>
    """
    links = citation_watch.parse_esma_links(html, "https://www.esma.europa.eu/document/mica-taxonomy-2025")
    assert links == [
        "https://www.esma.europa.eu/sites/default/files/2025-08/mica_taxonomy_2025.zip",
        "https://www.esma.europa.eu/sites/default/files/2027-01/mica_taxonomy_2027.zip",
    ]


def test_compare_snapshots_reports_added_and_removed_items():
    baseline = {
        "verified_on": "2026-12-13",
        "cellar": {"32024R2984": {"amended_by": [], "corrected_by": [], "proposed_amendments": [], "consolidated": []}},
        "esma": {"https://www.esma.europa.eu/document/mica-taxonomy-2025": ["https://www.esma.europa.eu/a.zip"]},
    }
    assert citation_watch.compare_snapshots(baseline, baseline) == []

    changed = {
        "cellar": {"32024R2984": {"amended_by": ["32027R0001"], "corrected_by": [], "proposed_amendments": [], "consolidated": []}},
        "esma": {"https://www.esma.europa.eu/document/mica-taxonomy-2025": ["https://www.esma.europa.eu/b.zip"]},
    }
    diffs = citation_watch.compare_snapshots(baseline, changed)
    assert len(diffs) == 2
    md = citation_watch.render_markdown_report(diffs, "2026-12-13")
    assert "32027R0001" in md
    assert "b.zip" in md


def test_citation_watch_workflow_security_hygiene():
    workflow = WORKFLOW_PATH.read_text(encoding="utf-8")
    assert "\npermissions: {}\n" in workflow
    assert "persist-credentials: false" in workflow
    uses_lines = re.findall(r"^\s*-?\s*uses:\s*(.+)$", workflow, flags=re.MULTILINE)
    assert uses_lines
    for target in uses_lines:
        assert re.match(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+@[0-9a-f]{40}\s+#\s+\S+$", target), target
    in_run = False
    for line in workflow.splitlines():
        if re.match(r"^\s+run:\s*\|", line):
            in_run = True
            continue
        if in_run and not line.startswith("          ") and line.strip():
            in_run = False
        if in_run:
            assert "${{" not in line, f"Do not interpolate GitHub expressions in run block: {line}"
