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
        ({"scenario": "<xbrldi:explicitMember dimension='mica:D'>mica:M</xbrldi:explicitMember>"}, "Guidance 1.3.1"),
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


# --- Inputs that once ended the run, and runtime on crafted files ------------------------------------------


def _gate_status(path: Path, whitepaper_type: WhitepaperType | None = None) -> str:
    from micar_linter.linter import Linter
    from micar_linter.rules import RULESETS

    whitepaper = load_whitepaper(path, whitepaper_type=whitepaper_type)
    findings = Linter(RULESETS[whitepaper.type]).lint(whitepaper)
    return next(f.status for f in findings if f.rule.rule_id == "COMMON.IXBRL_TAGGING")


@pytest.mark.parametrize(
    "facts",
    [
        # A scale whose power of ten overflows the decimal context.
        '<ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="0" scale="999999999">1</ix:nonFraction>',
        # Duplicates whose decimals overflow the rounding interval.
        '<ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="-99999999">1</ix:nonFraction>'
        '<ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="-99999999">2</ix:nonFraction>',
        # A value within the exponent limit whose scaled value overflows.
        '<ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="0" scale="1000">9E999999</ix:nonFraction>',
    ],
)
def test_out_of_range_scale_and_decimals_give_an_issue_and_review(tmp_path: Path, facts: str):
    path = _write(tmp_path, "overflow.xhtml", _esma_ixbrl(body=f"<p>{facts}</p>"))
    issues = validate_ixbrl(path, WhitepaperType.OTHER)
    assert any("left out of the duplicate comparison" in i and "EnergyConsumption" in i for i in issues)
    assert issues[-1] == COMPLETENESS_NOTE
    assert _gate_status(path) == "review"


def test_non_finite_numeric_text_is_no_number_and_does_not_end_the_run(tmp_path: Path):
    path = _write(
        tmp_path,
        "nan.xhtml",
        _esma_ixbrl(
            body=(
                '<p><ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="0">NaN</ix:nonFraction>'
                '<ix:nonFraction name="mica:EnergyConsumption" contextRef="c" unitRef="u_kwh" decimals="0">Infinity</ix:nonFraction></p>'
            )
        ),
    )
    assert validate_ixbrl(path, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]


def test_deeply_nested_fact_content_is_read_without_recursion(tmp_path: Path):
    depth = 1900  # below the parser's depth limit of 2048 with huge_tree
    nested = "<span>" * depth + "Token" + "</span>" * depth
    path = _write(
        tmp_path,
        "nested.xhtml",
        _esma_ixbrl(
            body=(
                f'<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false">{nested}</ix:nonNumeric>'
                '<ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false">Token</ix:nonNumeric></p>'
            )
        ),
    )
    # The nested text is read in full, so the two facts are consistent duplicates.
    assert validate_ixbrl(path, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]
    assert _gate_status(path) == "review"


def test_text_after_a_comment_inside_a_fact_belongs_to_the_fact(tmp_path: Path):
    # A comment or processing instruction adds no text, but the text after it does, so "A<!-- c -->B" and
    # "AB" are consistent duplicates, as the XHTML text reading (xhtml_parser._text_flow) also reads them.
    fact = 'name="mica:NameOfOtherToken" contextRef="c" escape="false"'
    path = _write(
        tmp_path,
        "comment.xhtml",
        _esma_ixbrl(
            body=(
                f"<p><ix:nonNumeric {fact}>Token AB</ix:nonNumeric></p>"
                f"<p><ix:nonNumeric {fact}>Token A<!-- c -->B</ix:nonNumeric></p>"
                f"<p><ix:nonNumeric {fact}>Token A<?pi x?>B</ix:nonNumeric></p>"
            )
        ),
    )
    assert validate_ixbrl(path, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]
    different = _write(
        tmp_path,
        "comment-diff.xhtml",
        _esma_ixbrl(
            body=(
                f"<p><ix:nonNumeric {fact}>Token AB</ix:nonNumeric></p>"
                f"<p><ix:nonNumeric {fact}>Token A<!-- c -->C</ix:nonNumeric></p>"
            )
        ),
    )
    assert any("inconsistentDuplicateNonnumericFactInInlineXbrlDocument" in i for i in validate_ixbrl(different, WhitepaperType.OTHER))


def test_unparsable_image_address_does_not_end_the_run(tmp_path: Path):
    body = (
        '<p><img src="http://[::1/logo.bmp" alt="x"/></p>'
        '<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false">Token</ix:nonNumeric></p>'
    )
    path = _write(tmp_path, "img.xhtml", _esma_ixbrl(body=body))
    issues = validate_ixbrl(path, WhitepaperType.OTHER)
    assert any("imageFormatNotSupported" in i for i in issues)
    assert issues[-1] == COMPLETENESS_NOTE


def test_unclosed_css_comment_leaves_the_rest_of_the_style_in_place(tmp_path: Path):
    path = _write(
        tmp_path,
        "css.xhtml",
        _esma_ixbrl(
            body=(
                '<div style="color:red; /* note; display:none">'
                '<ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false">Token</ix:nonNumeric></div>'
            )
        ),
    )
    assert any("display:none" in i for i in validate_ixbrl(path, WhitepaperType.OTHER))


# CPU seconds for each crafted file. The rewrite needs well under one second for each on a laptop. The code
# it replaced needed 20 to 40 seconds for the first three and for the continuation chain, and could not
# read the nested facts at all, so the bound leaves room for a slow or loaded runner and still catches a
# return to quadratic time.
_CPU_BOUND_SECONDS = 10.0


def _crafted_bodies() -> dict[str, tuple[str, str]]:
    fact = 'name="mica:NameOfOtherToken" contextRef="c" escape="false"'
    chain = "".join(f'<ix:continuation id="k{i}" continuedAt="k{i + 1}">c</ix:continuation>' for i in range(10_000))
    return {
        "deep tree": ("<div>" * 1000 + "<span>x</span>" * 20_000 + "</div>" * 1000, ""),
        "unclosed CSS comments": ("<p>text</p>", "<style>" + "/* " * 40_000 + "</style>"),
        "display:none ancestors": (
            '<div style="display:none">' + "<div>" * 1000
            + "".join(f'<ix:nonNumeric id="f{i}" {fact}>v</ix:nonNumeric>' for i in range(5_000))
            + "</div>" * 1000 + "</div>",
            "",
        ),
        "nested facts": (
            f"<ix:nonNumeric {fact}>" * 1500 + "<span>x</span>" * 20_000 + "</ix:nonNumeric>" * 1500,
            "",
        ),
        # Text at every level: each nested fact holds its own copy of the inner text, so the cost grows with the
        # depth times the length of that text (300 levels around 100 KB copy about 30 MB). The bound keeps
        # that product in check without claiming time in proportion to the file.
        "nested facts with text at each level": (
            f"<ix:nonNumeric {fact}>a" * 300 + "word " * 20_000 + "</ix:nonNumeric>" * 300,
            "",
        ),
        "shared continuation chain": (
            "".join(f'<p><ix:nonNumeric {fact} continuedAt="k{i}">v</ix:nonNumeric></p>' for i in range(10_000)) + chain,
            "",
        ),
    }


@pytest.mark.parametrize("case", list(_crafted_bodies()))
def test_crafted_files_are_validated_in_bounded_time(tmp_path: Path, case: str):
    import time

    body, head = _crafted_bodies()[case]
    path = _write(tmp_path, "crafted.xhtml", _esma_ixbrl(body=body, head=head))
    start = time.process_time()
    issues = validate_ixbrl(path, WhitepaperType.OTHER)
    elapsed = time.process_time() - start
    assert issues[-1] == COMPLETENESS_NOTE
    assert elapsed < _CPU_BOUND_SECONDS, f"{case}: {elapsed:.1f} s"


def test_a_continuation_reached_by_two_facts_is_read_once_and_named(tmp_path: Path):
    desc = 'name="mica:DescriptionOfOtherTokenCharacteristicsExplanatory" contextRef="c" escape="true"'
    path = _write(
        tmp_path,
        "shared.xhtml",
        _esma_ixbrl(
            body=(
                f'<p><ix:nonNumeric {desc} continuedAt="k1">Part 1</ix:nonNumeric></p>'
                f'<p><ix:nonNumeric {desc} continuedAt="k1">Part 1</ix:nonNumeric></p>'
                '<ix:continuation id="k1" continuedAt="k1"> Part 2</ix:continuation>'
            )
        ),
    )
    issues = validate_ixbrl(path, WhitepaperType.OTHER)
    assert issues == [
        "Non-numeric fact(s) left out of the duplicate comparison, because their continuedAt chain reaches an "
        "ix:continuation that an earlier fact's chain already continues: "
        "DescriptionOfOtherTokenCharacteristicsExplanatory.",
        COMPLETENESS_NOTE,
    ]


def test_two_facts_that_name_the_same_missing_continuation_stay_in_the_duplicate_comparison(tmp_path: Path):
    # Only a continuation that exists is claimed. Two facts whose continuedAt names the same missing id keep
    # their own text, so different texts are an inconsistent duplicate under Guidance 2.2.4, and the shared
    # chain issue does not name them.
    desc = 'name="mica:DescriptionOfOtherTokenCharacteristicsExplanatory" contextRef="c" escape="true"'
    shared = "an earlier fact's chain already continues"
    different = _write(
        tmp_path,
        "missing-different.xhtml",
        _esma_ixbrl(
            body=(
                f'<p><ix:nonNumeric {desc} continuedAt="nope">Text A</ix:nonNumeric></p>'
                f'<p><ix:nonNumeric {desc} continuedAt="nope">Text B</ix:nonNumeric></p>'
            )
        ),
    )
    issues = validate_ixbrl(different, WhitepaperType.OTHER)
    assert [i for i in issues if "inconsistentDuplicateNonnumericFactInInlineXbrlDocument" in i] == [
        "Inconsistent duplicate non-numeric fact(s) for the same concept, context and language "
        "(Reporting Manual Guidance 2.2.4: inconsistentDuplicateNonnumericFactInInlineXbrlDocument): "
        "DescriptionOfOtherTokenCharacteristicsExplanatory."
    ]
    assert not any(shared in i for i in issues)
    assert issues[-1] == COMPLETENESS_NOTE
    same = _write(
        tmp_path,
        "missing-same.xhtml",
        _esma_ixbrl(
            body=(
                f'<p><ix:nonNumeric {desc} continuedAt="nope">Text A</ix:nonNumeric></p>'
                f'<p><ix:nonNumeric {desc} continuedAt="nope">Text A</ix:nonNumeric></p>'
            )
        ),
    )
    issues = validate_ixbrl(same, WhitepaperType.OTHER)
    assert not any(shared in i or "inconsistentDuplicateNonnumeric" in i for i in issues)
    assert issues and issues[-1] == COMPLETENESS_NOTE


# --- Text facts (Guidance 2.4.2) and the regime the table checks use -----------------------------------------


def test_xml_lang_is_asked_of_text_facts_only(tmp_path: Path):
    non_text = (
        '<p><ix:nonNumeric name="mica:AuditIndicatorForOtherToken" contextRef="c" escape="false">true</ix:nonNumeric>'
        '<ix:nonNumeric name="mica:DateOfNotificationForOtherTokenWhitePaper" contextRef="c" escape="false">2026-03-02</ix:nonNumeric>'
        '<ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="en">Token</ix:nonNumeric></p>'
    )
    clean = _write(tmp_path, "lang_ok.xhtml", _esma_ixbrl(body=non_text, root_attrs=""))
    assert validate_ixbrl(clean, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    for concept in ("NameOfOtherToken", "IssuersLegalEntityIdentifier", "DescriptionOfOtherTokenCharacteristicsExplanatory"):
        escape = "true" if concept.endswith("Explanatory") else "false"
        body = f'<p><ix:nonNumeric name="mica:{concept}" contextRef="c" escape="{escape}">{SYNTH_LEI}</ix:nonNumeric></p>'
        path = _write(tmp_path, f"{concept}.xhtml", _esma_ixbrl(body=body, root_attrs=""))
        issues = validate_ixbrl(path, WhitepaperType.OTHER)
        assert any(i.startswith("1 non-nil text fact(s)") and "undefinedLanguageForTextFact" in i for i in issues), concept


def test_language_tells_duplicates_apart_for_text_facts_only(tmp_path: Path):
    booleans = _write(
        tmp_path,
        "bool.xhtml",
        _esma_ixbrl(
            body=(
                '<p><ix:nonNumeric name="mica:AuditIndicatorForOtherToken" contextRef="c" escape="false" xml:lang="en">true</ix:nonNumeric>'
                '<ix:nonNumeric name="mica:AuditIndicatorForOtherToken" contextRef="c" escape="false" xml:lang="de">false</ix:nonNumeric></p>'
            )
        ),
    )
    assert any(
        "inconsistentDuplicateNonnumericFactInInlineXbrlDocument" in i and "AuditIndicatorForOtherToken" in i
        for i in validate_ixbrl(booleans, WhitepaperType.OTHER)
    )


def _table_4_file(tmp_path: Path) -> Path:
    body = '<p><ix:nonNumeric name="mica:EmoneyTokenIssuersTradingName" contextRef="c" escape="false">Synthetic EMI</ix:nonNumeric></p>'
    return _write(
        tmp_path, "table4.xhtml", _esma_ixbrl(body=body, schema_href=ENTRY_POINT_HREFS[WhitepaperType.EMT])
    )


def test_a_worded_regime_yields_to_the_entry_point_the_file_names(tmp_path: Path):
    path = _table_4_file(tmp_path)
    issues = validate_ixbrl(path, None, worded_type=WhitepaperType.OTHER)
    assert issues[0] == (
        "The schemaRef names the entry point of Table 4 (e-money tokens), while the regime taken from the wording "
        "of the draft (Table 2 when the wording names no asset-referenced or e-money token) is Table 2 (other "
        "crypto-assets) and the content checks ran under that regime. The taxonomy checks here "
        "follow the entry point. Check which regime applies, and state it or declare it in the type field of "
        "the template."
    )
    assert not any("Expected schemaRef" in i or "outside Table" in i for i in issues)
    assert issues[-1] == COMPLETENESS_NOTE
    assert validate_ixbrl(path, None, worded_type=WhitepaperType.EMT) == [COMPLETENESS_NOTE]
    # A regime that a marker of the wording names is reported in the same sentence.
    art = validate_ixbrl(path, None, worded_type=WhitepaperType.ART)
    assert "of the draft (Table 2 when the wording names no asset-referenced or e-money token) is Table 3 " in art[0]


def test_a_stated_regime_still_drives_the_table_checks(tmp_path: Path):
    issues = validate_ixbrl(_table_4_file(tmp_path), WhitepaperType.OTHER)
    assert any(i.startswith("Expected schemaRef") for i in issues)
    assert any("outside Table 2" in i for i in issues)
    assert not any("wording of the draft" in i for i in issues)


def test_a_worded_regime_checks_a_file_without_a_known_entry_point(tmp_path: Path):
    path = _write(tmp_path, "unknown_ref.xhtml", _esma_ixbrl(schema_href="https://example.invalid/entry.xsd"))
    issues = validate_ixbrl(path, None, worded_type=WhitepaperType.OTHER)
    assert issues[0] == (
        f"Expected schemaRef '{ENTRY_POINT_HREFS[WhitepaperType.OTHER]}' for Table 2 (other crypto-assets), "
        "found https://example.invalid/entry.xsd."
    )


def test_loader_passes_a_worded_regime_as_such(tmp_path: Path):
    path = _table_4_file(tmp_path)
    whitepaper = load_whitepaper(path)
    assert whitepaper.type is WhitepaperType.OTHER
    issues = whitepaper.metadata["ixbrl_issues"]
    assert any("wording of the draft (Table 2 when" in i and "is Table 2 (other" in i for i in issues)
    assert not any("outside Table 2" in i for i in issues)

    stated = load_whitepaper(path, whitepaper_type=WhitepaperType.OTHER).metadata["ixbrl_issues"]
    assert any("outside Table 2" in i for i in stated)
    assert not any("wording of the draft" in i for i in stated)


def test_referenced_local_image_extension_mismatch_and_svg_scripts(tmp_path: Path):
    fact = '<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false">Token</ix:nonNumeric></p>'
    (tmp_path / "logo.png").write_bytes(b"\xff\xd8\xff\xe0JFIF")
    mismatch = _write(
        tmp_path,
        "mismatch.xhtml",
        _esma_ixbrl(body=fact + '<p><img src="logo.png" alt="Logo"/></p>'),
    )
    issues = validate_ixbrl(mismatch, WhitepaperType.OTHER)
    assert any("imageDoesNotMatchItsFileExtension" in i for i in issues)

    (tmp_path / "valid.png").write_bytes(base64.b64decode(PNG_1X1_B64))
    valid_ref = _write(
        tmp_path,
        "ok.xhtml",
        _esma_ixbrl(body=fact + '<p><img src="valid.png?v=1#logo" alt="Logo"/></p>'),
    )
    assert validate_ixbrl(valid_ref, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    (tmp_path / "exec.svg").write_text(
        '<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>', encoding="utf-8"
    )
    svg_exec = _write(
        tmp_path,
        "svg_exec.xhtml",
        _esma_ixbrl(body=fact + '<p><img src="exec.svg" alt="Chart"/></p>'),
    )
    exec_issues = validate_ixbrl(svg_exec, WhitepaperType.OTHER)
    assert any("executableCodePresent" in i for i in exec_issues)
    assert not any("imageDoesNotMatchItsFileExtension" in i for i in exec_issues)

    # Path traversal outside base_dir, remote URLs, and missing files never fail or read outside base_dir.
    outside = tmp_path.parent / "outside_secret.png"
    outside_created = False
    if not outside.exists():
        outside.write_bytes(b"NOT_A_PNG")
        outside_created = True
    try:
        sub = tmp_path / "sub"
        sub.mkdir()
        safe = _write(
            sub,
            "safe.xhtml",
            _esma_ixbrl(
                body=(
                    fact
                    + '<p><img src="../logo.png" alt="Up"/>'
                    + '<img src="../../outside_secret.png" alt="Outside"/>'
                    + '<img src="https://example.invalid/logo.png" alt="Remote"/>'
                    + '<img src="missing.png" alt="Missing"/></p>'
                )
            ),
        )
        # ../logo.png sits outside sub/ (relative to sub/ it goes above base_dir!), so it is ignored too.
        assert validate_ixbrl(safe, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]
    finally:
        if outside_created:
            outside.unlink(missing_ok=True)


def test_tagged_text_fact_only_in_foreign_language(tmp_path: Path):
    foreign = _write(
        tmp_path,
        "foreign_lang.xhtml",
        _esma_ixbrl(
            root_attrs='xml:lang="en"',
            body='<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="de">Muster</ix:nonNumeric></p>',
        ),
    )
    issues = validate_ixbrl(foreign, WhitepaperType.OTHER)
    assert any(
        "taggedTextFactOnlyInLanguagesOtherThanLanguageOfAReport" in i and "NameOfOtherToken" in i
        for i in issues
    )

    # Bilingual facts (both report language and another language for the same concept+context) pass.
    bilingual = _write(
        tmp_path,
        "bilingual.xhtml",
        _esma_ixbrl(
            root_attrs='xml:lang="en"',
            body=(
                '<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="de">Muster</ix:nonNumeric>'
                '<ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="en">Sample</ix:nonNumeric></p>'
            ),
        ),
    )
    assert validate_ixbrl(bilingual, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    # Regional subtags match the primary report language subtag.
    regional = _write(
        tmp_path,
        "regional.xhtml",
        _esma_ixbrl(
            root_attrs='xml:lang="en"',
            body='<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="en-GB">Token</ix:nonNumeric></p>',
        ),
    )
    assert validate_ixbrl(regional, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

    # When root omits xml:lang, ix:references provides the report language.
    via_refs = _write(
        tmp_path,
        "via_refs.xhtml",
        _esma_ixbrl(
            root_attrs="",
            body='<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="fr">Jeton</ix:nonNumeric></p>',
        ),
    )
    ref_issues = validate_ixbrl(via_refs, WhitepaperType.OTHER)
    assert any("taggedTextFactOnlyInLanguagesOtherThanLanguageOfAReport" in i for i in ref_issues)

    # Unknown report language skips the foreign-only check rather than guessing.
    no_report_lang_html = _esma_ixbrl(
        root_attrs="",
        body='<p><ix:nonNumeric name="mica:NameOfOtherToken" contextRef="c" escape="false" xml:lang="fr">Jeton</ix:nonNumeric></p>',
    ).replace('<ix:references xml:lang="en">', "<ix:references>")
    unknown_lang = _write(tmp_path, "unknown_report_lang.xhtml", no_report_lang_html)
    assert validate_ixbrl(unknown_lang, WhitepaperType.OTHER) == [COMPLETENESS_NOTE]

