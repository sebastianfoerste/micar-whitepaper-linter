"""Notification lead times: Art. 8(5), Art. 12(2) and Art. 51(11) MiCAR (notification_lead.py)."""

from __future__ import annotations

from micar_linter.linter import lint_whitepaper
from micar_linter.rules import RULESETS
from micar_linter.whitepaper import Whitepaper, WhitepaperType


def draft(sections: dict[str, str], regime: WhitepaperType = WhitepaperType.OTHER, **metadata) -> Whitepaper:
    return Whitepaper(title="Synthetic draft", type=regime, sections=sections, metadata=metadata)


def finding(document: Whitepaper):
    return next(f for f in lint_whitepaper(document).findings if f.rule.rule_id == "COMMON.NOTIFICATION_LEAD_TIME")


def test_the_rule_runs_for_other_and_emt_and_not_for_art():
    ids = {regime: {rule.rule_id for rule in rules} for regime, rules in RULESETS.items()}
    assert "COMMON.NOTIFICATION_LEAD_TIME" in ids[WhitepaperType.OTHER]
    assert "COMMON.NOTIFICATION_LEAD_TIME" in ids[WhitepaperType.EMT]
    assert "COMMON.NOTIFICATION_LEAD_TIME" not in ids[WhitepaperType.ART]


def test_twenty_working_days_pass_and_a_short_margin_goes_to_review():
    base = {
        "notification_date": "Date of notification: 2026-03-02",
        "offer_or_admission": "Publication date: 2026-04-06.",
    }
    assert finding(draft(base)).status == "pass"
    short = {**base, "offer_or_admission": "Publication date: 2026-03-27."}
    review = finding(draft(short))
    assert review.status == "review"
    assert "Art. 8(5)" in review.issues[0]
    margin = {**base, "offer_or_admission": "Publication date: 2026-03-30."}
    review = finding(draft(margin))
    assert review.status == "review"
    assert "public holidays" in review.issues[0]


def test_modified_title_ii_uses_seven_working_days():
    sections = {
        "notification_date": "Date of notification: 2026-03-02",
        "offer_or_admission": "Publication date: 2026-03-16.",
        "crypto_asset": "The type of submission: MODI.",
    }
    assert finding(draft(sections)).status == "pass"
    early = {**sections, "offer_or_admission": "Publication date: 2026-03-10."}
    review = finding(draft(early))
    assert review.status == "review"
    assert "Art. 12(2)" in review.issues[0]


def test_emt_cites_article_51_11_and_german_messages():
    sections = {
        "notification_date": "Datum der Mitteilung: 2026-03-02",
        "offer_or_admission": "Datum der Veröffentlichung: 2026-03-16.",
    }
    review = finding(draft(sections, WhitepaperType.EMT, language="de"))
    assert review.status == "review"
    assert "Art. 51 Abs. 11" in review.issues[0]


def test_missing_notification_date_fails_closed():
    missing = finding(draft({"notification_date": "TBD", "offer_or_admission": "Publication date: 2026-04-06."}))
    assert missing.status == "missing"


def test_missing_publication_date_goes_to_review():
    review = finding(draft({"notification_date": "Date of notification: 2026-03-02"}))
    assert review.status == "review"
    assert "publication date" in review.issues[0].lower()


def test_numbered_fields_of_tables_2_and_4():
    other = finding(
        draft(
            {"notification_date": "Date of notification: 2026-03-02"},
            numbered_fields={"01": "2026-03-02", "F.10": "2026-04-06"},
        )
    )
    assert other.status == "pass"
    emt = finding(
        draft(
            {"notification_date": "Date of notification: 2026-03-02"},
            WhitepaperType.EMT,
            numbered_fields={"I.01": "2026-03-02", "B.9": "2026-04-06"},
        )
    )
    assert emt.status == "pass"


def test_publication_before_notification_goes_to_review():
    review = finding(
        draft(
            {
                "notification_date": "Date of notification: 2026-04-06",
                "offer_or_admission": "Publication date: 2026-03-02.",
            }
        )
    )
    assert review.status == "review"
    assert "earlier" in review.issues[0]
