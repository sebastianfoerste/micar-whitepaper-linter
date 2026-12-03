"""The iXBRL format gate must fail closed.

Draft formats leave the blocker open. A tagged XHTML file stays under review,
because the taxonomy's existence and value assertions are not evaluated.
"""

from pathlib import Path

import pytest

from micar_linter.ixbrl import COMPLETENESS_NOTE, validate_ixbrl
from micar_linter.lei import check_digits_for
from micar_linter.linter import Linter
from micar_linter.rules import RULESETS
from micar_linter.whitepaper import load_whitepaper

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SYNTH_LEI = "9999SYNTH0000ZZQ01" + check_digits_for("9999SYNTH0000ZZQ01")

VALID_IXBRL = f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
      xmlns:xbrli="http://www.xbrl.org/2003/instance"
      xmlns:link="http://www.xbrl.org/2003/linkbase"
      xmlns:xlink="http://www.w3.org/1999/xlink"
      xmlns:mica="https://www.esma.europa.eu/taxonomy/2025-03-31/mica/"
      xml:lang="en">
  <body>
    <ix:header>
      <ix:references xml:lang="en">
        <link:schemaRef xlink:type="simple" xlink:href="https://www.esma.europa.eu/taxonomy/mica/2025-03-31/mica_entry_table_2.xsd"/>
      </ix:references>
      <ix:resources>
        <xbrli:context id="c">
          <xbrli:entity><xbrli:identifier scheme="http://standards.iso.org/iso/17442">{SYNTH_LEI}</xbrli:identifier></xbrli:entity>
          <xbrli:period><xbrli:instant>2026-03-02</xbrli:instant></xbrli:period>
        </xbrli:context>
      </ix:resources>
    </ix:header>
    <p><ix:nonNumeric name="mica:DateOfNotificationForOtherTokenWhitePaper" contextRef="c" escape="false">2026-03-02</ix:nonNumeric></p>
    <p><ix:nonNumeric name="mica:DescriptionOfOfferrelatedRisksForOtherTokenExplanatory" contextRef="c" escape="true">Risk statement.</ix:nonNumeric></p>
  </body>
</html>
"""

NO_NAMESPACE = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><body><p>No iXBRL here.</p></body></html>
"""

MISSING_TAGS = f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
      xmlns:xbrli="http://www.xbrl.org/2003/instance"
      xmlns:mica="http://example.org/mica"
      xml:lang="en">
  <body>
    <ix:header>
      <ix:resources>
        <xbrli:context id="c">
          <xbrli:entity><xbrli:identifier scheme="http://standards.iso.org/iso/17442">{SYNTH_LEI}</xbrli:identifier></xbrli:entity>
          <xbrli:period><xbrli:instant>2026-03-02</xbrli:instant></xbrli:period>
        </xbrli:context>
      </ix:resources>
    </ix:header>
    <p><ix:nonNumeric name="mica:IssuerLegalName" contextRef="c" escape="false">Only one tag</ix:nonNumeric></p>
  </body>
</html>
"""

MALFORMED = """<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"><body><p>unclosed
"""

TABLE_ENTRY_POINT_DECLARED = f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
      xmlns:xbrli="http://www.xbrl.org/2003/instance"
      xmlns:link="http://www.xbrl.org/2003/linkbase"
      xmlns:xlink="http://www.w3.org/1999/xlink"
      xmlns:mica="https://www.esma.europa.eu/taxonomy/2025-03-31/mica/"
      xmlns:mica_table2="https://www.esma.europa.eu/taxonomy/2025-03-31/mica/table2"
      xml:lang="en">
  <body>
    <ix:header>
      <ix:references xml:lang="en">
        <link:schemaRef xlink:type="simple" xlink:href="https://www.esma.europa.eu/taxonomy/mica/2025-03-31/mica_entry_table_2.xsd"/>
      </ix:references>
      <ix:resources>
        <xbrli:context id="c">
          <xbrli:entity><xbrli:identifier scheme="http://standards.iso.org/iso/17442">{SYNTH_LEI}</xbrli:identifier></xbrli:entity>
          <xbrli:period><xbrli:instant>2026-03-02</xbrli:instant></xbrli:period>
        </xbrli:context>
      </ix:resources>
    </ix:header>
    <p><ix:nonNumeric name="mica:DateOfNotificationForOtherTokenWhitePaper" contextRef="c" escape="false">2026-03-02</ix:nonNumeric></p>
  </body>
</html>
"""

FACTS_IN_TABLE_ENTRY_POINT = f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
      xmlns:xbrli="http://www.xbrl.org/2003/instance"
      xmlns:mica="https://www.esma.europa.eu/taxonomy/2025-03-31/mica/"
      xmlns:mica_table2="https://www.esma.europa.eu/taxonomy/2025-03-31/mica/table2"
      xml:lang="en">
  <body>
    <ix:header>
      <ix:resources>
        <xbrli:context id="c">
          <xbrli:entity><xbrli:identifier scheme="http://standards.iso.org/iso/17442">{SYNTH_LEI}</xbrli:identifier></xbrli:entity>
          <xbrli:period><xbrli:instant>2026-03-02</xbrli:instant></xbrli:period>
        </xbrli:context>
      </ix:resources>
    </ix:header>
    <p><ix:nonNumeric name="mica_table2:DateOfNotificationForOtherTokenWhitePaper" contextRef="c" escape="false">2026-03-02</ix:nonNumeric></p>
  </body>
</html>
"""


def _ixbrl_finding(path: Path):
    whitepaper = load_whitepaper(path)
    linter = Linter(RULESETS[whitepaper.type])
    for finding in linter.lint(whitepaper):
        if finding.rule.rule_id == "COMMON.IXBRL_TAGGING":
            return finding
    raise AssertionError("COMMON.IXBRL_TAGGING was not applied")


def _write(tmp_path: Path, name: str, body: str) -> Path:
    path = tmp_path / name
    path.write_text(body, encoding="utf-8")
    return path


def test_tagged_xhtml_stays_under_review_because_completeness_is_not_checked(tmp_path: Path):
    finding = _ixbrl_finding(_write(tmp_path, "ok.xhtml", VALID_IXBRL))
    assert finding.status == "review"
    assert finding.issues == (COMPLETENESS_NOTE,)


def test_table_entry_point_namespace_beside_the_core_changes_nothing(tmp_path: Path):
    finding = _ixbrl_finding(_write(tmp_path, "entry-point.xhtml", TABLE_ENTRY_POINT_DECLARED))
    assert finding.status == "review"
    assert finding.issues == (COMPLETENESS_NOTE,)


def test_facts_named_in_a_table_entry_point_namespace_are_no_taxonomy_facts(tmp_path: Path):
    path = _write(tmp_path, "entry-point-facts.xhtml", FACTS_IN_TABLE_ENTRY_POINT)
    issues = validate_ixbrl(path)
    assert issues == [
        "No fact is tagged with an element of the ESMA MiCA taxonomy "
        "(https://www.esma.europa.eu/taxonomy/2025-03-31/mica/).",
        "Facts use other namespaces: https://www.esma.europa.eu/taxonomy/2025-03-31/mica/table2.",
        COMPLETENESS_NOTE,
    ]
    assert _ixbrl_finding(path).status == "review"


@pytest.mark.parametrize(
    "name,body",
    [
        ("no-namespace.xhtml", NO_NAMESPACE),
        ("missing-tags.xhtml", MISSING_TAGS),
        ("malformed.xhtml", MALFORMED),
        ("entry-point-facts.xhtml", FACTS_IN_TABLE_ENTRY_POINT),
    ],
)
def test_defective_xhtml_never_passes(tmp_path: Path, name: str, body: str):
    finding = _ixbrl_finding(_write(tmp_path, name, body))
    assert finding.status != "pass"
    assert finding.issues


@pytest.mark.parametrize("sample", ["incomplete.json", "art-stablecoin.json", "emt-token.json"])
def test_json_draft_leaves_the_blocker_open(sample: str):
    finding = _ixbrl_finding(EXAMPLES / sample)
    assert finding.status == "missing"
    assert finding.rule.severity.name == "BLOCKER"


def test_docx_draft_leaves_the_blocker_open():
    finding = _ixbrl_finding(EXAMPLES / "sample-draft.docx")
    assert finding.status == "missing"


def test_json_cannot_forge_a_validated_marker(tmp_path: Path):
    forged = tmp_path / "forged.json"
    forged.write_text(
        '{"title": "Forged", "type": "other", "sections": {"summary": "x"},'
        ' "ixbrl_validated": true, "ixbrl_issues": []}',
        encoding="utf-8",
    )
    whitepaper = load_whitepaper(forged)
    assert whitepaper.metadata["ixbrl_validated"] is False
    assert _ixbrl_finding(forged).status == "missing"


def test_draft_format_still_receives_content_findings():
    """The format blocker must not suppress the rest of the analysis."""
    whitepaper = load_whitepaper(EXAMPLES / "art-stablecoin.json")
    findings = Linter(RULESETS[whitepaper.type]).lint(whitepaper)
    non_format = [f for f in findings if f.rule.rule_id != "COMMON.IXBRL_TAGGING"]
    assert len(non_format) > 5
    assert any(f.status == "pass" for f in non_format)
