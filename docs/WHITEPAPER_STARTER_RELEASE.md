# Whitepaper starter release process

The linter repository is the canonical working repository for both the deterministic linter and the starter template. The public `micar-whitepaper-template` repository remains a GitHub template and release surface.

## Release gate

1. Run `make check` from the repository root.
2. Check the template against the release `v1` points to, because template users run `@v1` and not HEAD:
   - Every command line flag, Action input and output that the template README and the workflow name exists in that release. New flags and inputs on HEAD are no obstacle to a template release, but the template may name them only after `v1` has moved to a release that has them.
   - Run the untouched `whitepaper.json` and each untouched file in `starters/` with that release (for example from `git archive v1`) and with HEAD. No rule passes, and no warning names an unrecognised section key.
   - The template README, the workflow comments and the placeholders of every starter describe what that release reports.
3. Compare the README with the released one. Save `README.md` from the `main` branch of the public repository to a local file and run `python3 scripts/check_whitepaper_starter.py --released-readme <file>`. The script prints the differences and makes no network request. It exits 1 when the released text matches no version of `templates/whitepaper-starter/README.md` in the local history (which needs a full clone): the text was then changed in the public repository, and that change belongs here first.
4. Run `make template-export`.
5. Review `release/micar-whitepaper-template` against the public repository's `main`.
6. After human review, push it to a new branch of the public repository and open a pull request into `main`, and merge it with a merge commit. The public `main` holds the merge commits of earlier releases, which the export does not, so the export never fast-forwards onto it.

The export script makes no network change. It needs a clean working tree: with any change `git status --porcelain` lists (staged, modified or untracked; ignored files do not count), it exits 1 and leaves the branch as it was. Otherwise it deletes and recreates the local branch `release/micar-whitepaper-template` with `git subtree split`, from the committed history of `templates/whitepaper-starter/` at the current HEAD. A fresh checkout has only the `origin` remote. To compare with or publish to the public template repository, add it as a remote yourself. `git remote add` gives it a working push URL, so disable that (for example `git remote set-url --push <name> no_push`) until a human has approved the release.

Change the template only under `templates/whitepaper-starter/` in this repository, because the export carries that folder's history alone: a change made directly in the public repository is not in the next export, and its release pull request keeps it only where the export does not touch the same lines. The public repository's pull request #2 (read-only permissions, a commit-pinned checkout, Dependabot) was copied here for that reason.

## The starters

`starters/other.json`, `starters/art.json` and `starters/emt.json` hold the sections that the rules of each type read. `make template-check` requires that:

- each starter has the top-level keys `title`, `type` and `sections` and no other, because the linter keeps any other key as metadata of the draft;
- its `type` is that of its file name, and it holds exactly the section keys the rules of that type read. The script keeps a copy of these keys, which `tests/test_whitepaper_starters.py` compares with the rules;
- its title and every section open with `REPLACE:`, which the linter reads as unanswered, so an untouched starter passes no rule;
- `whitepaper.json` is a copy of the starter of its type (`art`).

A rule that reads a new section therefore needs a placeholder in the starters of its types and the key in `SECTION_KEYS`. Keep each placeholder short of what its rule looks for (the minimum number of words or one of the listed terms), so that a note whose marker was removed or no longer opens the section gets no pass either; `tests/test_whitepaper_starters.py` checks this for every rule except the two future-value rules, which pass where the draft makes no such assertion. The placeholders cite provisions; read each one in the Official Journal text before changing a citation.
