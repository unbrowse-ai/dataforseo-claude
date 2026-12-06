#!/usr/bin/env python3
"""Unbrowse client helper for SEO scripts (replaces DataForSEO completely).

Uses the vendored official zero-dependency Unbrowse Python SDK (`./unbrowse`)
against a local Unbrowse node (`UNBROWSE_NODE` / `UNBROWSE_URL`, default
`http://127.0.0.1:7788`) with mutual proof (`/v1/node/proof`), HMAC-SHA256
request signing (`unbrowse/request/v2`), and reply verification
(`unbrowse/reply/v1`).
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import urllib.parse
from pathlib import Path
from typing import Any

# Ensure vendored official `unbrowse` package next to this file is importable.
_HERE = str(Path(__file__).resolve().parent)
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from unbrowse import Unbrowse, UnbrowseError  # noqa: E402

DEFAULT_NODE_URL = "http://127.0.0.1:7788"
DEFAULT_TIMEOUT = 180
DEFAULT_LOCATION = "United States"
DEFAULT_LANGUAGE = "en"

GOOGLE_ORGANIC_GOAL = (
    "Google organic search results for a keyword "
    "(titles, urls, snippets, people also ask)"
)
GOOGLE_AUTOCOMPLETE_GOAL = "Google search autocomplete suggestions for a keyword"
PAGE_CONTENT_GOAL = "Read page title, text content, headings, and links"

LOCATION_TO_GL = {
    "united states": "us",
    "us": "us",
    "usa": "us",
    "united kingdom": "gb",
    "uk": "gb",
    "gb": "gb",
    "canada": "ca",
    "ca": "ca",
    "australia": "au",
    "au": "au",
    "singapore": "sg",
    "sg": "sg",
    "germany": "de",
    "de": "de",
    "france": "fr",
    "fr": "fr",
    "india": "in",
    "in": "in",
    "japan": "jp",
    "jp": "jp",
    "brazil": "br",
    "br": "br",
    "spain": "es",
    "es": "es",
    "italy": "it",
    "it": "it",
    "netherlands": "nl",
    "nl": "nl",
}

_PREFERRED_KEYS = (
    "organic_results",
    "organic",
    "organicResults",
    "search_results",
    "results",
    "items",
    "links",
)
_SKIP_KEYS = {
    "people_also_ask",
    "peopleAlsoAsk",
    "related_questions",
    "relatedQuestions",
    "paa",
    "ads",
    "ad_results",
    "paid_results",
    "knowledge_graph",
    "state",
}
_NOISE_TEXT = re.compile(
    r"^(read more|privacy policy|terms|about|settings|help|feedback|sign in|"
    r"more results from |next|previous|images|videos|news|shopping|maps|books|flights|finance)$",
    re.IGNORECASE,
)
_CRUMB_RE = re.compile(r"(https?://[^\s›]+(?:\s*›\s*[^\s›]+)*)", re.IGNORECASE)
_REDDIT_CARD_RE = re.compile(r"^(.*?)\s+Reddit\s*·\s*(r/[A-Za-z0-9_]+)", re.IGNORECASE)


class UnbrowseSEOError(RuntimeError):
    """Raised when the local Unbrowse node cannot satisfy a request."""


def _candidate_env_files() -> list[Path]:
    paths = [
        Path.home() / ".claude" / "skills" / "seo" / ".env",
        Path(__file__).resolve().parent.parent / ".env",
        Path(__file__).resolve().parent.parent.parent / ".env",
    ]
    return [p for p in paths if p.is_file()]


def _load_env_file(path: Path) -> None:
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_env() -> None:
    for p in _candidate_env_files():
        _load_env_file(p)


def get_node_url() -> str:
    load_env()
    raw = (
        os.environ.get("UNBROWSE_NODE")
        or os.environ.get("UNBROWSE_URL")
        or DEFAULT_NODE_URL
    ).strip()
    parsed = urllib.parse.urlparse(raw)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise UnbrowseSEOError(f"Invalid UNBROWSE_NODE URL: {raw!r}")
    return f"{parsed.scheme}://{parsed.netloc}"


def get_agent_token() -> str:
    load_env()
    tok = (os.environ.get("UNBROWSE_AGENT_TOKEN") or "").strip()
    if tok and tok != "your_agent_token_here":
        return tok
    for binary in ("unbrowse-node", "unbrowse"):
        exe = shutil.which(binary)
        if not exe:
            continue
        try:
            proc = subprocess.run(
                [exe, "agent", "token"],
                text=True,
                capture_output=True,
                timeout=5,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.strip().splitlines()[-1].strip()
        except Exception:
            pass
    return ""


def get_client(timeout: int = DEFAULT_TIMEOUT) -> Unbrowse:
    base_url = get_node_url()
    token = get_agent_token() or None
    return Unbrowse(token=token, base_url=base_url, timeout=float(timeout))


def location_to_gl(location: str) -> str:
    key = (location or DEFAULT_LOCATION).strip().lower()
    if key in LOCATION_TO_GL:
        return LOCATION_TO_GL[key]
    if len(key) == 2 and key.isalpha():
        return key
    return "us"


def normalize_domain(value: str) -> str:
    value = (value or "").strip()
    for prefix in ("https://", "http://"):
        if value.lower().startswith(prefix):
            value = value[len(prefix):]
    value = value.split("/", 1)[0].split("?", 1)[0].split("#", 1)[0]
    if value.lower().startswith("www."):
        value = value[4:]
    return value.lower().rstrip(".")


def _is_google_host(hostname: str) -> bool:
    h = (hostname or "").lower()
    return h == "google.com" or h.endswith(".google.com")


def _clean_url(raw: str) -> str:
    try:
        u = urllib.parse.urlparse(raw)
        if _is_google_host(u.hostname or "") and u.path == "/url":
            qs = urllib.parse.parse_qs(u.query)
            target = (qs.get("q") or qs.get("url") or [""])[0]
            if target.startswith(("http://", "https://")):
                return target
    except Exception:
        pass
    return raw


def _is_google_redirect(raw: str) -> bool:
    try:
        u = urllib.parse.urlparse(raw)
        return _is_google_host(u.hostname or "") and u.path in ("/goto", "/url")
    except Exception:
        return False


def _is_internal_google(raw: str) -> bool:
    try:
        u = urllib.parse.urlparse(raw)
        return _is_google_host(u.hostname or "") and u.path not in ("/goto", "/url")
    except Exception:
        return False


def _collapse_doubled(text: str) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    words = cleaned.split(" ")
    if len(words) >= 2 and len(words) % 2 == 0:
        half = len(words) // 2
        if " ".join(words[:half]).lower() == " ".join(words[half:]).lower():
            return " ".join(words[:half])
    return cleaned


def _parse_dom_link(text: str) -> tuple[str, str] | None:
    trimmed = re.sub(r"\s+", " ", text).strip()
    if not trimmed or _NOISE_TEXT.match(trimmed):
        return None
    m = _CRUMB_RE.search(trimmed)
    if m:
        before = trimmed[:m.start()].strip()
        parts = [p.strip() for p in re.split(r"\s*›\s*", m.group(1)) if p.strip()]
        base_part = re.sub(r"(\.\.\.|…)$", "", parts[0])
        u = urllib.parse.urlparse(base_part)
        if u.scheme in ("http", "https") and u.netloc and not _is_google_host(u.hostname or ""):
            segs = [s for s in parts[1:] if s and "..." not in s and "…" not in s]
            prefix = u.path.rstrip("/")
            path = (
                prefix + "/" + "/".join(urllib.parse.quote(s, safe="-._~()") for s in segs)
                if segs
                else (u.path or "/")
            )
            url = f"{u.scheme}://{u.netloc}{path}"
            title = _collapse_doubled(before or u.netloc)
            return title, url
        return None
    rm = _REDDIT_CARD_RE.match(trimmed)
    if rm:
        title = _collapse_doubled(rm.group(1) or rm.group(2))
        return title, f"https://www.reddit.com/{rm.group(2)}"
    return None


def _rows_from_list(items: list[Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        raw_title = item.get("title", "").strip() if isinstance(item.get("title"), str) else ""
        raw_text = item.get("text", "").strip() if isinstance(item.get("text"), str) else ""
        raw_url = next(
            (item[k] for k in ("url", "link", "href", "uri") if isinstance(item.get(k), str)),
            "",
        )
        url = _clean_url(raw_url) if raw_url else ""
        title = raw_title
        snippet = next(
            (item[k] for k in ("description", "snippet", "summary") if isinstance(item.get(k), str)),
            "",
        )
        if url and _is_internal_google(url):
            continue
        if url and _is_google_redirect(url):
            parsed = _parse_dom_link(raw_text or raw_title)
            if not parsed:
                continue
            title = raw_title or parsed[0]
            url = parsed[1]
        elif not title and raw_text:
            if _NOISE_TEXT.match(raw_text):
                continue
            parsed = _parse_dom_link(raw_text)
            title = parsed[0] if parsed else _collapse_doubled(raw_text)
        if not title or not url.startswith(("http://", "https://")):
            continue
        pos = item.get("position") or item.get("rank") or (len(rows) + 1)
        rows.append({
            "type": "organic",
            "title": title,
            "url": url,
            "domain": normalize_domain(url),
            "description": snippet,
            "rank_absolute": int(pos) if isinstance(pos, (int, float)) else len(rows) + 1,
        })
    return rows


def extract_organic_results(data: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []

    def walk(node: Any, key: str, depth: int) -> None:
        if depth > 8 or node is None or key in _SKIP_KEYS:
            return
        if isinstance(node, list):
            rows = _rows_from_list(node)
            if rows:
                out.extend(rows)
            else:
                for ch in node:
                    walk(ch, key, depth + 1)
            return
        if not isinstance(node, dict):
            return
        for pref in _PREFERRED_KEYS:
            if pref in node:
                before = len(out)
                walk(node[pref], pref, depth + 1)
                if len(out) > before:
                    return
        for k, v in node.items():
            if k not in _PREFERRED_KEYS:
                before = len(out)
                walk(v, k, depth + 1)
                if len(out) > before:
                    return

    walk(data, "", 0)
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for row in sorted(out, key=lambda r: r["rank_absolute"]):
        norm = row["url"].rstrip("/").lower()
        if norm in seen:
            continue
        seen.add(norm)
        idx = len(unique) + 1
        row["rank_absolute"] = idx
        row["rank_group"] = idx
        unique.append(row)
    return unique


def extract_serp_features(data: Any) -> tuple[str | None, list[str]]:
    """Extract AI Overview excerpt and People Also Ask questions from Google SERP text."""
    if not isinstance(data, dict):
        return None, []
    text = data.get("text") if isinstance(data.get("text"), str) else ""
    ai_overview = None
    if "AI Overview" in text:
        part = text.split("AI Overview", 1)[1].strip()
        ai_overview = re.sub(r"\s+", " ", part)[:1200]
    paa: list[str] = []
    if "People also ask" in text:
        section = text.split("People also ask", 1)[1][:2000]
        for line in section.splitlines():
            s = line.strip()
            if s.endswith("?") and 10 <= len(s) <= 180 and s not in paa:
                paa.append(s)
    return ai_overview, paa


def google_serp(
    keyword: str,
    *,
    location: str = DEFAULT_LOCATION,
    language: str = DEFAULT_LANGUAGE,
    depth: int = 10,
    timeout: int = DEFAULT_TIMEOUT,
) -> dict[str, Any]:
    """Fetch live Google organic SERP via local Unbrowse node."""
    client = get_client(timeout=timeout)
    gl = location_to_gl(location)
    hl = (language or DEFAULT_LANGUAGE).strip().lower()
    pages = max(1, min((depth + 9) // 10, 5))
    all_items: list[dict[str, Any]] = []
    seen_urls: set[str] = set()
    ai_overview: str | None = None
    paa: list[str] = []
    how_used = ""

    for page_idx in range(pages):
        start = page_idx * 10
        params = {"q": keyword, "hl": hl, "gl": gl, "num": "10"}
        if start > 0:
            params["start"] = str(start)
        url = "https://www.google.com/search?" + urllib.parse.urlencode(params)
        try:
            res = client.do(GOOGLE_ORGANIC_GOAL, url=url, fields=["*"], wait_ms=min(timeout * 1000, 300000))
        except UnbrowseError as exc:
            raise UnbrowseSEOError(f"Unbrowse SERP error ({exc.code}): {exc}") from exc
        how_used = res.how
        if res.how == "browse":
            raise UnbrowseSEOError(f"Google page requires interaction ({res.why or 'browse'})")
        if not res.result or not res.result.ok:
            err = res.result.error if res.result else "empty response"
            raise UnbrowseSEOError(f"Unbrowse SERP call failed: {err}")
        data = res.result.data
        if page_idx == 0:
            ai_overview, paa = extract_serp_features(data)
        rows = extract_organic_results(data)
        for row in rows:
            norm = row["url"].rstrip("/").lower()
            if norm in seen_urls:
                continue
            seen_urls.add(norm)
            pos = len(all_items) + 1
            row["rank_absolute"] = pos
            row["rank_group"] = pos
            all_items.append(row)
        if len(rows) < 5 or len(all_items) >= depth:
            break

    return {
        "keyword": keyword,
        "location": location,
        "language": hl,
        "gl": gl,
        "how": how_used,
        "source": "unbrowse",
        "items": all_items[:depth],
        "ai_overview": ai_overview,
        "people_also_ask": paa,
    }


def google_autocomplete(
    seed: str,
    *,
    location: str = DEFAULT_LOCATION,
    language: str = DEFAULT_LANGUAGE,
    timeout: int = DEFAULT_TIMEOUT,
) -> list[str]:
    """Fetch live Google search autocomplete suggestions through Unbrowse."""
    client = get_client(timeout=timeout)
    gl = location_to_gl(location)
    hl = (language or DEFAULT_LANGUAGE).strip().lower()
    url = "https://www.google.com/complete/search?" + urllib.parse.urlencode({
        "client": "firefox",
        "hl": hl,
        "gl": gl,
        "q": seed,
    })
    try:
        res = client.do(GOOGLE_AUTOCOMPLETE_GOAL, url=url, fields=["*"], wait_ms=min(timeout * 1000, 120000))
    except UnbrowseError as exc:
        raise UnbrowseSEOError(f"Unbrowse autocomplete error: {exc}") from exc
    if res.how == "browse" or not res.result or not res.result.ok:
        return []
    data = res.result.data
    suggestions: list[str] = []
    if isinstance(data, list) and len(data) >= 2 and isinstance(data[1], list):
        suggestions = [str(s).strip() for s in data[1] if isinstance(s, str) and s.strip()]
    elif isinstance(data, dict):
        for key in ("suggestions", "items", "results"):
            val = data.get(key)
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, str) and item.strip():
                        suggestions.append(item.strip())
                    elif isinstance(item, dict) and isinstance(item.get("text") or item.get("value"), str):
                        suggestions.append((item.get("text") or item.get("value")).strip())
        if not suggestions and isinstance(data.get("text"), str):
            raw = data["text"].strip()
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, list) and len(parsed) >= 2 and isinstance(parsed[1], list):
                    suggestions = [str(s).strip() for s in parsed[1] if isinstance(s, str) and s.strip()]
            except Exception:
                pass
    return list(dict.fromkeys(suggestions))


_DOM_EXTRACT_JS = (
    'JSON.stringify({'
    'title: document.title || "", '
    'description: (document.querySelector("meta[name=\\"description\\"]") || {}).content || "", '
    'canonical: (document.querySelector("link[rel=\\"canonical\\"]") || {}).href || "", '
    'headings: Array.from(document.querySelectorAll("h1,h2,h3,h4,h5,h6")).slice(0,100)'
    '.map(h => h.tagName + ": " + (h.innerText || "").replace(/\\s+/g, " ").trim())'
    '.filter(s => !s.endsWith(": ")), '
    'links: Array.from(document.querySelectorAll("a[href]")).slice(0,250)'
    '.map(a => ({text: (a.innerText || "").replace(/\\s+/g, " ").trim(), url: a.href}))'
    '.filter(l => l.url && /^https?:/i.test(l.url)), '
    'text: (document.body ? document.body.innerText : "").slice(0,50000)'
    '})'
)


def _unwrap_eval_json(raw: Any) -> dict[str, Any]:
    val = raw
    for _ in range(3):
        if isinstance(val, dict):
            return val
        if isinstance(val, str):
            s = val.strip()
            if not s:
                return {}
            try:
                val = json.loads(s)
                continue
            except Exception:
                return {"text": s}
        break
    return {}


def fetch_page(url: str, *, timeout: int = DEFAULT_TIMEOUT) -> dict[str, Any]:
    """Fetch and audit a single URL's rendered content and links through Unbrowse.

    Tries any cached browserless route first (`do(..., browser="never")`), then
    reads the rendered DOM via the Unbrowse node's own browser (`browse open` +
    `browse eval`), which also lets the node learn routes passively.
    """
    if not url.startswith(("http://", "https://")):
        url = f"https://{url}"
    parsed = urllib.parse.urlparse(url)
    host = parsed.hostname or normalize_domain(url)
    client = get_client(timeout=timeout)
    data: Any = None
    how_used = "browse"
    elapsed_ms = 0

    try:
        res = client.do(PAGE_CONTENT_GOAL, url=url, fields=["*"], browser="never")
        if res.how in ("called", "network", "learned") and res.result and res.result.ok and res.result.data:
            data = res.result.data
            how_used = res.how
            elapsed_ms = res.result.ms
    except UnbrowseError:
        pass

    if data is None:
        import time as _time
        t0 = _time.time()
        try:
            open_reply = client.browse(["open", url], site=host, goal=PAGE_CONTENT_GOAL, timeout=min(timeout, 60))
            if getattr(open_reply, "needs_owner", False):
                raise UnbrowseSEOError(f"Page requires owner interaction: {open_reply.output[:200]}")
            eval_reply = client.browse(["eval", _DOM_EXTRACT_JS], site=host, timeout=min(timeout, 30))
            data = _unwrap_eval_json(getattr(eval_reply, "output", ""))
            how_used = "browse"
            elapsed_ms = int((_time.time() - t0) * 1000)
        except UnbrowseError as exc:
            raise UnbrowseSEOError(f"Unbrowse page fetch error: {exc}") from exc

    title = ""
    text = ""
    links: list[dict[str, str]] = []
    meta_desc = ""
    canonical = ""
    headings: list[str] = []
    if isinstance(data, dict):
        title = str(data.get("title") or "").strip()
        text = str(data.get("text") or "").strip()
        meta_desc = str(data.get("description") or data.get("meta_description") or "").strip()
        canonical = str(data.get("canonical") or "").strip()
        if isinstance(data.get("headings"), list):
            headings = [str(h) for h in data["headings"] if h]
        raw_links = data.get("links") if isinstance(data.get("links"), list) else []
        for lk in raw_links:
            if isinstance(lk, dict) and isinstance(lk.get("url"), str):
                links.append({
                    "text": str(lk.get("text") or lk.get("title") or "").strip(),
                    "url": lk["url"].strip(),
                })
    elif isinstance(data, str):
        text = data

    # Refuse silently treating obvious challenge/interstitial pages as valid audits
    low_title = title.lower()
    if any(tok in low_title for tok in ("just a moment...", "attention required", "access denied", "verify you are human")):
        raise UnbrowseSEOError(f"Blocked by site challenge page ({title!r}); refusing to bypass")

    target_domain = normalize_domain(parsed.netloc)
    internal_links = [lk for lk in links if normalize_domain(lk["url"]) == target_domain]
    external_links = [
        lk for lk in links
        if lk["url"].startswith(("http://", "https://")) and normalize_domain(lk["url"]) != target_domain
    ]
    words = [w for w in re.split(r"\s+", text) if w]
    is_https = parsed.scheme == "https"
    has_h1 = any(h.upper().startswith("H1:") for h in headings)
    checks = {
        "is_https": is_https,
        "no_title": not bool(title),
        "title_too_long": len(title) > 60,
        "title_too_short": 0 < len(title) < 20,
        "no_description": not bool(meta_desc),
        "no_h1_tag": not has_h1,
        "thin_content": len(words) < 300,
        "no_internal_links": len(internal_links) == 0,
    }
    return {
        "url": url,
        "domain": target_domain,
        "source": "unbrowse",
        "how": how_used,
        "ms": elapsed_ms,
        "title": title,
        "meta_description": meta_desc or None,
        "canonical": canonical or None,
        "headings": headings,
        "word_count": len(words),
        "internal_links_count": len(internal_links),
        "external_links_count": len(external_links),
        "internal_links": internal_links[:50],
        "external_links": external_links[:50],
        "checks": checks,
        "text_excerpt": text[:2000],
    }


def write_json(obj: Any, path: str | Path | None) -> None:
    text = json.dumps(obj, indent=2, ensure_ascii=False)
    if path is None or path == "-":
        sys.stdout.write(text + "\n")
        return
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(text, encoding="utf-8")
