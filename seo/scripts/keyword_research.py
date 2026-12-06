#!/usr/bin/env python3
"""Keyword discovery via a local Unbrowse node (Google Autocomplete + SERP PAA).

Proprietary paid volume/CPC/KD APIs have been removed. Every suggestion and
question returned here comes directly from live Google routes through Unbrowse.

Usage:
  keyword_research.py suggestions "<seed keyword>" [--limit 50]
  keyword_research.py related "<seed keyword>" [--limit 50]
  keyword_research.py expand "<seed keyword>" [--prefixes a b c] [--limit 100]
  keyword_research.py serp-signals kw1 kw2 ...

Output: JSON to stdout.
"""
from __future__ import annotations

import argparse
import sys

from unbrowse_client import (
    DEFAULT_LANGUAGE,
    DEFAULT_LOCATION,
    google_autocomplete,
    google_serp,
    write_json,
)

QUESTION_MODIFIERS = ("what", "how", "why", "best", "vs")


def cmd_suggestions(args: argparse.Namespace) -> None:
    suggestions = google_autocomplete(
        args.keyword,
        location=args.location,
        language=args.language,
    )
    items = [{"keyword": s, "source": "google_autocomplete"} for s in suggestions[:args.limit]]
    write_json({
        "seed": args.keyword,
        "location": args.location,
        "language": args.language,
        "source": "unbrowse",
        "items": items,
    }, args.out)


def cmd_related(args: argparse.Namespace) -> None:
    seen: set[str] = set()
    items: list[dict[str, str]] = []

    for s in google_autocomplete(args.keyword, location=args.location, language=args.language):
        k = s.lower()
        if k not in seen:
            seen.add(k)
            items.append({"keyword": s, "source": "google_autocomplete"})

    serp = google_serp(args.keyword, location=args.location, language=args.language, depth=10)
    for q in serp.get("people_also_ask") or []:
        k = q.lower()
        if k not in seen:
            seen.add(k)
            items.append({"keyword": q, "source": "people_also_ask"})

    if args.depth >= 1 and len(items) < args.limit:
        for mod in QUESTION_MODIFIERS:
            if len(items) >= args.limit:
                break
            for s in google_autocomplete(f"{mod} {args.keyword}", location=args.location, language=args.language):
                k = s.lower()
                if k not in seen:
                    seen.add(k)
                    items.append({"keyword": s, "source": f"autocomplete:{mod}"})

    write_json({
        "seed": args.keyword,
        "location": args.location,
        "language": args.language,
        "source": "unbrowse",
        "items": items[:args.limit],
    }, args.out)


def cmd_expand(args: argparse.Namespace) -> None:
    prefixes = args.prefixes or list("abcdefghijklmnopqrstuvwxyz")[:10]
    seen: set[str] = set()
    items: list[dict[str, str]] = []
    for p in prefixes:
        if len(items) >= args.limit:
            break
        for s in google_autocomplete(f"{args.keyword} {p}", location=args.location, language=args.language):
            k = s.lower()
            if k not in seen:
                seen.add(k)
                items.append({"keyword": s, "prefix": p, "source": "google_autocomplete"})
    write_json({
        "seed": args.keyword,
        "source": "unbrowse",
        "items": items[:args.limit],
    }, args.out)


def cmd_serp_signals(args: argparse.Namespace) -> None:
    """Inspect live SERP landscape (top domains, AI Overview presence, PAA count) per keyword."""
    rows = []
    for kw in args.keywords:
        serp = google_serp(kw, location=args.location, language=args.language, depth=10)
        organic = serp.get("items") or []
        rows.append({
            "keyword": kw,
            "organic_count": len(organic),
            "has_ai_overview": bool(serp.get("ai_overview")),
            "paa_count": len(serp.get("people_also_ask") or []),
            "top_domains": [o.get("domain") for o in organic[:5]],
        })
    write_json({"source": "unbrowse", "items": rows}, args.out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unbrowse keyword discovery (autocomplete + SERP signals).")
    parser.add_argument("--location", default=DEFAULT_LOCATION)
    parser.add_argument("--language", default=DEFAULT_LANGUAGE)
    parser.add_argument("--out", "-o", default="-", help="Output file (default stdout).")

    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sugg = sub.add_parser("suggestions", help="Autocomplete suggestions for a seed keyword.")
    p_sugg.add_argument("keyword")
    p_sugg.add_argument("--limit", type=int, default=50)
    p_sugg.set_defaults(func=cmd_suggestions)

    p_rel = sub.add_parser("related", help="Autocomplete + People Also Ask + question modifiers.")
    p_rel.add_argument("keyword")
    p_rel.add_argument("--depth", type=int, default=1, choices=[0, 1, 2])
    p_rel.add_argument("--limit", type=int, default=50)
    p_rel.set_defaults(func=cmd_related)

    p_exp = sub.add_parser("expand", help="Alphabet-soup autocomplete expansion.")
    p_exp.add_argument("keyword")
    p_exp.add_argument("--prefixes", nargs="*")
    p_exp.add_argument("--limit", type=int, default=100)
    p_exp.set_defaults(func=cmd_expand)

    p_sig = sub.add_parser("serp-signals", help="Live SERP landscape signals for keywords.")
    p_sig.add_argument("keywords", nargs="+")
    p_sig.set_defaults(func=cmd_serp_signals)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
