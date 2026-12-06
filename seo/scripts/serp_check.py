#!/usr/bin/env python3
"""SERP rank checks via a local Unbrowse node.

Usage:
  serp_check.py rank --domain example.com --keywords kw1 kw2 ...
  serp_check.py serp --keyword "best running shoes" [--depth 10]
  serp_check.py featured --keyword "what is geo"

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


def cmd_serp(args: argparse.Namespace) -> None:
    res = google_serp(
        args.keyword,
        location=args.location,
        language=args.language,
        depth=args.depth,
    )
    write_json(res, args.out)


def cmd_rank(args: argparse.Namespace) -> None:
    domain = normalize_domain(args.domain)
    rankings = []
    for kw in args.keywords:
        res = google_serp(
            kw,
            location=args.location,
            language=args.language,
            depth=args.depth,
        )
        position = None
        url_found = None
        title_found = None
        for item in res.get("items") or []:
            item_domain = normalize_domain(item.get("domain") or item.get("url") or "")
            if item_domain == domain or item_domain.endswith(f".{domain}"):
                position = item.get("rank_absolute")
                url_found = item.get("url")
                title_found = item.get("title")
                break
        rankings.append({
            "keyword": kw,
            "position": position,
            "url": url_found,
            "title": title_found,
            "how": res.get("how"),
        })
    write_json({"domain": domain, "source": "unbrowse", "rankings": rankings}, args.out)


def cmd_featured(args: argparse.Namespace) -> None:
    res = google_serp(
        args.keyword,
        location=args.location,
        language=args.language,
        depth=args.depth,
    )
    types_present = ["organic"] if res.get("items") else []
    features: dict[str, object] = {}
    if res.get("ai_overview"):
        types_present.append("ai_overview")
        features["ai_overview"] = res["ai_overview"]
    if res.get("people_also_ask"):
        types_present.append("people_also_ask")
        features["people_also_ask"] = res["people_also_ask"]
    write_json({
        "keyword": args.keyword,
        "source": "unbrowse",
        "how": res.get("how"),
        "item_types_present": types_present,
        "features": features,
        "top_organic": (res.get("items") or [])[:5],
    }, args.out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unbrowse Google SERP checks.")
    parser.add_argument("--location", default=DEFAULT_LOCATION)
    parser.add_argument("--language", default=DEFAULT_LANGUAGE)
    parser.add_argument("--device", default="desktop", choices=["desktop", "mobile"])
    parser.add_argument("--depth", type=int, default=10)
    parser.add_argument("--out", "-o", default="-")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_serp = sub.add_parser("serp", help="Organic SERP for a keyword.")
    p_serp.add_argument("--keyword", required=True)
    p_serp.set_defaults(func=cmd_serp)

    p_rank = sub.add_parser("rank", help="Rank check for a domain across keywords.")
    p_rank.add_argument("--domain", required=True)
    p_rank.add_argument("--keywords", nargs="+", required=True)
    p_rank.set_defaults(func=cmd_rank)

    p_feat = sub.add_parser("featured", help="SERP feature breakdown (AI Overview, PAA).")
    p_feat.add_argument("--keyword", required=True)
    p_feat.set_defaults(func=cmd_featured)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
