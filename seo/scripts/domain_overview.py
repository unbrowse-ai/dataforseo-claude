#!/usr/bin/env python3
"""Domain-level competitive intelligence via a local Unbrowse node.

Uses live Google `site:` queries, homepage topic discovery, and keyword SERP
overlap rather than proprietary paid SEO databases.

Usage:
  domain_overview.py overview      --target example.com
  domain_overview.py indexed       --target example.com [--limit 20]
  domain_overview.py competitors   --target example.com [--limit 20]
  domain_overview.py compare       --you you.com --competitor them.com --keywords kw1 kw2 ...

Output: JSON to stdout.
"""
from __future__ import annotations

import argparse
import sys

from unbrowse_client import (
    DEFAULT_LANGUAGE,
    DEFAULT_LOCATION,
    fetch_page,
    google_serp,
    normalize_domain,
    write_json,
)


def cmd_overview(args: argparse.Namespace) -> None:
    target = normalize_domain(args.target)
    page = fetch_page(f"https://{target}/")
    indexed = google_serp(f"site:{target}", location=args.location, language=args.language, depth=10)
    mentions = google_serp(f'"{target}" -site:{target}', location=args.location, language=args.language, depth=10)
    write_json({
        "target": target,
        "source": "unbrowse",
        "homepage": {
            "title": page["title"],
            "meta_description": page["meta_description"],
            "word_count": page["word_count"],
            "internal_links_count": page["internal_links_count"],
            "external_links_count": page["external_links_count"],
            "checks": page["checks"],
        },
        "indexed_sample_count": len(indexed.get("items") or []),
        "indexed_sample": (indexed.get("items") or [])[:10],
        "public_mentions_sample_count": len(mentions.get("items") or []),
        "public_mentions_sample": (mentions.get("items") or [])[:10],
    }, args.out)


def cmd_indexed(args: argparse.Namespace) -> None:
    target = normalize_domain(args.target)
    res = google_serp(f"site:{target}", location=args.location, language=args.language, depth=args.limit)
    write_json({
        "target": target,
        "source": "unbrowse",
        "count": len(res.get("items") or []),
        "items": res.get("items") or [],
    }, args.out)


def cmd_competitors(args: argparse.Namespace) -> None:
    target = normalize_domain(args.target)
    queries = [f"{target} alternatives"]
    try:
        home = fetch_page(f"https://{target}/")
        if home.get("title"):
            queries.append(home["title"][:80])
    except Exception:
        pass
    counts: dict[str, dict] = {}
    for q in queries:
        res = google_serp(q, location=args.location, language=args.language, depth=20)
        for item in res.get("items") or []:
            dom = normalize_domain(item.get("domain") or item.get("url") or "")
            if not dom or dom == target or dom.endswith(f".{target}"):
                continue
            rec = counts.setdefault(dom, {"domain": dom, "appearances": 0, "sample_urls": []})
            rec["appearances"] += 1
            if len(rec["sample_urls"]) < 3:
                rec["sample_urls"].append(item.get("url"))
    ranked = sorted(counts.values(), key=lambda x: (-x["appearances"], x["domain"]))[:args.limit]
    write_json({
        "target": target,
        "source": "unbrowse",
        "queries_used": queries,
        "items": ranked,
    }, args.out)


def cmd_compare(args: argparse.Namespace) -> None:
    you = normalize_domain(args.you)
    comp = normalize_domain(args.competitor)
    rows = []
    for kw in args.keywords:
        res = google_serp(kw, location=args.location, language=args.language, depth=20)
        you_pos = None
        comp_pos = None
        for item in res.get("items") or []:
            dom = normalize_domain(item.get("domain") or item.get("url") or "")
            if you_pos is None and (dom == you or dom.endswith(f".{you}")):
                you_pos = item.get("rank_absolute")
            if comp_pos is None and (dom == comp or dom.endswith(f".{comp}")):
                comp_pos = item.get("rank_absolute")
        rows.append({"keyword": kw, "you_position": you_pos, "competitor_position": comp_pos})
    shared = [r for r in rows if r["you_position"] and r["competitor_position"]]
    gaps = [r for r in rows if r["competitor_position"] and not r["you_position"]]
    write_json({
        "you": you,
        "competitor": comp,
        "source": "unbrowse",
        "shared": shared,
        "gaps": gaps,
        "all_keywords": rows,
    }, args.out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unbrowse domain intelligence.")
    parser.add_argument("--location", default=DEFAULT_LOCATION)
    parser.add_argument("--language", default=DEFAULT_LANGUAGE)
    parser.add_argument("--out", "-o", default="-")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p1 = sub.add_parser("overview"); p1.add_argument("--target", required=True); p1.set_defaults(func=cmd_overview)
    p2 = sub.add_parser("indexed"); p2.add_argument("--target", required=True)
    p2.add_argument("--limit", type=int, default=20); p2.set_defaults(func=cmd_indexed)
    p3 = sub.add_parser("competitors"); p3.add_argument("--target", required=True)
    p3.add_argument("--limit", type=int, default=20); p3.set_defaults(func=cmd_competitors)
    p4 = sub.add_parser("compare")
    p4.add_argument("--you", required=True)
    p4.add_argument("--competitor", required=True)
    p4.add_argument("--keywords", nargs="+", required=True)
    p4.set_defaults(func=cmd_compare)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
