"""
Playwright-based scraper for JS-heavy platforms where httpx fails.

Currently implements:
  - Fiverr buyer requests (requires login)
  - Freelancer.com job listings (public, JS-rendered)

Usage:
  scraper = PlaywrightScraper()
  jobs = asyncio.run(scraper.scrape_fiverr_requests(max_jobs=20))
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import random
from pathlib import Path
from typing import Any

from config import settings
from core.database import Platform

logger = logging.getLogger(__name__)

SESSION_DIR = Path(__file__).parent.parent / ".sessions"
SESSION_DIR.mkdir(exist_ok=True)


async def _human_delay(min_ms: int = 800, max_ms: int = 2500) -> None:
    await asyncio.sleep(random.uniform(min_ms / 1000, max_ms / 1000))


class PlaywrightScraper:
    """Scrapes JS-heavy freelance platforms using Playwright."""

    def __init__(self, headless: bool = True) -> None:
        self.headless = headless
        self._playwright = None
        self._browser = None
        self._page = None

    async def __aenter__(self):
        await self._start()
        return self

    async def __aexit__(self, *_):
        await self._stop()

    async def _start(self) -> None:
        from playwright.async_api import async_playwright  # type: ignore
        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=self.headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        context = await self._browser.new_context(
            user_data_dir=str(SESSION_DIR / "playwright"),
            viewport={"width": 1440, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="en-US",
        )
        await context.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )
        self._page = await context.new_page()

    async def _stop(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._playwright:
            await self._playwright.stop()

    # ── Fiverr Buyer Requests ─────────────────────────────────────────────────

    async def scrape_fiverr_requests(self, max_jobs: int = 20) -> list[dict[str, Any]]:
        """
        Scrape Fiverr buyer requests.
        Requires FIVERR_USERNAME and FIVERR_PASSWORD in .env
        """
        if not settings.fiverr_username or not settings.fiverr_password:
            logger.warning("Fiverr credentials not set — skipping.")
            return []

        await self._fiverr_login()
        await self._page.goto("https://www.fiverr.com/users/buyer_requests")
        await _human_delay(2000, 4000)

        jobs: list[dict] = []
        cards = await self._page.query_selector_all('[class*="request-card"]')

        for card in cards[:max_jobs]:
            try:
                title_el = await card.query_selector('[class*="title"]')
                desc_el = await card.query_selector('[class*="description"]')
                budget_el = await card.query_selector('[class*="budget"]')

                title = await title_el.inner_text() if title_el else ""
                desc = await desc_el.inner_text() if desc_el else ""
                budget_text = await budget_el.inner_text() if budget_el else ""

                if not title:
                    continue

                from agents.job_scraper import _passes_keyword_filter, _parse_budget
                if not _passes_keyword_filter(title, desc):
                    continue

                budget_min, budget_max, budget_type = _parse_budget(budget_text)

                ext_id = hashlib.md5(f"fiverr:{title}:{desc[:100]}".encode()).hexdigest()[:12]

                jobs.append({
                    "platform": Platform.FIVERR,
                    "external_id": f"fiverr:{ext_id}",
                    "url": "https://www.fiverr.com/users/buyer_requests",
                    "title": title.strip(),
                    "description": desc.strip()[:3000],
                    "budget_min": budget_min,
                    "budget_max": budget_max,
                    "budget_type": budget_type,
                    "posted_at": None,
                    "skills_required": [],
                })

                await _human_delay(200, 600)

            except Exception as exc:
                logger.debug("Fiverr card parse error: %s", exc)
                continue

        logger.info("Fiverr: scraped %d buyer requests", len(jobs))
        return jobs

    async def _fiverr_login(self) -> None:
        await self._page.goto("https://www.fiverr.com/login")
        await _human_delay(1500, 3000)

        # Check if already logged in
        if await self._page.locator('[data-testid="header-user-menu"]').is_visible():
            logger.info("Fiverr: already logged in.")
            return

        try:
            username_input = self._page.locator('input[name="username"]')
            await username_input.fill(settings.fiverr_username)
            await _human_delay(400, 800)

            password_input = self._page.locator('input[name="password"]')
            await password_input.fill(settings.fiverr_password)
            await _human_delay(400, 800)

            await self._page.locator('button[type="submit"]').click()
            await _human_delay(3000, 5000)
            logger.info("Fiverr: login attempted.")

        except Exception as exc:
            logger.warning("Fiverr login error: %s", exc)

    # ── Freelancer.com ────────────────────────────────────────────────────────

    async def scrape_freelancer(self, max_jobs: int = 20) -> list[dict[str, Any]]:
        """Scrape Freelancer.com project listings (public, no login needed)."""
        url = (
            "https://www.freelancer.com/jobs/"
            "?skill[]=website-design&skill[]=wordpress&skill[]=ai-chatbots"
            "&sort_field=time_updated&sort_order=desc&ispublic=1"
        )
        await self._page.goto(url)
        await _human_delay(2000, 4000)

        jobs: list[dict] = []
        cards = await self._page.query_selector_all('[class*="JobSearchCard"]')

        for card in cards[:max_jobs]:
            try:
                title_el = await card.query_selector('a[class*="heading"]')
                desc_el = await card.query_selector('[class*="description"]')
                budget_el = await card.query_selector('[class*="price"]')

                title = await title_el.inner_text() if title_el else ""
                desc = await desc_el.inner_text() if desc_el else ""
                href = await title_el.get_attribute("href") if title_el else ""
                budget_text = await budget_el.inner_text() if budget_el else ""

                if not title:
                    continue

                from agents.job_scraper import _passes_keyword_filter, _parse_budget
                if not _passes_keyword_filter(title, desc):
                    continue

                budget_min, budget_max, budget_type = _parse_budget(budget_text)
                ext_id = hashlib.md5(f"freelancer:{href}".encode()).hexdigest()[:12]

                jobs.append({
                    "platform": Platform.FREELANCER,
                    "external_id": f"freelancer:{ext_id}",
                    "url": f"https://www.freelancer.com{href}" if href.startswith("/") else href,
                    "title": title.strip(),
                    "description": desc.strip()[:3000],
                    "budget_min": budget_min,
                    "budget_max": budget_max,
                    "budget_type": budget_type,
                    "posted_at": None,
                    "skills_required": [],
                })

                await _human_delay(300, 700)

            except Exception as exc:
                logger.debug("Freelancer card parse error: %s", exc)

        logger.info("Freelancer.com: scraped %d jobs", len(jobs))
        return jobs

    async def scrape_all(self, max_per_platform: int = 20) -> list[dict[str, Any]]:
        """Scrape all JS-heavy platforms in one session."""
        results: list[dict] = []
        results.extend(await self.scrape_freelancer(max_per_platform))
        results.extend(await self.scrape_fiverr_requests(max_per_platform))
        return results
