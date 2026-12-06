#!/usr/bin/env python3
"""Technical SEO audit via a local Unbrowse node.

Usage:
  on_page_audit.py page --url https://example.com/path
  on_page_audit.py site --target example.com --max-crawl-pages 10

Output: JSON to stdout.
"""
from __future__ import annotations

import argparse
import collections
import sys

from unbrowse_client import (
    UnbrowseSEOError,
    fetch_page,
    normalize_domain,
    write_json,
)


def cmd_page(args: argparse.Namespace) -> None:
    report = fetch_page(args.url)
    write_json(report, args.out)


def cmd_site(args: argparse.Namespace) -> None:
    """BFS crawl internal links of a domain through Unbrowse up to --max-crawl-pages."""
    target = normalize_domain(args.target)
    start_url = f"https://{target}/"
    queue: collections.deque[str] = collections.deque([start_url])
    visited: set[str] = set()
    pages: list[dict] = []
    errors: list[dict] = []

    while queue and len(pages) < args.max_crawl_pages:
        url = queue.popleft()
        norm = url.split("#", 1)[0].rstrip("/")
        if norm in visited:
            continue
        visited.add(norm)
        try:
            page = fetch_page(url)
            pages.append({
                "url": page["url"],
                "title": page["title"],
                "word_count": page["word_count"],
                "internal_links_count": page["internal_links_count"],
                "external_links_count": page["external_links_count"],
                "checks": page["checks"],
                "how": page["how"],
                "ms": page["ms"],
            })
            for lk in page.get("internal_links") or []:
                nxt = lk.get("url", "").split("#", 1)[0]
                if nxt.startswith(("http://", "https://")) and normalize_domain(nxt) == target:
                    if nxt.rstrip("/") not in visited:
                        queue.append(nxt)
        except UnbrowseSEOError as exc:
            errors.append({"url": url, "error": str(exc)})

    issue_counts: dict[str, int] = {}
    for p in pages:
        for k, v in (p.get("checks") or {}).items():
            is_issue = (v is False) if k == "is_https" else (v is True)
            if is_issue:
                issue_counts[k] = issue_counts.get(k, 0) + 1

    write_json({
        "target": target,
        "source": "unbrowse",
        "pages_crawled": len(pages),
        "errors_count": len(errors),
        "issue_counts": issue_counts,
        "pages": pages,
        "errors": errors,
    }, args.out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unbrowse on-page technical SEO audit.")
    parser.add_argument("--out", "-o", default="-")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_page = sub.add_parser("page", help="Single-page rendered audit.")
    p_page.add_argument("--url", required=True)
    p_page.set_defaults(func=cmd_page)

    p_site = sub.add_parser("site", help="Multi-page internal-link crawl.")
    p_site.add_argument("--target", required=True)
    p_site.add_argument("--max-crawl-pages", type=int, default=10)
    p_site.set_defaults(func=cmd_site)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
