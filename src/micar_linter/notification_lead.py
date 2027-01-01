"""Notification lead times of Art. 8(5), Art. 12(2) and Art. 51(11) MiCAR.

Art. 8(5) and Art. 51(11) ask for notification at least 20 working days before publication. Art. 12(2) asks
for at least seven working days for a modified Title II white paper. The linter counts weekdays (Monday to
Friday) from the day after notification up to and including the publication day and deducts no public
holiday. A count from the minimum up to the margin goes to Review: that margin is the linter's own allowance
for public holidays and for the open question whether the publication day counts. A shorter count also goes
to Review, never to a Fail status: the report has pass, review and missing only.

On numbered-field XHTML, ITS.CROSS_FIELD_CONSISTENCY already compares fields 01 and F.10 (Table 2) and I.01
and B.9 (Table 4). This module is the same comparison for every other draft: the notification_date section,
a labelled publication date, and modification wording or a MODI code where it is available.

The paragraphs were read in the Official Journal text in English and German (OJ L 150, 9.6.2023, CELEX
32023R1114) as the Publications Office Cellar served it on 2027-01-01:
"at least 20 working days before the date of publication" / "mindestens 20 Arbeitstage vor dem Datum der
Veröffentlichung"; Art. 12(2) "at least seven working days before their publication" / "mindestens sieben
Arbeitstage vor ihrer Veröffentlichung".
"""

from __future__ import annotations

import re
from datetime import date

from micar_linter.consistency import lead_time_issue, weekdays_between
from micar_linter.marketing_checks import publication_dates_in
from micar_linter.template_checks import calendar_dates_in
from micar_linter.whitepaper import Whitepaper, WhitepaperType

_LEAD_DAYS = 20
_MODIFIED_LEAD_DAYS = 7
_MODI = re.compile(
    r"\b(?:MODI|modified\s+(?:crypto-asset\s+)?white\s+paper|type\s+of\s+submission\s*[:\-]?\s*MODI|"
    r"geändert(?:es|en)?\s+(?:Kryptowerte-)?Whitepaper|Art\s+der\s+Einreichung\s*[:\-]?\s*MODI)\b",
    re.IGNORECASE,
)
_CORR = re.compile(r"\b(?:CORR|EROR|ERROR)\b")


def _first_date(text: str) -> date | None:
    dates = calendar_dates_in(text)
    return dates[0] if dates else None


def _publication_date(whitepaper: Whitepaper) -> date | None:
    numbered = whitepaper.metadata.get("numbered_fields")
    if isinstance(numbered, dict):
        field = {WhitepaperType.OTHER: "F.10", WhitepaperType.EMT: "B.9"}.get(whitepaper.type)
        if field and (found := _first_date(str(numbered.get(field, "")))):
            return found
    texts = [
        whitepaper.section("notification_date"),
        whitepaper.section("offer_or_admission"),
        whitepaper.section("crypto_asset"),
        whitepaper.section("emt"),
        str(whitepaper.metadata.get("document_text", "")),
        *whitepaper.sections.values(),
    ]
    for text in texts:
        found = publication_dates_in(text)
        if found:
            return found[0]
    return None


def _notification_date(whitepaper: Whitepaper) -> date | None:
    numbered = whitepaper.metadata.get("numbered_fields")
    if isinstance(numbered, dict):
        field = "01" if whitepaper.type is WhitepaperType.OTHER else "I.01"
        if found := _first_date(str(numbered.get(field, ""))):
            return found
    return _first_date(whitepaper.section("notification_date"))


def _is_modification(whitepaper: Whitepaper) -> bool:
    numbered = whitepaper.metadata.get("numbered_fields")
    blob = "\n".join(
        [
            whitepaper.section("crypto_asset"),
            whitepaper.section("emt"),
            whitepaper.section("offer_or_admission"),
            str(whitepaper.metadata.get("document_text", "")),
            *(str(value) for value in (numbered or {}).values()),
        ]
    )
    return bool(
        whitepaper.type is WhitepaperType.OTHER and _MODI.search(blob) and not _CORR.search(blob)
    )


def lead_time_finding_data(whitepaper: Whitepaper, is_de: bool) -> tuple[str, tuple[str, ...]]:
    """Status and issues for the lead-time rule. Missing when the notification date cannot be read."""
    if whitepaper.type is WhitepaperType.ART:
        return "pass", ()
    notified = _notification_date(whitepaper)
    published = _publication_date(whitepaper)
    if notified is None:
        msg = (
            "Kein Datum der Mitteilung gefunden, daher kann die Frist bis zur Veröffentlichung nicht "
            "gezählt werden."
            if is_de
            else "No date of notification was found, so the period until publication cannot be counted."
        )
        return "missing", (msg,)
    if published is None:
        msg = (
            "Kein Datum der Veröffentlichung gefunden, daher kann die Frist nach der Mitteilung nicht "
            "gezählt werden."
            if is_de
            else "No publication date was found, so the period after notification cannot be counted."
        )
        return "review", (msg,)
    if published < notified:
        msg = (
            "Das Datum der Veröffentlichung liegt vor dem Datum der Mitteilung."
            if is_de
            else "The publication date is earlier than the date of notification."
        )
        return "review", (msg,)
    modified = _is_modification(whitepaper)
    if whitepaper.type is WhitepaperType.EMT:
        minimum, article = _LEAD_DAYS, ("Art. 51(11)", "Art. 51 Abs. 11")
        modified = False
    elif modified:
        minimum, article = _MODIFIED_LEAD_DAYS, ("Art. 12(2)", "Art. 12 Abs. 2")
    else:
        minimum, article = _LEAD_DAYS, ("Art. 8(5)", "Art. 8 Abs. 5")
    wd = weekdays_between(notified, published)
    issue = lead_time_issue(wd, minimum, article, ("notification", "publication"), modified, is_de)
    if issue:
        return "review", (issue,)
    return "pass", ()
