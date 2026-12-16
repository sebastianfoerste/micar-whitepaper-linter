# 0015. Tagged Inline XBRL facts compared with the answers a reader sees

Status: Accepted (2026-12-15). On 2026-12-15 the owner chose candidate 11 of `docs/research/2026-11-competitive-update.md`, the tag-versus-text check. The build made the choices recorded under Decision: the rule ID and severity, the field map, the cases checked and their thresholds.

## Context

Art. 2(1) of Implementing Regulation (EU) 2024/2984 has a white paper drawn up in XHTML with the fields of the Annex marked using Inline XBRL 1.1. Art. 2(2) makes the elements of the taxonomy those of Table 2, 3 or 4 of the Annex. Recital 6 gives the reason: Inline XBRL lets one document be machine-readable and human-readable at the same time. A tagged value that differs from the answer a reader sees gives the two readers two different white papers. The English Official Journal text of Art. 2 and recital 6 was read on 2026-12-15; the German text was not read for this record.

Before this record every field check read the text a reader sees, and the rule pages of the template checks said so: a transformation can show a value in another form than the one the fact reports, and a reviewer had to confirm the tagged values. `COMMON.IXBRL_TAGGING` checks the namespace, the taxonomy elements, the entry point and the Reporting Manual rules (ADR 0012), and never compares a fact with its field's answer.

Comparing the two needs a map from each taxonomy element to the field it tags. The ESMA MiCA Taxonomy 2025 files, read on 2026-12-15, give it: the English terse label of each element starts with the field number, and an element without a number sits under a numbered element in the table's presentation. No element maps to two fields across the three tables.

The check was tried locally on three white papers for crypto-assets other than ARTs and EMTs from ESMA's interim register, downloaded and not committed. Two carried no Inline XBRL fact of Table 2. The third carried 217. Its first run gave several false issues: a table of contents tagged with field 00, prose answers declining a field, an address subdivision given as a code, and long answers tagged in parts. It also showed an extractor bug: a list numbered 10 or higher inside a lettered field opened a leading field of Table 2 and cut the answer short. After the changes below, the check reports four fields of that file: a hidden text one word different from the text shown, a hidden placeholder date where the answer gives no date, a zero where the answer gives prose, and an indicator converted to another unit and rounded to zero.

On 2026-12-16 the check ran locally on eleven EMT white papers (Table 4) from the same register, also not committed; the register listed no ART white paper that day. Six files carry 115 to 141 facts of Table 4 and are read. Two of them pass, and four give review for S.8 or S.11 tagged with `@scale` by a thousand or more while the answer gives no word for that magnitude, which the reviewer reads against the unit the answer states. The other five give Missing: one binds the facts to a namespace and entry point that are not the taxonomy's, one uses the draft taxonomy of 2023 and predates the Implementing Regulation, and three are HTML that is no well-formed XML (two saved from an interactive viewer, one a web page that embeds the table), so `COMMON.IXBRL_TAGGING` names the reason. Before the run, answers that open with "This field does not apply", "Not available" or "N/A" and a reason counted as answered and needed a fact; they count as unanswered now (`opens_not_applicable` in `placeholders.py`), and the show case export's heading rows and unit cells no longer join the answers the facts are compared with.

## Options

1. **Leave the comparison to the reviewer.** The rule pages already say a reviewer confirms the tagged values. A reviewer reading the rendered page sees none of the hidden facts.
2. **A template rule that compares the facts with the field answers.** It runs where the field rules run, on numbered-field XHTML, and reads the facts of the same file.
3. **A full XBRL processor.** Arelle reads every transformation and would also give the taxonomy's own validation. ADR 0004 leaves the Arelle extra to the owner, and the comparison needs only the facts and their fields.

## Decision

Option 2: `ITS.TAG_TEXT_CONSISTENCY`, MAJOR, cited as Art. 2 Abs. 1 und 2 i.V.m. Anhang Tabellen 2 bis 4 VO (EU) 2024/2984, in `TEMPLATE_RULES` and in `FIELD_TEMPLATE_RULE_IDS`, so it does not run on a draft without field numbers (ADR 0005). Its finding is anchored to `offer_or_admission`, as the other template rules are.

- **Map.** `mica_taxonomy.py` adds `CONCEPT_FIELDS` (492 elements to their field numbers; the third level, such as AA.3.1, counts as its field AA.3) and `ENUMERATION_CODES` (the taxonomy's members to the template's codes). Country members are read by their ISO 3166-1 alpha-2 code and currency members by their ISO 4217 code, under the namespaces of xbrl.org's own element files. The member for an offer to the public maps to `OTPC`, the code of the Implementing Regulation, although its terse label reads OTCP.
- **Reading.** `tagged_facts.py` reads the facts of the regime's table with lxml and the tree walk of `ixbrl.py`: it follows continuations, leaves out `ix:exclude`, applies `@scale` and `@sign`, and reads dates, true or false values and members in the transformation formats it knows. A fact inside `ix:hidden` or an element styled `display:none` is hidden. The loader keeps the facts under the reserved metadata key `tagged_facts` for a numbered-field XHTML draft other than a saved viewer page; a file that is no well-formed XML leaves the key unset.
- **Comparison.** `tag_text.py`, on the standard library, so the playground's JSON path can import it. Missing without a fact of the table; review in eight cases, each naming its fields:
  1. a fact a reader sees shows text whose start, its first 60 letters and digits, is missing from its field's answer and appears in another field's answer;
  2. a hidden text or LEI that neither its field nor the visible text of the file shows, ISO 3166-2 subdivision codes exempt;
  3. a tagged value that differs from the value the answer shows (true or false, a date written YYYY-MM-DD, codes, or a hidden number's significant digits), or a hidden value for a field the draft does not show;
  4. a number scaled by a thousand or more without a word for that magnitude in its answer;
  5. a negative number without a minus sign or opening bracket before its text;
  6. a nil fact on a field whose answer gives a value of the field's data type;
  7. an answered field of the table without a fact;
  8. a field tagged with text facts alone whose answer holds at least 80 letters and digits, of which the facts a reader sees cover less than half.

  An answer that is empty, a placeholder, marked not applicable, opens with a not-applicable marker and a reason ("N/A, no cap", "This field does not apply.", "Not available.") or opens by declining the field ("Not applicable, as ...", "Entfällt, da ...") counts as unanswered. The thresholds (60 characters, 80 characters, one half) are the project's own; no provision sets them.
- **Extractor fix.** In `numbered_fields.py` a number above 10 at the start of a text block no longer opens a leading field, since no table has one, and 10 opens none right after item 9 of a list in the answer to a lettered field. Elsewhere 10 still opens field 10 of Table 2.
- **Outputs.** No message quotes the draft: issues name field numbers and the kind of value, so the rule is not in `DRAFT_ECHO_RULES`. The not-run note of a draft without field numbers counts seven template checks.

## Consequences

- The rule pages of the other template checks name this rule where they say they do not read the tags.
- A unit conversion or rounding that changes the digits of a hidden number gives an issue, and one that keeps them does not. Transformation formats the reader does not know leave a value unread, without an issue.
- The check rests on the 2025 taxonomy. A new taxonomy version needs the map rebuilt, which the citation watch's taxonomy check signals.
- The playground's JSON path now imports `tag_text.py` and through it `mica_taxonomy.py`, both on the standard library; a JSON draft carries no facts, so the rule does not run there. For an XHTML draft the playground loads lxml and runs the loader as the CLI does.

## Non-negotiables check

- No model and no network call: the map is static data in the package, and the reader parses the local file with network access off.
- Fail closed: a file whose tags cannot be read is missing, never passed; the rule never passes without a fact of the table.
- Outputs without draft text: the messages name field numbers and kinds of value only.
- A pass is never described as compliance: a pass says that the facts read agree with the answers in the cases above, and the rule page lists what it does not check.
