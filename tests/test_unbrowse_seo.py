#!/usr/bin/env python3
"""Unit tests for Unbrowse-backed dataforseo-claude scripts (offline, no network)."""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

SCRIPTS = str(Path(__file__).resolve().parent.parent / "seo" / "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import unbrowse_client as uc  # noqa: E402
import prospect_finder as pf  # noqa: E402


class TestUnbrowseClient(unittest.TestCase):
    def test_normalize_domain(self):
        self.assertEqual(uc.normalize_domain("https://www.Example.COM/foo?bar=1"), "example.com")
        self.assertEqual(uc.normalize_domain("http://sub.example.org/"), "sub.example.org")

    def test_location_to_gl(self):
        self.assertEqual(uc.location_to_gl("United States"), "us")
        self.assertEqual(uc.location_to_gl("Singapore"), "sg")
        self.assertEqual(uc.location_to_gl("GB"), "gb")

    def test_extract_organic_from_dom_goto_links(self):
        data = {
            "title": "rust - Google Search",
            "links": [
                {
                    "text": "Rust Programming Language Rust Programming Language https://www.rust-lang.org › en-US",
                    "url": "https://www.google.com/goto?url=CAES123",
                },
                {"text": "Read more", "url": "https://www.google.com/goto?url=CAES456"},
                {"text": "More results from rust-lang.org »", "url": "https://www.google.com/search?q=rust+site:rust-lang.org"},
                {
                    "text": "The Rust Programming Language Reddit · r/rust 434K+ followers",
                    "url": "https://www.google.com/goto?url=CAES789",
                },
            ],
        }
        rows = uc.extract_organic_results(data)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["url"], "https://www.rust-lang.org/en-US")
        self.assertEqual(rows[0]["title"], "Rust Programming Language")
        self.assertEqual(rows[0]["domain"], "rust-lang.org")
        self.assertEqual(rows[1]["url"], "https://www.reddit.com/r/rust")

    def test_extract_serp_features(self):
        aio, paa = uc.extract_serp_features({
            "text": "Search Results\nAI Overview\nRust is memory safe.\nPeople also ask\nWhy is Rust fast?\nIs Rust hard to learn?\nNot a question\n"
        })
        self.assertIn("Rust is memory safe", aio or "")
        self.assertEqual(paa, ["Why is Rust fast?", "Is Rust hard to learn?"])

    def test_closeability_score(self):
        s = pf.compute_closeability({"position": 14, "technical_issues": ["Missing page title", "Missing meta description"]})
        self.assertEqual(s, 65.0)


if __name__ == "__main__":
    unittest.main()
