#!/usr/bin/env python3
"""Public web mention discovery via a local Unbrowse node.

Proprietary paid backlink databases have been removed. This script discovers
external pages and domains mentioning a target domain through live Google
search queries via Unbrowse (`"domain.com" -site:domain.com`).

Usage:
  backlinks.py mentions   --target example.com [--limit 20]
  backlinks.py refdomains --target example.com [--limit 20]
  backlinks.py compare    --targets domain1.com domain2.com

Output: JSON to stdout.
"""
from __future__ import annotations

import argparse
import sys

from unbrowse_client import (
    DEFAULT_LANGUAGE,
    DEFAULT_LOCATION,
    google_serp,
    normalize_domain,
    write_json,
)


def _fetch_mentions(target: str, limit: int, location: str, language: str) -> list[dict]:
    dom = normalize_domain(target)
    res = google_serp(f'"{dom}" -site:{dom}', location=location, language=language, depth=limit)
    return [
        item for item in (res.get("items") or [])
        if normalize_domain(item.get("domain") or item.get("url") or "") != dom
    ]


def cmd_mentions(args: argparse.Namespace) -> None:
    dom = normalize_domain(args.target)
    items = _fetch_mentions(dom, args.limit, args.location, args.language)
    write_json({
        "target": dom,
        "source": "unbrowse_public_web_mentions",
        "count": len(items),
        "items": items,
    }, args.out)


def cmd_refdomains(args: argparse.Namespace) -> None:
    dom = normalize_domain(args.target)
    items = _fetch_mentions(dom, args.limit, args.location, args.language)
    by_dom: dict[str, dict] = {}
    for item in items:
        d = normalize_domain(item.get("domain") or item.get("url") or "")
        if not d:
            continue
        rec = by_dom.setdefault(d, {"domain": d, "mentions": 0, "urls": []})
        rec["mentions"] += 1
        rec["urls"].append(item.get("url"))
    ranked = sorted(by_dom.values(), key=lambda x: (-x["mentions"], x["domain"]))
    write_json({
        "target": dom,
        "source": "unbrowse_public_web_mentions",
        "referring_domains_sampled": len(ranked),
        "items": ranked,
    }, args.out)


def cmd_compare(args: argparse.Namespace) -> None:
    rows = []
    for t in args.targets:
        dom = normalize_domain(t)
        items = _fetch_mentions(dom, args.limit, args.location, args.language)
        unique_doms = {normalize_domain(i.get("domain") or i.get("url") or "") for i in items if i.get("url")}
        rows.append({
            "target": dom,
            "mentions_sampled": len(items),
            "unique_domains_sampled": len(unique_doms),
            "sample": items[:5],
        })
    write_json({"source": "unbrowse_public_web_mentions", "comparison": rows}, args.out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unbrowse public web mention discovery.")
    parser.add_argument("--location", default=DEFAULT_LOCATION)
    parser.add_argument("--language", default=DEFAULT_LANGUAGE)
    parser.add_argument("--out", "-o", default="-")

    sub = parser.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("mentions", help="External pages mentioning target domain.")
    p1.add_argument("--target", required=True)
    p1.add_argument("--limit", type=int, default=20)
    p1.set_defaults(func=cmd_mentions)

    p2 = sub.add_parser("refdomains", help="Unique external domains mentioning target.")
    p2.add_argument("--target", required=True)
    p2.add_argument("--limit", type=int, default=20)
    p2.set_defaults(func=cmd_refdomains)

    p3 = sub.add_parser("compare", help="Compare public mention samples across targets.")
    p3.add_argument("--targets", nargs="+", required=True)
    p3.add_argument("--limit", type=int, default=20)
    p3.set_defaults(func=cmd_compare)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
