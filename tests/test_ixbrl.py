from __future__ import annotations

import base64
from pathlib import Path

import pytest

from micar_linter.ixbrl import COMPLETENESS_NOTE, ESMA_MICA_NAMESPACE, validate_ixbrl
from micar_linter.lei import check_digits_for
from micar_linter.mica_taxonomy import ENTRY_POINT_HREFS, TECHNICAL_ALL_HREF
from micar_linter.whitepaper import WhitepaperType, load_whitepaper
from micar_linter.xhtml_parser import load_from_xhtml

SYNTH_LEI = "9999SYNTH0000ZZQ01" + check_digits_for("9999SYNTH0000ZZQ01")
OTHER_LEI = "9999SYNTH0000ZZQ02" + check_digits_for("9999SYNTH0000ZZQ02")
BAD_LEI = SYNTH_LEI[:-2] + f"{(int(SYNTH_LEI[-2:]) + 1) % 100:02d}"
PNG_1X1_B64 = base64.b64encode(
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x06\x00\x00\x00\x1f\x15c4"
    b"\x00\x00\x00\nIDATx\x9cc\x00\x01\x00\x00\x05\x00\x01\r\n-\xb4\x00\x00\x00\x00IEND\xaeB`\x82"
).decode("ascii")
GIF_HDR_B64 = base64.b64encode(b"GIF89a\x01\x00\x01\x00\x00\x00\x00;").decode("ascii")
SVG_B64 = base64.b64encode(b'<svg xmlns="http://www.w3.org/2000/svg"></svg>').decode("ascii")


def _esma_ixbrl(
    body: str = '<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false">Token</ix:nonNumeric></p>',
    *,
    hidden: str = "",
    schema_href: str = ENTRY_POINT_HREFS[WhitepaperType.OTHER],
    scheme: str = "http://standards.iso.org/iso/17442",
    identifier: str = SYNTH_LEI,
    period: str = "<xbrli:instant>2026-03-02</xbrli:instant>",
    entity_extra: str = "",
    scenario: str = "",
    extra_contexts: str = "",
    root_attrs: str = 'xml:lang="en"',
    head: str = "",
    unit_block: str = '<xbrli:unit id="u_kwh"><xbrli:measure>xbrli:pure</xbrli:measure></xbrli:unit>',
    include_schema_ref: bool = True,
) -> str:
    schema_tag = (
        f'<link:schemaRef xlink:type="simple" xlink:href="{schema_href}"/>' if include_schema_ref else ""
    )
    hidden_block = f"<ix:hidden>{hidden}</ix:hidden>" if hidden else ""
    scenario_block = f"<xbrli:scenario>{scenario}</xbrli:scenario>" if scenario else ""
    root_attr_part = f" {root_attrs}" if root_attrs else ""
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<html xmlns="http://www.w3.org/1999/xhtml"
      xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"
      xmlns:xbrli="http://www.xbrl.org/2003/instance"
      xmlns:xbrldi="http://xbrl.org/2006/xbrldi"
      xmlns:link="http://www.xbrl.org/2003/linkbase"
      xmlns:xlink="http://www.w3.org/1999/xlink"
      xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"
      xmlns:ixt="http://www.xbrl.org/inlineXBRL/transformation/2022-02-16"
      xmlns:mica="{ESMA_MICA_NAMESPACE}"{root_attr_part}>
  <head><meta charset="utf-8"/>{head}</head>
  <body>
    <ix:header>
      {hidden_block}
      <ix:references xml:lang="en">{schema_tag}</ix:references>
      <ix:resources>
        <xbrli:context id="c">
          <xbrli:entity>
            <xbrli:identifier scheme="{scheme}">{identifier}</xbrli:identifier>
            {entity_extra}
          </xbrli:entity>
          <xbrli:period>{period}</xbrli:period>
          {scenario_block}
        </xbrli:context>
        {extra_contexts}
        {unit_block}
      </ix:resources>
    </ix:header>
    {body}
  </body>
</html>"""


def _write(tmp_path: Path, name: str, text: str) -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_ixbrl_malformed_xml(tmp_path: Path):
    file_path = _write(tmp_path, "bad.xhtml", "<html><p>No closing tag")
    issues = validate_ixbrl(file_path)
    assert len(issues) == 1
    assert "not well-formed XML" in issues[0]


def test_ixbrl_missing_namespace(tmp_path: Path):
    file_path = _write(tmp_path, "missing_ns.xhtml", "<html><body><p>Hello</p></body></html>")
    issues = validate_ixbrl(file_path)
    assert len(issues) == 1
    assert "Missing Inline XBRL (iXBRL) namespace" in issues[0]


def test_ixbrl_valid_and_missing_tags(tmp_path: Path):
    file_path = _write(
        tmp_path,
        "missing_tags.xhtml",
        '<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL"><body><p>No tags here.</p></body></html>',
    )
    issues = validate_ixbrl(file_path)
    assert any("ESMA MiCA taxonomy" in iss for iss in issues)

    foreign_path = _write(
        tmp_path,
        "foreign_tags.xhtml",
        '<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:mica="http://example.org/mica"><body>'
        '<ix:nonNumeric name="mica:IssuerLegalName" contextRef="c">PayEUR EMI GmbH</ix:nonNumeric></body></html>',
    )
    issues_foreign = validate_ixbrl(foreign_path)
    assert any("ESMA MiCA taxonomy" in iss for iss in issues_foreign)
    assert any("http://example.org/mica" in iss for iss in issues_foreign)

    valid_file_path = _write(tmp_path, "valid_tags.xhtml", _esma_ixbrl())
    assert validate_ixbrl(valid_file_path, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]


def test_ixbrl_rejects_the_inline_xbrl_1_0_namespace(tmp_path: Path):
    file_path = _write(
        tmp_path,
        "legacy.xhtml",
        '<html xmlns:ix="http://www.xbrl.org/2008/inlineXBRL"><body><p>Old.</p></body></html>',
    )
    issues = validate_ixbrl(file_path)
    assert len(issues) == 1
    assert "Inline XBRL 1.1 is required" in issues[0]


def test_load_from_xhtml(tmp_path: Path):
    file_path = _write(
        tmp_path,
        "doc.xhtml",
        """<html>
    <body>
        <h1>Plain-Language Summary</h1>
        <p>This is the plain-language summary of the PayEUR e-money token.</p>
        <h2>Information about the Issuer</h2>
        <p>PayEUR EMI GmbH is an authorised e-money institution. Registered seat is in Frankfurt.</p>
    </body>
    </html>""",
    )
    sections = load_from_xhtml(file_path)
    assert "summary" in sections
    assert "issuer" in sections
    assert "This is the plain-language summary" in sections["summary"]
    assert "Frankfurt" in sections["issuer"]


def test_load_whitepaper_xhtml_with_tagging_check(tmp_path: Path):
    file_path = _write(
        tmp_path,
        "wp.xhtml",
        """<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL">
    <body>
        <h1>Plain-Language Summary</h1>
        <p>This summary covers key information about the token and is detailed enough.</p>
    </body>
    </html>""",
    )
    wp = load_whitepaper(file_path)
    assert wp.title == "Wp"
    assert wp.type == WhitepaperType.OTHER
    assert len(wp.metadata["ixbrl_issues"]) > 0


def test_a_later_dated_taxonomy_release_is_named_not_reported_as_untagged(tmp_path: Path):
    later = "https://www.esma.europa.eu/taxonomy/2099-01-01/mica/"
    file_path = _write(
        tmp_path,
        "later_release.xhtml",
        f'<html xmlns:ix="http://www.xbrl.org/2013/inlineXBRL" xmlns:mica="{later}"><body>'
        '<ix:nonNumeric name="mica:StatementAboutPotentialRisks" contextRef="c">Risk.</ix:nonNumeric></body></html>',
    )
    issues = validate_ixbrl(file_path)
    assert issues[0].startswith(
        "Facts are tagged with an ESMA MiCA taxonomy version this linter does not know (2099-01-01;"
    )
    assert not any(issue.startswith("No fact is tagged") for issue in issues)
    assert issues[-1] == COMPLETENESS_NOTE


# --- Taxonomy vocabulary & schemaRef -----------------------------------------------------------------------


def test_taxonomy_concepts_and_table_membership(tmp_path: Path):
    p = _write(
        tmp_path,
        "concepts.xhtml",
        _esma_ixbrl(
            body=(
                '<p><ix:nonNumeric name="mica:AdmissionToTrading" contextRef="c" escape="false">X</ix:nonNumeric></p>'
                '<p><ix:nonNumeric name="mica:CustomExtensionFact" contextRef="c" escape="false">Y</ix:nonNumeric></p>'
                '<p><ix:nonNumeric name="mica:ActivitiesRelatedToOtherCryptoassetsIndicatorForAssetreferencedTokenIssuer" contextRef="c" escape="false">false</ix:nonNumeric></p>'
                '<p><ix:nonFraction name="mica:NameOfOtherToken" contextRef="c" unitRef="u_kwh" decimals="0">1</ix:nonFraction></p>'
                '<p><ix:nonNumeric name="mica:EnergyConsumption" contextRef="c" escape="false">10</ix:nonNumeric></p>'
            )
        ),
    )
    issues = validate_ixbrl(p, WhitepaperType.OTHER)
    assert any("Abstract ESMA taxonomy concept(s)" in i for i in issues)
    assert any("absent from ESMA MiCA Taxonomy 2025" in i for i in issues)
    assert any("outside Table 2" in i for i in issues)
    assert any("mismatch iXBRL element and ESMA taxonomy data type" in i for i in issues)


def test_nil_numeric_concept_and_schema_refs(tmp_path: Path):
    # nil on numeric concept with ix:nonFraction and no decimals is valid (matches WP-001).
    ok = _write(
        tmp_path,
        "nil_nf.xhtml",
        _esma_ixbrl(
            body='<p><ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" xsi:nil="true"/></p>'
        ),
    )
    assert validate_ixbrl(ok, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    missing_ref = _write(tmp_path, "noref.xhtml", _esma_ixbrl(include_schema_ref=False))
    assert any("Missing <link:schemaRef>" in i for i in validate_ixbrl(missing_ref, WhitepaperType.OTHER))

    all_ref = _write(tmp_path, "allref.xhtml", _esma_ixbrl(schema_href=TECHNICAL_ALL_HREF))
    assert any("mica_all.xsd" in i for i in validate_ixbrl(all_ref, WhitepaperType.OTHER))

    wrong_table = _write(
        tmp_path,
        "wrongtable.xhtml",
        _esma_ixbrl(schema_href=ENTRY_POINT_HREFS[WhitepaperType.ART]),
    )
    assert any("Expected schemaRef" in i for i in validate_ixbrl(wrong_table, WhitepaperType.OTHER))


# --- Contexts (Guidance 2.1.1-2.1.4) -----------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kwargs", "needle"),
    [
        ({"scheme": "https://standards.iso.org/iso/17442"}, "http://standards.iso.org/iso/17442"),
        ({"identifier": BAD_LEI}, "invalidIdentifierFormat"),
        ({"period": "<xbrli:instant>2026-03-02T00:00:00</xbrli:instant>"}, "periodWithTimeContent"),
        ({"period": "<xbrli:instant>2026-03-02Z</xbrli:instant>"}, "periodWithTimeZone"),
        ({"period": "<xbrli:instant>2026-02-30</xbrli:instant>"}, "YYYY-MM-DD"),
        ({"period": "<xbrli:startDate>2026-04-01</xbrli:startDate><xbrli:endDate>2026-03-01</xbrli:endDate>"}, "startDate later than endDate"),
        ({"entity_extra": "<xbrli:segment><mica:Custom/></xbrli:segment>"}, "segmentUsed"),
        ({"scenario": "<xbrldi:explicitMember dimension='mica:D'>mica:M</xbrldi:explicitMember>"}, "scenarioContainsNonDimensionalContent"),
        ({"scenario": "<mica:CustomNode/>"}, "scenarioContainsNonDimensionalContent"),
        (
            {
                "extra_contexts": (
                    f'<xbrli:context id="c2"><xbrli:entity><xbrli:identifier scheme="http://standards.iso.org/iso/17442">{OTHER_LEI}</xbrli:identifier></xbrli:entity>'
                    "<xbrli:period><xbrli:instant>2026-03-02</xbrli:instant></xbrli:period></xbrli:context>"
                )
            },
            "multipleIdentifiers",
        ),
    ],
)
def test_reporting_manual_context_rules(tmp_path: Path, kwargs: dict, needle: str):
    p = _write(tmp_path, "ctx.xhtml", _esma_ixbrl(**kwargs))
    assert any(needle in i for i in validate_ixbrl(p, WhitepaperType.OTHER))


def test_undefined_context_ref_and_valid_typed_dimension(tmp_path: Path):
    bad = _write(
        tmp_path,
        "badctx.xhtml",
        _esma_ixbrl(
            body='<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="missing" escape="false">T</ix:nonNumeric></p>'
        ),
    )
    assert any("undefined or missing contextRef" in i for i in validate_ixbrl(bad, WhitepaperType.OTHER))

    typed_ok = _write(
        tmp_path,
        "typed.xhtml",
        _esma_ixbrl(
            scenario='<xbrldi:typedMember dimension="mica:LineIdentifierForIssuersManagementBodyMemberForOtherTokenTypedAxis"><mica:LineId>1</mica:LineId></xbrldi:typedMember>'
        ),
    )
    assert validate_ixbrl(typed_ok, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]


# --- Facts, precision/decimals, @escape, xml:lang & duplicates ---------------------------------------------


def test_precision_decimals_escape_and_lang(tmp_path: Path):
    prec = _write(
        tmp_path,
        "prec.xhtml",
        _esma_ixbrl(
            body='<p><ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" precision="4">100</ix:nonFraction></p>'
        ),
    )
    issues = validate_ixbrl(prec, WhitepaperType.OTHER)
    assert any("precisionAttributeUsed" in i for i in issues)
    assert any("lack the required @decimals" in i for i in issues)

    bad_esc = _write(
        tmp_path,
        "esc.xhtml",
        _esma_ixbrl(
            body='<p><ix:nonNumeric name="mica:DescriptionOfOtherTokenCharacteristicsExplanatory" contextRef="c" escape="false">Desc</ix:nonNumeric></p>'
        ),
    )
    assert any("improperApplicationOfEscapeAttribute" in i for i in validate_ixbrl(bad_esc, WhitepaperType.OTHER))

    no_lang = _write(tmp_path, "nolang.xhtml", _esma_ixbrl(root_attrs=""))
    assert any("undefinedLanguageForTextFact" in i for i in validate_ixbrl(no_lang, WhitepaperType.OTHER))


def test_numeric_and_nonnumeric_duplicates_with_continuation_and_multilang(tmp_path: Path):
    consistent_num = _write(
        tmp_path,
        "cnum.xhtml",
        _esma_ixbrl(
            body=(
                '<p><ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="0" scale="3" format="ixt:num-dot-decimal">1.500</ix:nonFraction>'
                '<ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="0">1,500</ix:nonFraction></p>'
            )
        ),
    )
    assert validate_ixbrl(consistent_num, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    inconsistent_num = _write(
        tmp_path,
        "inum.xhtml",
        _esma_ixbrl(
            body=(
                '<p><ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="0">1500</ix:nonFraction>'
                '<ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="0">1600</ix:nonFraction></p>'
            )
        ),
    )
    assert any("inconsistentDuplicateNumericFactInInlineXbrlDocument" in i for i in validate_ixbrl(inconsistent_num, WhitepaperType.OTHER))

    multilang_ok = _write(
        tmp_path,
        "mlang.xhtml",
        _esma_ixbrl(
            body=(
                '<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="en">Token</ix:nonNumeric>'
                '<ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="de">Tokende</ix:nonNumeric></p>'
            )
        ),
    )
    assert validate_ixbrl(multilang_ok, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    cont_inconsistent = _write(
        tmp_path,
        "cont.xhtml",
        _esma_ixbrl(
            body=(
                '<p><ix:nonNumeric name="mica:DescriptionOfOtherTokenCharacteristicsExplanatory" contextRef="c" escape="true" continuedAt="k1">Part 1<ix:exclude>IGNORED</ix:exclude></ix:nonNumeric>'
                '<ix:continuation id="k1"> Part 2</ix:continuation></p>'
                '<p><ix:nonNumeric name="mica:DescriptionOfOtherTokenCharacteristicsExplanatory" contextRef="c" escape="true">Different text</ix:nonNumeric></p>'
            )
        ),
    )
    assert any("inconsistentDuplicateNonnumericFactInInlineXbrlDocument" in i for i in validate_ixbrl(cont_inconsistent, WhitepaperType.OTHER))


# --- Hidden facts & document restrictions (2.3.1-2.4.4) ----------------------------------------------------


def test_hidden_section_nil_links_and_textblock_restrictions(tmp_path: Path):
    linked_and_nil = _write(
        tmp_path,
        "hidden_ok.xhtml",
        _esma_ixbrl(
            hidden=(
                '<ix:nonNumeric name="mica:DescriptionOfOtherTokenCharacteristicsExplanatory" contextRef="c" escape="true" xsi:nil="true"/>'
                '<ix:nonNumeric id="h1" name="mica:OtherTokenType" contextRef="c" escape="false">OTHR</ix:nonNumeric>'
                '<ix:nonNumeric id="h2" name="mica:NameOfOtherToken" contextRef="c" escape="false">Tok</ix:nonNumeric>'
            ),
            head='<style>.link2 { -ix-hidden: h2; }</style>',
            body='<p style="-ix-hidden: h1">Other</p><p class="link2">Tok</p>',
        ),
    )
    assert validate_ixbrl(linked_and_nil, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    hidden_bad = _write(
        tmp_path,
        "hidden_bad.xhtml",
        _esma_ixbrl(
            hidden=(
                '<ix:nonNumeric id="tb1" name="mica:DescriptionOfOtherTokenCharacteristicsExplanatory" contextRef="c" escape="true">Full text</ix:nonNumeric>'
                '<ix:nonNumeric id="orphan" name="mica:NameOfOtherToken" contextRef="c" escape="false">Orphan</ix:nonNumeric>'
            ),
            body='<p style="-ix-hidden: tb1">Visible</p>',
        ),
    )
    issues = validate_ixbrl(hidden_bad, WhitepaperType.OTHER)
    assert any("transformableElementIncludedInHiddenSection" in i for i in issues)
    assert any("factInHiddenSectionNotInReport" in i for i in issues)


def test_restrictions_base_exec_images_target_css_and_display_none(tmp_path: Path):
    valid_imgs = _write(
        tmp_path,
        "imgs_ok.xhtml",
        _esma_ixbrl(
            body=(
                '<p style="/* display:none */"><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false">Tok</ix:nonNumeric></p>'
                f'<img src="data:image/png;base64,{PNG_1X1_B64}" alt="logo"/>'
                f'<img src="data:image/svg+xml;base64,{SVG_B64}" alt="icon"/>'
            )
        ),
    )
    assert validate_ixbrl(valid_imgs, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    defective = _write(
        tmp_path,
        "restrict.xhtml",
        _esma_ixbrl(
            head='<base href="https://example.invalid/"/><link rel="stylesheet" href="ext.css"/><script>1</script>',
            body=(
                '<div style="display: none !important"><ix:nonNumeric target="t2" name="mica:NameOfOtherToken" contextRef="c" escape="false">Hidden</ix:nonNumeric></div>'
                '<svg xmlns="http://www.w3.org/2000/svg"></svg>'
                f'<img src="data:;base64,{PNG_1X1_B64}" alt="nomime"/>'
                f'<img src="data:image/png;base64,{GIF_HDR_B64}" alt="wrong"/>'
                '<img src="logo.bmp" alt="bmp"/>'
            ),
        ),
    )
    issues = validate_ixbrl(defective, WhitepaperType.OTHER)
    for expected in (
        "htmlOrXmlBaseUsed",
        "externalCssFile",
        "executableCodePresent",
        "display:none",
        "targetAttributeUsedForMiCAContents",
        "MIMETypeNotSpecified",
        "incorrectMIMETypeSpecified",
        "imageFormatNotSupported",
    ):
        assert any(expected in i for i in issues), expected
