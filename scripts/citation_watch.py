"""Scheduled monitor for EU primary-source law and ESMA MiCA taxonomy updates.

Outside the CLI/playground checking path. Polls Publications Office Cellar for amendments, corrigenda,
proposed amendments and consolidated texts of the acts in `micar_linter.citations.ACT_URLS`, plus
ESMA's MiCA taxonomy pages for new taxonomy packages, formula workbooks or reporting manuals.

Exit codes:
  0  - live sources match the committed baseline
  10 - regulatory or taxonomy drift detected against the baseline
  1  - network or parse error
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urldefrag, urljoin

DEFAULT_BASELINE = Path(__file__).resolve().with_name("citation_watch_baseline.json")
_CELEX_URI_PREFIX = "http://publications.europa.eu/resource/celex/"
_BRANCH_TAGS = {
    "amended_by": "RESOURCE_LEGAL_AMENDED_BY_RESOURCE_LEGAL",
    "corrected_by": "RESOURCE_LEGAL_CORRECTED_BY_RESOURCE_LEGAL",
    "proposed_amendments": "RESOURCE_LEGAL_AMENDMENT_PROPOSED_BY_RESOURCE_LEGAL",
    "consolidated": "RESOURCE_LEGAL_CONSOLIDATED_BY_ACT_CONSOLIDATED",
}
_ESMA_LINK_PATTERN = re.compile(
    r"(?:mica[_-]?taxonomy|reporting[_-]?manual|taxonomy[_-]?202[5-9])",
    re.IGNORECASE,
)


class _HrefParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        for name, value in attrs:
            if name.lower() == "href" and value:
                self.hrefs.append(value.strip())


def parse_cellar_branch(xml_bytes: bytes, celex: str) -> dict[str, list[str]]:
    """Extract direct `<WORK>` amendment, corrigendum, proposal and consolidation IDs for `celex`.

    Inspects ONLY direct children of `<WORK>` (and `<INVERSE>` if present) so nested `<EMBEDDED_NOTICE>`
    metadata for unrelated acts is never mixed in.
    """
    root = ET.fromstring(xml_bytes)
    collected: dict[str, set[str]] = {field: set() for field in _BRANCH_TAGS}
    consolidated_prefix = f"0{celex[1:]}-"

    relations = [*root.findall("./WORK/*"), *root.findall("./INVERSE/*")]
    for relation in relations:
        local = relation.tag.split("}")[-1]
        for field, want in _BRANCH_TAGS.items():
            if local != want:
                continue
            for val in relation.findall("./SAMEAS/URI/VALUE"):
                text = (val.text or "").strip()
                if not text.startswith(_CELEX_URI_PREFIX):
                    continue
                ident = unquote(text[len(_CELEX_URI_PREFIX) :])
                if "." in ident:
                    continue
                if field == "consolidated" and not ident.startswith(consolidated_prefix):
                    continue
                collected[field].add(ident)

    return {field: sorted(values) for field, values in collected.items()}


def parse_esma_links(html_text: str, page_url: str) -> list[str]:
    """Extract and normalize MiCA taxonomy/manual links from an ESMA HTML page."""
    parser = _HrefParser()
    parser.feed(html_text)
    found: set[str] = set()
    for href in parser.hrefs:
        absolute, _fragment = urldefrag(urljoin(page_url, href))
        if _ESMA_LINK_PATTERN.search(absolute):
            found.add(absolute)
    return sorted(found)


def fetch_cellar_branch(celex: str, *, timeout: int = 25) -> bytes:
    """Fetch Cellar `notice=branch` XML for `celex` (`Accept-Language: en` prevents HTTP 400)."""
    req = urllib.request.Request(
        f"https://publications.europa.eu/resource/celex/{celex}",
        headers={
            "Accept": "application/xml;notice=branch",
            "Accept-Language": "en",
            "User-Agent": "micar-whitepaper-linter-citation-watch/1.0",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def fetch_esma_page(url: str, *, timeout: int = 25) -> str:
    """Fetch an ESMA web page as decoded UTF-8 HTML."""
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "micar-whitepaper-linter-citation-watch/1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", "ignore")


def compare_snapshots(baseline: dict[str, Any], current: dict[str, Any]) -> list[dict[str, Any]]:
    """Compare live Cellar/ESMA state against the baseline, returning structured diff records."""
    diffs: list[dict[str, Any]] = []

    base_cellar = baseline.get("cellar", {})
    curr_cellar = current.get("cellar", {})
    for celex in sorted(set(base_cellar) | set(curr_cellar)):
        b_fields = base_cellar.get(celex, {})
        c_fields = curr_cellar.get(celex, {})
        for field in _BRANCH_TAGS:
            b_set = set(b_fields.get(field, []))
            c_set = set(c_fields.get(field, []))
            added = sorted(c_set - b_set)
            removed = sorted(b_set - c_set)
            if added or removed:
                diffs.append(
                    {
                        "source": "cellar",
                        "target": celex,
                        "field": field,
                        "added": added,
                        "removed": removed,
                    }
                )

    base_esma = baseline.get("esma", {})
    curr_esma = current.get("esma", {})
    for url in sorted(set(base_esma) | set(curr_esma)):
        b_set = set(base_esma.get(url, []))
        c_set = set(curr_esma.get(url, []))
        added = sorted(c_set - b_set)
        removed = sorted(b_set - c_set)
        if added or removed:
            diffs.append(
                {
                    "source": "esma",
                    "target": url,
                    "field": "links",
                    "added": added,
                    "removed": removed,
                }
            )
    return diffs


def render_markdown_report(diffs: list[dict[str, Any]], baseline_date: str) -> str:
    """Render a Markdown status report for CI job summaries or GitHub issue bodies."""
    if not diffs:
        return (
            f"## Citation & Taxonomy Watch\n\n"
            f"No changes detected against baseline verified on `{baseline_date}`.\n"
        )
    lines = [
        "## Citation & Taxonomy Watch: Drift Detected",
        "",
        f"Live EU Cellar or ESMA sources changed compared with baseline verified on `{baseline_date}`.",
        "",
        "| Source | Target | Field | Added | Removed |",
        "|---|---|---|---|---|",
    ]
    for diff in diffs:
        added = ", ".join(f"`{v}`" for v in diff["added"]) or "none"
        removed = ", ".join(f"`{v}`" for v in diff["removed"]) or "none"
        lines.append(f"| {diff['source']} | `{diff['target']}` | `{diff['field']}` | {added} | {removed} |")
    lines.append("")
    lines.append("Review primary Official Journal / ESMA sources before updating rules or citations.")
    return "\n".join(lines) + "\n"


def build_live_snapshot(baseline: dict[str, Any]) -> dict[str, Any]:
    """Fetch current Cellar and ESMA snapshots for all targets configured in `baseline`."""
    cellar: dict[str, dict[str, list[str]]] = {}
    for celex in sorted(baseline.get("cellar", {})):
        xml_bytes = fetch_cellar_branch(celex)
        cellar[celex] = parse_cellar_branch(xml_bytes, celex)

    esma: dict[str, list[str]] = {}
    for url in sorted(baseline.get("esma", {})):
        html_text = fetch_esma_page(url)
        esma[url] = parse_esma_links(html_text, url)

    return {"cellar": cellar, "esma": esma}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check EU Cellar & ESMA sources against citation baseline.")
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--markdown-out", type=Path)
    args = parser.parse_args(argv)

    try:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        current = build_live_snapshot(baseline)
    except Exception as exc:
        print(f"error: citation watch failed: {exc}", file=sys.stderr)
        return 1

    diffs = compare_snapshots(baseline, current)
    markdown = render_markdown_report(diffs, str(baseline.get("verified_on", "unknown")))
    if args.markdown_out:
        args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
        args.markdown_out.write_text(markdown, encoding="utf-8")
    print(markdown, end="")
    return 10 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
