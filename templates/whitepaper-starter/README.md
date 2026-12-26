# micar-whitepaper-template

A starter repository for drafting a MiCAR crypto-asset white paper with continuous linting. Click **Use this template**, fill in `whitepaper.json` section by section, and let CI tell you which mandatory disclosures are still open.

Every push to `main` and every pull request runs [micar-whitepaper-linter](https://github.com/sebastianfoerste/micar-whitepaper-linter) and reports each open finding with its citation in the **Actions** tab. The default workflow runs in report mode (`strict: 'false'`), so open findings do not fail the check while you draft (a `whitepaper.json` the linter cannot load, such as invalid JSON or an unknown `"type"`, still does). Flip `strict` to `'true'` in `.github/workflows/micar-lint.yml` when you want the build to **fail on any open (Review or Missing) BLOCKER** before you notify the white paper or submit it for approval. Without a sign-off file the build then always fails: the iXBRL format BLOCKER can never pass for `whitepaper.json`, and for an asset-referenced token (the default `"type": "art"`) neither can the deposit-floor BLOCKER (see below). Read the log for the others.

Two BLOCKER checks never pass for this draft, by design. The iXBRL format check cannot be met by a JSON draft, because the notification format is XHTML with Inline XBRL tagging. For an asset-referenced token, the deposit floor of the reserve of assets (Art. 35(4), 36(4)(d), 45(3) and 45(7)(b) MiCAR) always stays open for a lawyer. A green pipeline never means the white paper is lawful, complete, or ready to notify or submit for approval. That judgment stays with your lawyer.

A reviewer who has checked these points outside the linter can record that in a sign-off file for one exact version of a white paper file. The iXBRL point can be checked only on the XHTML file that will be notified or submitted for approval, so set `whitepaper:` in the workflow to that file before you sign it off. Pass the sign-off file with `extra-args: --signoff signoff.json` (linter 1.4.0 or later). A strict build then fails only on the other open BLOCKERs. The findings stay open in the report, and any change to the white paper file voids the entry. The [linter's documentation](https://github.com/sebastianfoerste/micar-whitepaper-linter/blob/main/docs/DETAILS.md#strict-mode-with-a-sign-off-file) shows the format.

You can also lint drafts [live in the browser](https://sebastianfoerste.github.io/micar-whitepaper-linter/playground/). Nothing you paste leaves the page.

## How to use it

1. **Use this template** → create your repository (private is fine).
2. Choose the token type before you write anything. `whitepaper.json` starts as the draft of an asset-referenced token (`"type": "art"`), the same file as `starters/art.json`. For another type, copy its starter over `whitepaper.json`: `starters/other.json` for a crypto-asset other than an asset-referenced token or e-money token, `starters/emt.json` for an e-money token.

   ```bash
   cp starters/emt.json whitepaper.json
   ```

   Each starter sets `"type"` and holds the sections that the linter's rules for that type read (Arts. 6, 19 and 51 and Annexes I to III MiCAR). The workflow lints `whitepaper.json` only.
3. Edit `whitepaper.json`. Replace every `REPLACE:` placeholder; each section's placeholder states the disclosure the section must carry, and most cite the MiCAR provision (check each citation against your token). A section that still opens with `REPLACE:` reports Missing ("Section still holds the template's REPLACE: note.").
4. Push to `main` or open a pull request. Open the **Actions** tab: the `micar-lint` run lists every open finding with its citation (article and paragraph, or annex part).
5. Work the findings down, then hand the draft to counsel. The linter checks structure and required disclosure elements, not legal sufficiency.

## What the linter checks

Deterministic rules (no LLM, same input, same findings). For each mandatory section (summary, risk warning, management-body statement, redemption, reserve of assets, …) and each annex-specific item for the token type, the linter checks that the section exists, meets a minimum length and contains the expected keywords, with the notification-date and language checks looking for a calendar date and an official EU language, and the contact checks for `other` and `emt` drafts under Annex I, Part A, point 6 and Annex III, Part A, point 6 MiCAR looking for a telephone number, an e-mail address and a period in days. It also checks the format and check digits of each LEI in the draft. It does not compare your text with the wording MiCAR prescribes (the one exception is the first-page statement for Title II and e-money token white papers under Art. 6(3) and Art. 51(3) MiCAR, in English or German), and it does not judge whether a disclosure is accurate or adequate. Findings are staged pass / review / missing.

The rules, their citations and their tests live in [micar-whitepaper-linter](https://github.com/sebastianfoerste/micar-whitepaper-linter), which is the source of truth; this README only summarises them.

The workflow pins the linter's `@v1` tag, which follows the latest 1.x release (from v1.3.0, including the Art. 39 and Annex II, Parts D and G MiCAR ART redemption and reserve checks, the first-page statement check, calendar-date and EU-language checks, and treating a leading `REPLACE:` note as unanswered). The linter's [changelog](https://github.com/sebastianfoerste/micar-whitepaper-linter/blob/main/CHANGELOG.md) lists what each release changes.

## Scope and honesty

- Not legal advice. A draft can pass every check that can pass and still be misleading.
- The template covers the white paper content requirements, not the authorization or notification procedure itself.
- Template text is synthetic guidance; nothing in it describes a real issuer or token.

## License

MIT. The linter behind the CI check is separately MIT-licensed at [sebastianfoerste/micar-whitepaper-linter](https://github.com/sebastianfoerste/micar-whitepaper-linter).
