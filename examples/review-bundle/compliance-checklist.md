# MiCAR Whitepaper Compliance Review Log

- **Document Title**: Synthetic EuroStable ART White Paper
- **Regime/Type**: ART
- **Source File**: examples/art-stablecoin.json
- **SHA-256 Checksum**: `8ed68a4c824d42a34757ab78b886bf8a01d6160508c1eec48e5df7d5a179f2cb`
- **Review Timestamp**: 2027-01-01 15:42:39

## Extraction Notes

The linter recorded these notes while reading the draft. They can qualify any automated result, including a Pass, so read them before relying on the results.

- Field-level checks of the templates of Implementing Regulation (EU) 2024/2984 and Delegated Regulations (EU) 2025/421 and 2025/422 run only on drafts in the numbered-field layout (XHTML). This draft has no field numbers, so 65 point checks and 7 template checks did not run. They are left out of this report and count neither as passed nor as open; check the white paper in the numbered-field layout to run them.

## Rule Compliance Checklist

| Rule ID | Citation | Description | Severity | Status | Reviewer Checked |
|---|---|---|---|---|---|
| `COMMON.SUMMARY` | Art. 6 Abs. 7, Art. 19 Abs. 6, Art. 51 Abs. 6 MiCAR | Plain-language summary | BLOCKER | **REVIEW** | [ ] |
| `COMMON.RISK_WARNING` | Art. 6 Abs. 5, Art. 19 Abs. 4, Art. 51 Abs. 4 MiCAR | Mandatory risk warning statement | BLOCKER | **PASS** | [x] |
| `COMMON.MANAGEMENT_STATEMENT` | Art. 6 Abs. 6, Art. 19 Abs. 5, Art. 51 Abs. 5 MiCAR | Statement by the management body on completeness, fairness, and clarity | BLOCKER | **PASS** | [x] |
| `COMMON.NOTIFICATION_DATE` | Art. 6 Abs. 8, Art. 19 Abs. 7, Art. 51 Abs. 7 MiCAR | Date of notification to the competent authority | MAJOR | **PASS** | [x] |
| `COMMON.LANGUAGE` | Art. 6 Abs. 9, Art. 19 Abs. 8, Art. 51 Abs. 8 MiCAR | Language of the white paper (home Member State official language or customary in international finance) | MAJOR | **PASS** | [x] |
| `COMMON.IXBRL_TAGGING` | Art. 2 VO (EU) 2024/2984 | Inline XBRL (iXBRL) compliance and ESMA metadata tagging | BLOCKER | **MISSING** | [ ] |
| `COMMON.LEI_CHECK_DIGITS` | Anhang I Teil A Nr. 5, Teil B Nr. 5, Teil C Nr. 5, Anhang II Teil A Nr. 5, Anhang III Teil A Nr. 5 MiCAR | Legal Entity Identifier format and check digits (ISO 17442, ISO/IEC 7064 MOD 97-10) | MAJOR | **PASS** | [x] |
| `COMMON.LEI_CONSISTENCY` | Anhang I Teil A Nr. 5, Teil B Nr. 5, Teil C Nr. 5, Anhang II Teil A Nr. 5, Anhang III Teil A Nr. 5 MiCAR | Legal Entity Identifiers agree across the party sections and the rest of the draft | MAJOR | **PASS** | [x] |
| `COMMON.ABSOLUTE_CLAIMS` | Art. 6 Abs. 2, Art. 19 Abs. 2, Art. 51 Abs. 2 MiCAR | No listed absolute claims that can make the information misleading (wording only; every section; Review only) | MAJOR | **PASS** | [x] |
| `ANNEX_II.FUTURE_VALUE` | Art. 19 Abs. 3 MiCAR | No assertions on the future value of the crypto-asset other than the loss-of-value statement of Art. 19(4) (listed wording only; every section) | MAJOR | **PASS** | [x] |
| `ANNEX_II.A` | Anhang II Teil A MiCAR | Information about the issuer of the ART (identity, management body, governance arrangements) | BLOCKER | **PASS** | [x] |
| `ANNEX_II.B` | Anhang II Teil B MiCAR | Information about the asset-referenced token (characteristics, plans and milestones) | BLOCKER | **PASS** | [x] |
| `ANNEX_II.C` | Anhang II Teil C MiCAR | Information about the offer to the public of the ART or its admission to trading | BLOCKER | **PASS** | [x] |
| `ANNEX_II.D` | Anhang II Teil D i.V.m. Art. 39 MiCAR | Rights and obligations of holders (permanent right of redemption, complaints handling) | BLOCKER | **PASS** | [x] |
| `ANNEX_II.E` | Anhang II Teil E MiCAR | Information on the underlying technology (DLT, protocols, consensus mechanism, audit outcome) | BLOCKER | **PASS** | [x] |
| `ANNEX_II.F` | Anhang II Teil F MiCAR | Risk factors specific to ARTs (reserve of assets, issuer, offer or admission to trading, token, operationalisation, technology and any mitigation measures) | BLOCKER | **PASS** | [x] |
| `ANNEX_II.G.COMPOSITION_DISCLOSURE` | Anhang II Teil G Nr. 1 und 2 MiCAR | Reserve composition and value alignment mechanism (Annex II Part G Nos. 1 and 2 MiCAR) | BLOCKER | **PASS** | [x] |
| `ANNEX_II.G.DEPOSIT_FLOOR_REVIEW` | Anhang II Teil G i.V.m. Art. 35 Abs. 4, Art. 36 Abs. 4 Buchst. d, Art. 45 Abs. 3 und Art. 45 Abs. 7 Buchst. b MiCAR | Candidate deposit floor for the reserve (30 % under Art. 36(4)(d); 60 % under Art. 45(7)(b) for significant ARTs, or for non-significant ARTs via Arts. 35(4) and 45(3) MiCAR) - lawyer review required | BLOCKER | **REVIEW** | [ ] |
| `ANNEX_II.G.CUSTODY` | Anhang II Teil G i.V.m. Art. 36 Abs. 2, Art. 37 MiCAR | Custody of the reserve assets (Art. 37 MiCAR) and their legal segregation (Art. 36(2) MiCAR) | BLOCKER | **REVIEW** | [ ] |
| `ANNEX_II.G.VALUATION_AUDIT` | Anhang II Teil D Nr. 10 MiCAR | Referenced assets and valuation of the components of the claim (Annex II Part D No. 10 MiCAR) | BLOCKER | **PASS** | [x] |
| `ANNEX_II.H` | Art. 19 Abs. 1 UAbs. 1 Buchst. h MiCAR i.V.m. Art. 4 VO (EU) 2025/422; Anhang Tabelle 3 Teil H VO (EU) 2024/2984 | Principal adverse environmental and climate-related impact of the consensus mechanism | MAJOR | **PASS** | [x] |
| `ANNEX_II.I` | Anhang II Teil D Nr. 9, 14, 15 und 16, Teil G Nr. 3 i.V.m. Art. 39, Art. 46 Abs. 1 UAbs. 3 Buchst. c und Art. 46 Abs. 4 MiCAR | Redemption rights and procedure (timing, fees, suspension conditions) | BLOCKER | **PASS** | [x] |
| `ITS.NOTIFICATION_DATE_FORMAT` | Anhang Tabelle 2 Feld 01, Tabelle 3 Feld I.01, Tabelle 4 Feld I.01 VO (EU) 2024/2984 | Date of notification written as YYYY-MM-DD, the template's format | BLOCKER | **PASS** | [x] |

## Summary of Findings

- **Passed Checks**: 19
- **Under Review**: 3
- **Missing Sections**: 1
- **BLOCKER Issues**: 4

> [!WARNING]
> **BLOCKER issues are currently open.** The draft is not package-ready for an external review or filing workflow until the gaps are cured and a lawyer has signed off.

## Lawyer Sign-off

This document is an automated disclosure checklist. The reviewing lawyer must sign below only after reviewing the automated findings, the source draft and any filing decision independently.

```
Reviewer Name:  __________________________________
Date of Review: __________________________________
Signature:      __________________________________
```