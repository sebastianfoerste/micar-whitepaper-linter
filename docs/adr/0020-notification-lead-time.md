# 0020. Notification lead times of Art. 8(5), Art. 12(2) and Art. 51(11) MiCAR

Status: Accepted (2027-01-01). Rank 7 of the [competitive update](../research/2026-11-competitive-update.md).

## Context

Art. 8(5) and Art. 51(11) MiCAR ask for notification at least 20 working days before publication. Art. 12(2) asks for at least seven working days for a modified Title II white paper. Table 2 carries the dates in fields 01 and F.10; Table 4 in I.01 and B.9. `ITS.CROSS_FIELD_CONSISTENCY` already compared those fields on numbered-field XHTML (ADR 0012). JSON, PDF, DOCX and Markdown drafts did not run that check.

The paragraphs were read on 2027-01-01 in the Official Journal text in English and German (OJ L 150, 9.6.2023, CELEX 32023R1114).

## Decision

Add `COMMON.NOTIFICATION_LEAD_TIME` (MAJOR) for Title II and EMT white papers. It counts weekdays (Monday to Friday) from the day after notification up to and including the publication day and deducts no public holiday. A count below the minimum, and a count from the minimum up to the existing margin (20 to 24, or 7 to 9 for a Title II modification), goes to Review. The report has no Fail status. ART white papers do not run the rule: Title III has no such paragraph.

On numbered-field XHTML the new rule reports the lead time, and `ITS.CROSS_FIELD_CONSISTENCY` no longer repeats it. Other drafts read the `notification_date` section and a labelled publication date.

## Consequences

- One new rule ID. Rule pages are regenerated.
- A JSON example without a publication date goes to Review on this rule.

## Non-negotiables check

- No model and no network call.
- Fail closed: a missing notification date is Missing; a missing publication date is Review.
- Outputs name counts and articles, never draft text.
- A pass is never described as compliance.
