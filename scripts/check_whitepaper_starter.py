#!/usr/bin/env python3
"""Validate the starter template without changing its public interface.

`make template-check` runs this file under the system python3 without the package installed, so it uses the
standard library only and holds a copy of the section keys (SECTION_KEYS).

With --released-readme it also compares the README of the public template repository, saved to a local file,
with the canonical one. It makes no network request.
"""

from __future__ import annotations

import argparse
import difflib
import json
import subprocess
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = ROOT / "templates" / "whitepaper-starter"

DRAFT_KEYS = {"title", "type", "sections"}
PLACEHOLDER = "REPLACE:"

_COMMON_SECTIONS = {
    "summary",
    "risk_warning",
    "management_statement",
    "notification_date",
    "language",
    "issuer",
    "offer_or_admission",
    "rights_and_obligations",
    "technology",
    "risks",
    "environmental_impact",
}
# The sections that the rules of each type read (Rule.section in RULESETS), without ixbrl_tagging, under which
# the format gate reports. tests/test_whitepaper_starters.py compares this copy with the rules.
SECTION_KEYS = {
    "other": _COMMON_SECTIONS
    | {"not_approved_statement", "offeror", "trading_platform_operator", "project", "crypto_asset"},
    "art": _COMMON_SECTIONS | {"art", "reserve_of_assets", "redemption"},
    "emt": _COMMON_SECTIONS | {"not_approved_statement", "emt", "safeguarding"},
}


def _is_placeholder(value: object) -> bool:
    """True for a REPLACE: note with text after it, which the linter reads as unanswered."""
    return isinstance(value, str) and value.startswith(PLACEHOLDER) and value.strip() != PLACEHOLDER


def starter_problems(payload: Any, whitepaper_type: str) -> list[str]:
    """What keeps a starter from being the unanswered draft of its type.

    A top-level key beyond DRAFT_KEYS would reach the linter as metadata of the draft, and a text without the
    REPLACE: marker could pass a rule before anyone has written it.
    """
    if not isinstance(payload, dict):
        return ["must be a JSON object"]
    problems = []
    if set(payload) != DRAFT_KEYS:
        problems.append(f"top-level keys must be {', '.join(sorted(DRAFT_KEYS))}")
    if not _is_placeholder(payload.get("title")):
        problems.append(f"title must open with '{PLACEHOLDER}'")
    if payload.get("type") != whitepaper_type:
        problems.append(f"type must be '{whitepaper_type}'")
    sections = payload.get("sections")
    if not isinstance(sections, dict):
        return [*problems, "sections must be an object"]
    expected = SECTION_KEYS[whitepaper_type]
    if missing := sorted(expected - set(sections)):
        problems.append(f"missing section(s) {', '.join(missing)}")
    if unread := sorted(set(sections) - expected):
        problems.append(f"unread section(s) {', '.join(unread)}")
    if answered := sorted(key for key, text in sections.items() if not _is_placeholder(text)):
        problems.append(f"section(s) {', '.join(answered)} must open with '{PLACEHOLDER}'")
    return problems


def _read_draft(template: Path, path: str) -> Any:
    try:
        return json.loads((template / path).read_text(encoding="utf-8"))
    except ValueError as error:
        raise SystemExit(f"{path}: is no readable JSON: {error}") from None


def check_template(template: Path) -> None:
    """Exit with a message where the template at this path breaks its contract."""
    starters = {name: f"starters/{name}.json" for name in SECTION_KEYS}
    required = {
        "README.md",
        "LICENSE",
        "whitepaper.json",
        ".github/workflows/micar-lint.yml",
        *starters.values(),
    }
    missing = sorted(path for path in required if not (template / path).is_file())
    if missing:
        raise SystemExit(f"missing template files: {', '.join(missing)}")
    unknown = sorted(
        path.name
        for path in (template / "starters").iterdir()
        if f"starters/{path.name}" not in starters.values()
    )
    if unknown:
        raise SystemExit(f"unknown starter files: {', '.join(unknown)}")

    problems = [
        f"{path}: {problem}"
        for name, path in starters.items()
        for problem in starter_problems(_read_draft(template, path), name)
    ]
    if problems:
        raise SystemExit("\n".join(problems))

    payload = _read_draft(template, "whitepaper.json")
    whitepaper_type = payload.get("type") if isinstance(payload, dict) else None
    if not isinstance(whitepaper_type, str) or whitepaper_type not in SECTION_KEYS:
        raise SystemExit("whitepaper.json type must be art, emt or other")
    default = starters[whitepaper_type]
    if (template / "whitepaper.json").read_bytes() != (template / default).read_bytes():
        raise SystemExit(f"whitepaper.json must be a copy of {default}")

    workflow = (template / ".github/workflows/micar-lint.yml").read_text(encoding="utf-8")
    required_fragments = {
        "uses: sebastianfoerste/micar-whitepaper-linter@v1",
        "whitepaper: whitepaper.json",
        "strict: 'false'",
    }
    absent = sorted(fragment for fragment in required_fragments if fragment not in workflow)
    if absent:
        raise SystemExit(f"template workflow contract changed: {', '.join(absent)}")


def _committed_readmes() -> list[str]:
    """Every version of the canonical README in the commits the local history holds."""
    path = (TEMPLATE / "README.md").relative_to(ROOT).as_posix()

    def git(*arguments: str) -> subprocess.CompletedProcess[bytes]:
        return subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, check=False)

    log = git("log", "--full-history", "--format=%H", "HEAD", "--", path)
    if log.returncode:
        raise SystemExit(f"cannot read the git history: {log.stderr.decode('utf-8', 'replace').strip()}")
    versions = [git("show", f"{commit}:{path}") for commit in log.stdout.decode("ascii").split()]
    return [version.stdout.decode("utf-8") for version in versions if version.returncode == 0]


def check_released_readme(released: Path) -> None:
    """Compare the released README with the canonical one, and exit where it was changed elsewhere.

    The export carries the history of templates/whitepaper-starter/ alone, so a README that matches no
    committed version there holds a change that the next release would lose.
    """
    try:
        released_text = released.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise SystemExit(f"cannot read the released README: {error}") from None
    canonical = (TEMPLATE / "README.md").read_bytes().decode("utf-8")
    if released_text == canonical:
        print("the released README equals the canonical one")
        return
    print(
        "".join(
            difflib.unified_diff(
                released_text.splitlines(keepends=True),
                canonical.splitlines(keepends=True),
                "released README.md",
                "canonical README.md",
            )
        )
    )
    if released_text not in _committed_readmes():
        raise SystemExit(
            "the released README matches no committed version of templates/whitepaper-starter/README.md in "
            "the local history: copy the change made in the public repository here before the next release"
        )
    print("the released README is an earlier committed version; the next release brings the changes above")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the starter template.")
    parser.add_argument(
        "--released-readme",
        type=Path,
        metavar="PATH",
        help="a local copy of README.md from the main branch of the public template repository",
    )
    args = parser.parse_args(argv)
    check_template(TEMPLATE)
    print("whitepaper starter contract passed")
    if args.released_readme:
        check_released_readme(args.released_readme)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
