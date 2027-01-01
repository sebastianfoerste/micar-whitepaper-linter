# Architecture decision records

| ADR | Title | Status |
|---|---|---|
| [0001](0001-ci-outputs-sarif-mapping.md) | CI outputs: SARIF mapping, summary and annotations | Accepted |
| [0002](0002-generated-rule-pages.md) | Generated rule pages with executed examples | Accepted |
| [0003](0003-playground-editor.md) | Playground editor and section highlighting | Proposed |
| [0004](0004-arelle-optional-extra.md) | Arelle as an optional CLI extra for taxonomy assertions | Proposed (never-pass rule for the format gate decided 2026-11-10) |
| [0005](0005-point-level-rule-ids.md) | Point-level rule IDs | Proposed (option chosen 2026-10-28, open point settled 2026-10-29, first rules built 2026-10-30, the other points carried by template fields 2026-11-04) |
| [0006](0006-shared-site-tokens.md) | Shared site tokens (light theme; dark theme removed 2026-10-21) | Accepted |
| [0007](0007-lei-rules.md) | LEI check-digit and consistency rules | Accepted |
| [0008](0008-strict-exit-codes.md) | Exit codes of `--coverage --strict` and strict directory runs | Accepted (2026-11-10) |
| [0009](0009-marketing-communications.md) | Marketing communications under Art. 7, 29 and 53 MiCAR | Accepted (2026-11-25; amended 2027-01-01) |
| [0010](0010-strict-signoff-file.md) | A sign-off file for the never-pass gates of `--strict` | Accepted (2026-11-25) |
| [0011](0011-declared-white-paper-type.md) | Read the declared white-paper type before inferring it from the prose | Accepted (decided 2026-11-10 in a Claude Code session on the owner's instruction to answer the open decisions) |
| [0012](0012-native-ixbrl-reporting-manual-and-consistency.md) | Native offline iXBRL / ESMA Reporting Manual checks, Table 4 sustainability indicators, and cross-field consistency | Accepted (2026-11-27; amended 2026-12-03 and 2026-12-05) |
| [0013](0013-art-8-4-explanation.md) | The explanation under Art. 8(4) MiCAR | Accepted (2026-12-15) |
| [0014](0014-esma-eba-qa-references.md) | ESMA and EBA Q&As linked to rules and documents | Accepted (2026-12-15) |
| [0015](0015-tag-text-consistency.md) | Tagged Inline XBRL facts compared with the answers a reader sees | Accepted (2026-12-15) |
| [0016](0016-fail-on-severity.md) | A severity threshold for the exit code: `--fail-on` | Accepted (2026-12-23) |
| [0017](0017-pdf-sections-by-field-number.md) | Read the sections of a PDF by the field numbers it prints | Proposed (built 2026-12-22; three points for the owner) |
| [0018](0018-browser-docx-import.md) | Browser import of a Word white paper draft | Proposed (built 2027-01-01; two points for the owner) |
| [0019](0019-word-add-in.md) | A Word add-in that runs the same engine without upload | Proposed (design note only) |
| [0020](0020-notification-lead-time.md) | Notification lead times of Art. 8(5), Art. 12(2) and Art. 51(11) MiCAR | Accepted (2027-01-01) |
| [0021](0021-absolute-claims.md) | Absolute claims under Art. 6(2), Art. 19(2) and Art. 51(2) MiCAR | Accepted (2027-01-01) |

Each record has Status, Context, Options, Decision, Consequences and a non-negotiables check. "Accepted" records describe code in this repository; "Proposed" records describe nothing built yet, except ADR 0005, whose point rules are built for every Annex point that a template field carries, ADR 0016, whose flag is built and awaits the owner's decision, and ADR 0017, whose reader is built and whose open points are the owner's.

The evidence tag after a statement about another tool says how the statement was checked. Observed: read in the tool's source code, documentation or package metadata. Claimed: taken only from marketing, a search-result snippet or another party's statement. Each record names the sources of its tagged statements.
