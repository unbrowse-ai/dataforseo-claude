#!/usr/bin/env python3
"""Find local-business SEO prospects via a local Unbrowse node.

Pipeline:
  1. Unbrowse Google SERP search for "<niche> <city>"
  2. Filter out aggregators/directories
  3. Audit each candidate homepage via Unbrowse (`fetch_page`)
  4. Score closeability from real SERP position + real on-page issues

Usage:
  prospect_finder.py find --niche "plumbers" --city "San Francisco CA" [--limit 10]
"""
from __future__ import annotations

import argparse
import sys
from typing import Any

from unbrowse_client import (
    DEFAULT_LANGUAGE,
    DEFAULT_LOCATION,
    UnbrowseSEOError,
    fetch_page,
    google_serp,
    normalize_domain,
    write_json,
)

AGGREGATOR_DOMAINS = {
    "yelp.com", "yellowpages.com", "bbb.org", "angi.com", "homeadvisor.com",
    "thumbtack.com", "houzz.com", "nextdoor.com", "facebook.com",
    "linkedin.com", "youtube.com", "instagram.com", "tiktok.com", "x.com",
    "twitter.com", "google.com", "maps.google.com", "bing.com",
    "mapquest.com", "foursquare.com", "citysearch.com", "merchantcircle.com",
    "expertise.com", "threebestrated.com", "bestcompany.com", "yp.com",
    "superpages.com", "manta.com", "porch.com", "trustpilot.com",
    "consumeraffairs.com", "indeed.com", "glassdoor.com", "wikipedia.org",
    "reddit.com", "quora.com", "medium.com",
}

ISSUE_LABELS = {
    "no_title": "Missing page title",
    "title_too_long": "Title tag exceeds 60 characters",
    "title_too_short": "Title tag shorter than 20 characters",
    "no_description": "Missing meta description",
    "thin_content": "Thin homepage content (<300 words)",
    "no_internal_links": "No internal links detected",
    "is_https": "Site not served over HTTPS",
}


def serp_candidates(niche: str, city: str, location: str, language: str, depth: int) -> list[dict[str, Any]]:
    res = google_serp(f"{niche} {city}", location=location, language=language, depth=depth)
    seen: set[str] = set()
    candidates: list[dict[str, Any]] = []
    for item in res.get("items") or []:
        dom = normalize_domain(item.get("domain") or item.get("url") or "")
        if not dom or dom in AGGREGATOR_DOMAINS or dom in seen:
            continue
        seen.add(dom)
        candidates.append({
            "domain": dom,
            "position": item.get("rank_absolute"),
            "url": item.get("url"),
            "title": item.get("title"),
            "description": item.get("description"),
        })
    return candidates


def enrich_domain(domain: str) -> dict[str, Any]:
    out: dict[str, Any] = {"homepage": None, "technical_issues": [], "errors": []}
    try:
        page = fetch_page(f"https://{domain}/")
        out["homepage"] = {
            "title": page["title"],
            "word_count": page["word_count"],
            "internal_links_count": page["internal_links_count"],
        }
        checks = page.get("checks") or {}
        issues = []
        for k, label in ISSUE_LABELS.items():
            val = checks.get(k)
            if (k == "is_https" and val is False) or (k != "is_https" and val is True):
                issues.append(label)
        out["technical_issues"] = issues
    except UnbrowseSEOError as exc:
        out["errors"].append(f"on_page: {exc}")
    return out


def compute_closeability(prospect: dict[str, Any]) -> float:
    pos = prospect.get("position") or 50
    if 11 <= pos <= 30:
        pos_score = 45.0
    elif 4 <= pos <= 10:
        pos_score = 30.0
    elif 31 <= pos <= 60:
        pos_score = 20.0
    else:
        pos_score = 10.0
    issues_score = min(len(prospect.get("technical_issues") or []) * 10.0, 55.0)
    return min(round(pos_score + issues_score, 1), 100.0)


def cmd_find(args: argparse.Namespace) -> None:
    candidates = serp_candidates(args.niche, args.city, args.location, args.language, args.depth)[:args.limit]
    for c in candidates:
        c.update(enrich_domain(c["domain"]))
        c["closeability_score"] = compute_closeability(c)
    candidates.sort(key=lambda c: c["closeability_score"], reverse=True)
    write_json({
        "niche": args.niche,
        "city": args.city,
        "location": args.location,
        "source": "unbrowse",
        "candidates_checked": len(candidates),
        "prospects": candidates,
    }, args.out)


def main() -> None:
    parser = argparse.ArgumentParser(description="Unbrowse local-business SEO prospect finder.")
    parser.add_argument("--location", default=DEFAULT_LOCATION)
    parser.add_argument("--language", default=DEFAULT_LANGUAGE)
    parser.add_argument("--out", "-o", default="-")

    sub = parser.add_subparsers(dest="cmd", required=True)
    p_find = sub.add_parser("find", help="Find local-business SEO prospects.")
    p_find.add_argument("--niche", required=True)
    p_find.add_argument("--city", required=True)
    p_find.add_argument("--limit", type=int, default=10)
    p_find.add_argument("--depth", type=int, default=20)
    p_find.set_defaults(func=cmd_find)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    sys.exit(main() or 0)
