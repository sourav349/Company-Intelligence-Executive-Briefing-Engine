from __future__ import annotations

import asyncio
import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from html import unescape as html_unescape
from typing import Any, Optional
from urllib.parse import parse_qsl, urlencode, urljoin, urlparse, urlunparse
from urllib.robotparser import RobotFileParser

import feedparser
import httpx
import trafilatura
from bs4 import BeautifulSoup

from ..config import settings

logger = logging.getLogger(__name__)

# Tracking query params to strip during URL canonicalization
_STRIP_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source",
}

_domain_last_request: dict[str, float] = {}
_robots_cache: dict[str, tuple[float, Optional[RobotFileParser]]] = {}


def normalize_url(raw_url: str) -> str:
    raw_url = raw_url.strip()
    if not raw_url.startswith(("http://", "https://")):
        raw_url = "https://" + raw_url
    parsed = urlparse(raw_url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        pass  # Keep www for actual fetch compatibility; canonicalize separately
    path = parsed.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    query_pairs = [(k, v) for k, v in parse_qsl(parsed.query) if k.lower() not in _STRIP_PARAMS]
    query = urlencode(sorted(query_pairs))
    return urlunparse((scheme, netloc, path, "", query, ""))


def canonicalize_url(raw_url: str) -> str:
    norm = normalize_url(raw_url)
    parsed = urlparse(norm)
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    return urlunparse(("https", netloc, parsed.path or "/", "", parsed.query, ""))


def extract_domain(url: str) -> str:
    parsed = urlparse(normalize_url(url))
    host = parsed.netloc.lower()
    return host[4:] if host.startswith("www.") else host


def compute_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def normalize_title_tokens(title: str) -> set[str]:
    words = re.findall(r"[a-z0-9]{3,}", (title or "").lower())
    stopwords = {"the", "and", "for", "with", "that", "this", "from", "are", "was", "have", "has", "into", "about"}
    return {w for w in words if w not in stopwords}


def jaccard_similarity(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


@dataclass
class CrawledItem:
    title: str
    url: str
    published_at: str
    snippet: str
    full_text: str
    source_label: str = ""


@dataclass
class CrawlOutcome:
    url: str
    http_status: Optional[int]
    robots_allowed: bool
    ok: bool
    title: str = ""
    text_preview: str = ""
    full_text: str = ""
    content_hash: str = ""
    discovered_feeds: list[str] = field(default_factory=list)
    discovered_links: list[str] = field(default_factory=list)
    items: list[CrawledItem] = field(default_factory=list)
    error_message: str = ""


async def _respect_politeness(domain: str) -> None:
    now = time.monotonic()
    last = _domain_last_request.get(domain, 0.0)
    wait = settings.crawler_domain_delay_seconds - (now - last)
    if wait > 0:
        await asyncio.sleep(wait)
    _domain_last_request[domain] = time.monotonic()


async def check_robots_txt(url: str, client: httpx.AsyncClient) -> bool:
    parsed = urlparse(url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    now = time.monotonic()
    cached = _robots_cache.get(origin)
    if cached and (now - cached[0]) < 3600:
        rp = cached[1]
        return True if rp is None else rp.can_fetch(settings.crawler_user_agent, url)

    robots_url = f"{origin}/robots.txt"
    rp = RobotFileParser()
    try:
        resp = await client.get(robots_url, timeout=6.0, follow_redirects=True)
        if resp.status_code == 200 and resp.text:
            rp.parse(resp.text.splitlines())
            _robots_cache[origin] = (now, rp)
            return rp.can_fetch(settings.crawler_user_agent, url)
        # No robots.txt (404 etc.) -> permitted by standard robots convention
        _robots_cache[origin] = (now, None)
        return True
    except Exception:
        _robots_cache[origin] = (now, None)
        return True


def _clean_html_snippet(raw_html: str, limit: int = 500) -> str:
    if not raw_html:
        return ""
    soup = BeautifulSoup(raw_html, "lxml")
    text = " ".join(soup.get_text(" ", strip=True).split())
    return text[:limit]


async def fetch_and_parse_source(url: str, source_type: str = "webpage", max_items: int = 8) -> CrawlOutcome:
    url = normalize_url(url)
    domain = extract_domain(url)
    headers = {
        "User-Agent": settings.crawler_user_agent,
        "Accept": "text/html,application/xhtml+xml,application/xml,application/json;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-US,en;q=0.9",
    }

    async with httpx.AsyncClient(headers=headers, timeout=settings.crawler_timeout_seconds, follow_redirects=True) as client:
        # Respect robots.txt for standard sites (skip robots check for known public RSS/API endpoints if needed, though check anyway)
        allowed = await check_robots_txt(url, client)
        if not allowed:
            return CrawlOutcome(
                url=url,
                http_status=403,
                robots_allowed=False,
                ok=False,
                error_message="Disallowed by site robots.txt policy",
            )

        await _respect_politeness(domain)
        try:
            resp = await client.get(url)
        except Exception as exc:
            return CrawlOutcome(
                url=url,
                http_status=None,
                robots_allowed=True,
                ok=False,
                error_message=f"Network/fetch error: {exc}",
            )

        status = resp.status_code
        if status >= 400:
            return CrawlOutcome(
                url=url,
                http_status=status,
                robots_allowed=True,
                ok=False,
                error_message=f"HTTP {status} returned by source",
            )

        content_type = (resp.headers.get("content-type") or "").lower()
        body_text = resp.text or ""

        # 1. Hacker News Algolia JSON API & StackExchange JSON API
        if "hn.algolia.com/api" in url or "api.stackexchange.com" in url or "application/json" in content_type:
            try:
                data = resp.json()
                hits = data.get("hits") or []
                se_items = data.get("items") or []
                items: list[CrawledItem] = []
                for h in hits[:max_items]:
                    title = (h.get("title") or h.get("story_title") or "").strip()
                    link = h.get("url") or f"https://news.ycombinator.com/item?id={h.get('objectID', '')}"
                    if not title:
                        continue
                    pts = h.get("points", 0)
                    comments = h.get("num_comments", 0)
                    created_at = h.get("created_at", "")
                    snippet = f"Hacker News discussion ({pts} points, {comments} comments): {title}"
                    items.append(CrawledItem(
                        title=title,
                        url=link,
                        published_at=created_at,
                        snippet=snippet,
                        full_text=snippet,
                        source_label="Hacker News",
                    ))
                for se in se_items[:max_items]:
                    title = html_unescape(se.get("title") or "").strip()
                    link = (se.get("link") or "").strip()
                    if not title or not link:
                        continue
                    ts = se.get("creation_date")
                    pub = datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d") if ts else ""
                    score = se.get("score", 0)
                    ans_cnt = se.get("answer_count", 0)
                    tags = ", ".join(se.get("tags") or [])
                    snippet = f"StackExchange Q&A (score {score}, {ans_cnt} answers, tags: {tags}): {title}"
                    items.append(CrawledItem(
                        title=title,
                        url=link,
                        published_at=pub,
                        snippet=snippet,
                        full_text=snippet,
                        source_label="StackExchange Community",
                    ))
                joined = "\n".join(i.title for i in items)
                return CrawlOutcome(
                    url=url,
                    http_status=status,
                    robots_allowed=True,
                    ok=True,
                    title=f"Community Feed ({len(items)} items)",
                    text_preview=joined[:500],
                    full_text=joined,
                    content_hash=compute_hash(joined or body_text[:2000]),
                    items=items,
                )
            except Exception:
                pass

        # 2. RSS / Atom XML feeds
        if (
            source_type == "rss"
            or "xml" in content_type
            or "rss" in content_type
            or body_text.lstrip().startswith(("<?xml", "<rss", "<feed"))
        ):
            parsed = feedparser.parse(body_text)
            if parsed.entries:
                items = []
                for entry in parsed.entries[:max_items]:
                    e_title = (entry.get("title") or "").strip()
                    e_link = (entry.get("link") or url).strip()
                    e_pub = (entry.get("published") or entry.get("updated") or "").strip()
                    raw_desc = entry.get("summary") or entry.get("description") or ""
                    e_snippet = _clean_html_snippet(raw_desc, 480) or e_title
                    e_source = ""
                    if isinstance(entry.get("source"), dict):
                        e_source = entry["source"].get("title", "")
                    if e_title:
                        items.append(CrawledItem(
                            title=e_title,
                            url=e_link,
                            published_at=e_pub,
                            snippet=e_snippet,
                            full_text=f"{e_title}. {e_snippet}",
                            source_label=e_source,
                        ))
                feed_title = (parsed.feed.get("title") or domain).strip()
                joined = "\n".join(f"{i.title}: {i.snippet}" for i in items)
                return CrawlOutcome(
                    url=url,
                    http_status=status,
                    robots_allowed=True,
                    ok=True,
                    title=feed_title,
                    text_preview=joined[:600],
                    full_text=joined,
                    content_hash=compute_hash(joined or body_text[:4000]),
                    items=items,
                )

        # 3. HTML Page parsing (trafilatura + BeautifulSoup)
        soup = BeautifulSoup(body_text, "lxml")
        page_title = (soup.title.string.strip() if soup.title and soup.title.string else domain)
        meta_desc = ""
        meta_tag = soup.find("meta", attrs={"name": re.compile("^description$", re.I)}) or soup.find("meta", attrs={"property": "og:description"})
        if meta_tag and meta_tag.get("content"):
            meta_desc = meta_tag["content"].strip()

        # Autodiscover RSS/Atom feeds
        feeds: list[str] = []
        for link_tag in soup.find_all("link", attrs={"rel": re.compile("alternate", re.I)}):
            ltype = (link_tag.get("type") or "").lower()
            href = link_tag.get("href")
            if href and ("rss" in ltype or "atom" in ltype or "xml" in ltype):
                feeds.append(urljoin(url, href))

        # Collect meaningful internal/article links
        links: list[str] = []
        for a in soup.find_all("a", href=True):
            href = a["href"].strip()
            if href.startswith("#") or href.startswith("mailto:") or href.startswith("javascript:"):
                continue
            full = urljoin(url, href)
            if full.startswith(("http://", "https://")) and full not in links:
                links.append(full)

        extracted = trafilatura.extract(body_text, include_comments=False, include_tables=True) or ""
        if not extracted:
            # Fallback to visible paragraph/heading extraction
            parts = [el.get_text(" ", strip=True) for el in soup.find_all(["h1", "h2", "h3", "p", "li"])]
            extracted = "\n".join(p for p in parts if len(p) > 25)

        combined_text = f"{page_title}\n{meta_desc}\n{extracted}".strip()
        preview = combined_text[:700]

        # Extract headline-level items from article/blog/news listing pages or fallback to page-level item
        items: list[CrawledItem] = []
        seen_titles: set[str] = set()
        for tag in soup.find_all(["article", "h2", "h3"]):
            a_tag = tag.find("a", href=True) if tag.name != "a" else tag
            if not a_tag:
                continue
            t = " ".join(a_tag.get_text(" ", strip=True).split())
            if len(t) < 22 or len(t) > 180 or t.lower() in seen_titles:
                continue
            href = urljoin(url, a_tag["href"])
            if not href.startswith(("http://", "https://")):
                continue
            seen_titles.add(t.lower())
            parent_text = " ".join(tag.parent.get_text(" ", strip=True).split())[:350] if tag.parent else t
            items.append(CrawledItem(
                title=t,
                url=href,
                published_at=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                snippet=parent_text,
                full_text=f"{t}. {parent_text}",
                source_label=page_title[:80],
            ))
            if len(items) >= max_items:
                break

        if not items and len(combined_text) > 120:
            items.append(CrawledItem(
                title=f"Page snapshot: {page_title[:120]}",
                url=url,
                published_at=datetime.now(timezone.utc).strftime("%Y-%m-%d"),
                snippet=meta_desc or combined_text[:450],
                full_text=combined_text[:3000],
                source_label=domain,
            ))

        return CrawlOutcome(
            url=url,
            http_status=status,
            robots_allowed=True,
            ok=True,
            title=page_title[:250],
            text_preview=preview,
            full_text=combined_text[:12000],
            content_hash=compute_hash(combined_text[:8000]),
            discovered_feeds=feeds[:5],
            discovered_links=links[:40],
            items=items,
        )


def search_public_web(query: str, max_results: int = 8) -> list[dict[str, str]]:
    """Free public web search via DuckDuckGo (ddgs) with graceful error handling."""
    try:
        from ddgs import DDGS
        results: list[dict[str, str]] = []
        with DDGS() as ddgs:
            for r in ddgs.text(query, max_results=max_results):
                results.append({
                    "title": (r.get("title") or "").strip(),
                    "url": (r.get("href") or r.get("link") or "").strip(),
                    "snippet": (r.get("body") or r.get("snippet") or "").strip(),
                })
        return [r for r in results if r["url"] and r["title"]]
    except Exception as exc:
        logger.warning("DuckDuckGo search failed for '%s': %s", query, exc)
        return []


def search_public_news(query: str, max_results: int = 8) -> list[dict[str, str]]:
    """Free public news search via DuckDuckGo News."""
    try:
        from ddgs import DDGS
        results: list[dict[str, str]] = []
        with DDGS() as ddgs:
            for r in ddgs.news(query, max_results=max_results):
                results.append({
                    "title": (r.get("title") or "").strip(),
                    "url": (r.get("url") or r.get("link") or "").strip(),
                    "snippet": (r.get("body") or r.get("excerpt") or "").strip(),
                    "date": (r.get("date") or "").strip(),
                    "source": (r.get("source") or "").strip(),
                })
        return [r for r in results if r["url"] and r["title"]]
    except Exception as exc:
        logger.warning("DuckDuckGo news search failed for '%s': %s", query, exc)
        return []
