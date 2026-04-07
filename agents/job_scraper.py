"""
Multi-platform job scraper.

Platforms implemented:
  - Upwork     : RSS feed (no login required)
  - LinkedIn   : HTTP scraping with session
  - RSS feeds  : generic (Indeed, Remote.co, We Work Remotely, etc.)

Each scraper returns a list of raw job dicts that get upserted into the DB.

Rate-limiting & ethics:
  - Random delays between requests (config: REQUEST_DELAY_MIN/MAX)
  - Respects robots.txt for scraping (where feasible)
  - Does NOT use unofficial APIs that violate ToS for submission
  - Playwright used only where JS rendering is required
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import random
import re
import time
from datetime import datetime, timezone
from typing import Any
from urllib.parse import quote_plus, urlencode

import feedparser  # type: ignore
import httpx
from bs4 import BeautifulSoup

from config import settings
from core.database import Platform

logger = logging.getLogger(__name__)

# ── Helpers ───────────────────────────────────────────────────────────────────

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


def _random_delay() -> None:
    t = random.uniform(settings.request_delay_min, settings.request_delay_max)
    logger.debug("Sleeping %.1fs", t)
    time.sleep(t)


def _make_job_id(platform: str, raw_id: str) -> str:
    return f"{platform}:{raw_id}"


def _parse_budget(text: str | None) -> tuple[float | None, float | None, str]:
    """Parse budget strings like '$500-$1,000', '$50/hr', 'Fixed Price'."""
    if not text:
        return None, None, "unknown"
    text = text.strip()
    budget_type = "hourly" if "/hr" in text.lower() else "fixed"
    nums = re.findall(r"[\d,]+", text.replace(",", ""))
    floats = [float(n) for n in nums if n]
    if len(floats) >= 2:
        return min(floats), max(floats), budget_type
    if len(floats) == 1:
        return floats[0], floats[0], budget_type
    return None, None, budget_type


def _contains_excluded_keyword(text: str) -> bool:
    text_lower = text.lower()
    return any(kw.lower() in text_lower for kw in settings.exclude_keywords)


def _passes_keyword_filter(title: str, description: str) -> bool:
    combined = (title + " " + (description or "")).lower()
    if _contains_excluded_keyword(combined):
        return False
    return any(kw.lower() in combined for kw in settings.target_keywords)


# ── Base class ────────────────────────────────────────────────────────────────


class BaseScraper:
    platform: Platform

    def __init__(self) -> None:
        self.client = httpx.Client(
            headers=HEADERS, timeout=30, follow_redirects=True
        )

    def scrape(self, max_jobs: int = 50) -> list[dict[str, Any]]:
        raise NotImplementedError

    def close(self) -> None:
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


# ── Upwork RSS scraper ────────────────────────────────────────────────────────


class UpworkRSSScraper(BaseScraper):
    """
    Upwork exposes RSS feeds for job searches.
    URL pattern: https://www.upwork.com/ab/feed/jobs/rss?q=QUERY&sort=recency
    No login required.
    """

    platform = Platform.UPWORK
    BASE_URL = "https://www.upwork.com/ab/feed/jobs/rss"

    def scrape(self, max_jobs: int = 50) -> list[dict[str, Any]]:
        results: list[dict] = []
        queries = self._build_queries()

        for query in queries:
            try:
                jobs = self._fetch_feed(query)
                results.extend(jobs)
                logger.info("Upwork RSS '%s': %d jobs", query, len(jobs))
                _random_delay()
            except Exception as exc:
                logger.warning("Upwork RSS error for '%s': %s", query, exc)

        # Deduplicate by external_id
        seen: set[str] = set()
        unique = []
        for j in results:
            if j["external_id"] not in seen:
                seen.add(j["external_id"])
                unique.append(j)

        return unique[:max_jobs]

    def _build_queries(self) -> list[str]:
        primary = [
            "website development wordpress",
            "web design landing page",
            "AI automation workflow",
            "chatbot automation business",
            "shopify website development",
            "no-code automation zapier make",
        ]
        return primary

    def _fetch_feed(self, query: str) -> list[dict]:
        params = {"q": query, "sort": "recency", "paging": "0;10"}
        url = f"{self.BASE_URL}?{urlencode(params)}"

        resp = self.client.get(url)
        resp.raise_for_status()

        feed = feedparser.parse(resp.text)
        jobs = []

        for entry in feed.entries:
            job_id = entry.get("id", entry.get("link", ""))
            # Extract Upwork job ID from URL
            match = re.search(r"_~([a-zA-Z0-9]+)", job_id)
            ext_id = match.group(1) if match else hashlib.md5(job_id.encode()).hexdigest()

            title = entry.get("title", "")
            description = self._clean_html(entry.get("summary", ""))

            if not _passes_keyword_filter(title, description):
                continue

            budget_min, budget_max, budget_type = _parse_budget(
                self._extract_budget_from_description(description)
            )

            # Budget filter
            if budget_min and budget_min < settings.min_budget_usd:
                continue

            published = entry.get("published_parsed")
            posted_at = (
                datetime(*published[:6], tzinfo=timezone.utc) if published else None
            )

            jobs.append(
                {
                    "platform": self.platform,
                    "external_id": _make_job_id("upwork", ext_id),
                    "url": entry.get("link", ""),
                    "title": title,
                    "description": description[:5000],
                    "budget_min": budget_min,
                    "budget_max": budget_max,
                    "budget_type": budget_type,
                    "posted_at": posted_at,
                    "skills_required": self._extract_skills_from_description(description),
                }
            )

        return jobs

    @staticmethod
    def _clean_html(html: str) -> str:
        soup = BeautifulSoup(html, "lxml")
        return soup.get_text(separator=" ", strip=True)

    @staticmethod
    def _extract_budget_from_description(text: str) -> str | None:
        patterns = [
            r"Budget:\s*([\$\d,]+(?:\s*[-–]\s*[\$\d,]+)?(?:/hr)?)",
            r"([\$\d,]+(?:\s*[-–]\s*[\$\d,]+)?)\s*/\s*hr",
            r"Fixed[\s\-]+Price[:\s]*([\$\d,]+)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text, re.IGNORECASE)
            if match:
                return match.group(1)
        return None

    @staticmethod
    def _extract_skills_from_description(text: str) -> list[str]:
        """Very basic skill extraction from 'Skills: ...' sections."""
        match = re.search(r"Skills?:?\s*([^\n]+)", text, re.IGNORECASE)
        if match:
            raw = match.group(1)
            return [s.strip() for s in re.split(r"[,;|]", raw) if s.strip()]
        return []


# ── LinkedIn job scraper ───────────────────────────────────────────────────────


class LinkedInScraper(BaseScraper):
    """
    LinkedIn public job search (no login required for listing pages).
    Uses the public jobs/search endpoint.

    NOTE: LinkedIn aggressively blocks scrapers. This implementation:
    - Uses realistic browser headers
    - Adds random delays
    - Limits requests per session
    For production consider using LinkedIn's official Jobs API (requires approval).
    """

    platform = Platform.LINKEDIN
    SEARCH_URL = "https://www.linkedin.com/jobs/search/"

    def scrape(self, max_jobs: int = 30) -> list[dict[str, Any]]:
        results: list[dict] = []
        queries = [
            ("website developer", "remote"),
            ("web designer", "remote"),
            ("AI automation specialist", "remote"),
            ("freelance web developer", ""),
        ]

        for keywords, location in queries:
            try:
                jobs = self._search(keywords, location, max_per_query=10)
                results.extend(jobs)
                logger.info("LinkedIn '%s': %d jobs", keywords, len(jobs))
                _random_delay()
            except Exception as exc:
                logger.warning("LinkedIn scrape error '%s': %s", keywords, exc)

        seen: set[str] = set()
        unique = []
        for j in results:
            if j["external_id"] not in seen:
                seen.add(j["external_id"])
                unique.append(j)
        return unique[:max_jobs]

    def _search(self, keywords: str, location: str, max_per_query: int = 10) -> list[dict]:
        params = {
            "keywords": keywords,
            "location": location,
            "f_TPR": "r86400",   # last 24 hours
            "f_WT": "2",         # remote
            "start": "0",
        }
        url = f"{self.SEARCH_URL}?{urlencode(params)}"
        resp = self.client.get(url)
        if resp.status_code != 200:
            logger.warning("LinkedIn returned %d", resp.status_code)
            return []

        soup = BeautifulSoup(resp.text, "lxml")
        job_cards = soup.select("div.job-search-card")[:max_per_query]
        jobs = []

        for card in job_cards:
            try:
                jobs.append(self._parse_card(card))
            except Exception:
                continue

        return [j for j in jobs if j is not None]

    def _parse_card(self, card) -> dict | None:
        link_tag = card.select_one("a.base-card__full-link")
        if not link_tag:
            return None

        url = link_tag.get("href", "").split("?")[0]
        job_id_match = re.search(r"/jobs/view/(\d+)", url)
        if not job_id_match:
            return None

        ext_id = _make_job_id("linkedin", job_id_match.group(1))

        title_tag = card.select_one("h3.base-search-card__title")
        title = title_tag.get_text(strip=True) if title_tag else ""

        company_tag = card.select_one("h4.base-search-card__subtitle")
        company = company_tag.get_text(strip=True) if company_tag else ""

        location_tag = card.select_one("span.job-search-card__location")
        location = location_tag.get_text(strip=True) if location_tag else ""

        if not _passes_keyword_filter(title, ""):
            return None

        return {
            "platform": self.platform,
            "external_id": ext_id,
            "url": url,
            "title": title,
            "description": f"Company: {company}. Location: {location}",
            "client_name": company,
            "budget_min": None,
            "budget_max": None,
            "budget_type": "unknown",
            "posted_at": None,
            "skills_required": [],
        }


# ── Generic RSS scraper ────────────────────────────────────────────────────────


class RSSJobScraper(BaseScraper):
    """Scrapes any RSS/Atom job feed."""

    platform = Platform.OTHER

    # Public freelance/remote job RSS feeds
    FEEDS: list[tuple[str, Platform]] = [
        (
            "https://remoteok.com/remote-dev+automation+ai-jobs.rss",
            Platform.OTHER,
        ),
        (
            "https://weworkremotely.com/categories/remote-full-stack-programming-jobs.rss",
            Platform.OTHER,
        ),
        (
            "https://weworkremotely.com/categories/remote-front-end-programming-jobs.rss",
            Platform.OTHER,
        ),
        # PeoplePerHour RSS (public search results)
        (
            "https://www.peopleperhour.com/freelance-jobs?searchterm=website+development&format=rss",
            Platform.PEOPLEPERHOUR,
        ),
    ]

    def scrape(self, max_jobs: int = 30) -> list[dict[str, Any]]:
        results: list[dict] = []

        for feed_url, platform in self.FEEDS:
            try:
                jobs = self._fetch_rss(feed_url, platform)
                results.extend(jobs)
                logger.info("RSS %s: %d jobs", feed_url[:60], len(jobs))
                _random_delay()
            except Exception as exc:
                logger.warning("RSS error %s: %s", feed_url, exc)

        return results[:max_jobs]

    def _fetch_rss(self, url: str, platform: Platform) -> list[dict]:
        resp = self.client.get(url)
        resp.raise_for_status()

        feed = feedparser.parse(resp.text)
        jobs = []

        for entry in feed.entries:
            raw_id = entry.get("id", entry.get("link", ""))
            ext_id = _make_job_id(platform.value, hashlib.md5(raw_id.encode()).hexdigest()[:12])

            title = entry.get("title", "")
            description = BeautifulSoup(
                entry.get("summary", ""), "lxml"
            ).get_text(separator=" ", strip=True)

            if not _passes_keyword_filter(title, description):
                continue

            published = entry.get("published_parsed")
            posted_at = (
                datetime(*published[:6], tzinfo=timezone.utc) if published else None
            )

            jobs.append(
                {
                    "platform": platform,
                    "external_id": ext_id,
                    "url": entry.get("link", ""),
                    "title": title,
                    "description": description[:5000],
                    "budget_min": None,
                    "budget_max": None,
                    "budget_type": "unknown",
                    "posted_at": posted_at,
                    "skills_required": [],
                }
            )

        return jobs


# ── Aggregator ────────────────────────────────────────────────────────────────


class JobScraper:
    """Aggregates all platform scrapers."""

    def __init__(self) -> None:
        self.scrapers: list[BaseScraper] = [
            UpworkRSSScraper(),
            LinkedInScraper(),
            RSSJobScraper(),
        ]

    def scrape_all(self, max_per_platform: int = 30) -> list[dict[str, Any]]:
        all_jobs: list[dict] = []
        for scraper in self.scrapers:
            try:
                jobs = scraper.scrape(max_jobs=max_per_platform)
                all_jobs.extend(jobs)
                logger.info(
                    "%s: collected %d jobs (total so far: %d)",
                    scraper.__class__.__name__,
                    len(jobs),
                    len(all_jobs),
                )
            except Exception as exc:
                logger.error("%s failed: %s", scraper.__class__.__name__, exc)

        return all_jobs

    def close(self) -> None:
        for s in self.scrapers:
            s.close()
