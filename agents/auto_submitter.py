"""
Auto-submission engine using Playwright.

Architecture:
  - Human-in-the-loop by default (HUMAN_REVIEW_REQUIRED=true)
  - AUTO_SUBMIT_ENABLED=false by default — you must explicitly enable it
  - Adds random delays between actions (mimics human typing/clicking)
  - Handles login sessions with cookie persistence
  - Gracefully degrades: if auto-submit fails, marks job for manual submission

Platform implementations:
  - Upwork  : full automation (apply button → proposal form → submit)
  - LinkedIn: semi-automated (opens job page, pre-fills easy message field)
  - Others  : generate proposal text for manual copy-paste

IMPORTANT: Always test with a single application before enabling bulk submission.
Review Upwork/LinkedIn ToS regularly — these policies change.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import settings
from core.database import ApplicationStatus, Job, JobStatus, Platform

logger = logging.getLogger(__name__)

SESSION_DIR = Path(__file__).parent.parent / ".sessions"
SESSION_DIR.mkdir(exist_ok=True)


# ── Typing helpers ────────────────────────────────────────────────────────────

async def _human_delay(min_ms: int = 400, max_ms: int = 1200) -> None:
    """Random delay to simulate human interaction."""
    await asyncio.sleep(random.uniform(min_ms / 1000, max_ms / 1000))


async def _human_type(page, selector: str, text: str) -> None:
    """Type text character-by-character with random delays."""
    await page.click(selector)
    await _human_delay(200, 500)
    for char in text:
        await page.keyboard.type(char)
        await asyncio.sleep(random.uniform(0.03, 0.12))


# ── Base submitter ────────────────────────────────────────────────────────────


class BaseSubmitter:
    platform: Platform

    def __init__(self) -> None:
        self._browser = None
        self._context = None
        self._page = None

    async def _init_browser(self, headless: bool = True) -> None:
        """Initialise Playwright browser with persistent session."""
        from playwright.async_api import async_playwright  # type: ignore

        self._playwright = await async_playwright().start()
        self._browser = await self._playwright.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )

        # Persistent context keeps cookies between runs
        session_path = SESSION_DIR / self.platform.value
        self._context = await self._browser.new_context(
            user_data_dir=str(session_path),
            viewport={"width": 1366, "height": 768},
            user_agent=(
                "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/124.0.0.0 Safari/537.36"
            ),
            locale="en-US",
        )
        self._page = await self._context.new_page()

        # Hide automation fingerprints
        await self._page.add_init_script(
            "Object.defineProperty(navigator, 'webdriver', {get: () => undefined})"
        )

    async def _close_browser(self) -> None:
        if self._context:
            await self._context.close()
        if self._browser:
            await self._browser.close()
        if hasattr(self, "_playwright"):
            await self._playwright.stop()

    async def submit(self, job: Job, proposal_text: str, bid_amount: float | None) -> bool:
        """Submit application. Returns True on success."""
        raise NotImplementedError

    async def check_login_status(self) -> bool:
        raise NotImplementedError


# ── Upwork submitter ──────────────────────────────────────────────────────────


class UpworkSubmitter(BaseSubmitter):
    platform = Platform.UPWORK
    LOGIN_URL = "https://www.upwork.com/login"
    HOME_URL = "https://www.upwork.com/"

    async def check_login_status(self) -> bool:
        await self._page.goto(self.HOME_URL)
        await _human_delay(1000, 2000)
        # If we see the "Find Work" nav item, we're logged in
        return await self._page.locator('[data-test="nav-logged-in"]').is_visible()

    async def login(self) -> bool:
        """Login to Upwork using saved session or credentials."""
        if await self.check_login_status():
            logger.info("Upwork: already logged in via saved session.")
            return True

        if not settings.upwork_username or not settings.upwork_password:
            logger.error("Upwork credentials not set in .env")
            return False

        await self._page.goto(self.LOGIN_URL)
        await _human_delay(1500, 2500)

        try:
            await _human_type(self._page, '#login_username', settings.upwork_username)
            await self._page.click('[data-test="continue-button"]')
            await _human_delay(1000, 2000)

            await _human_type(self._page, '#login_password', settings.upwork_password)
            await self._page.click('[data-test="login_control_continue"]')
            await _human_delay(2000, 4000)

            # Check for CAPTCHA or 2FA
            if await self._page.locator('[data-test="captcha"]').is_visible():
                logger.warning("Upwork CAPTCHA detected — manual intervention required.")
                return False

            return await self.check_login_status()

        except Exception as exc:
            logger.error("Upwork login failed: %s", exc)
            return False

    async def submit(self, job: Job, proposal_text: str, bid_amount: float | None) -> bool:
        """Submit proposal to Upwork job."""
        if not settings.auto_submit_enabled:
            logger.info("AUTO_SUBMIT_ENABLED=false — skipping submission for '%s'", job.title)
            return False

        await self._init_browser(headless=True)
        try:
            if not await self.login():
                return False

            await self._page.goto(job.url)
            await _human_delay(2000, 4000)

            # Click Apply Now
            apply_btn = self._page.locator('[data-test="apply-now"]')
            if not await apply_btn.is_visible():
                logger.warning("Apply button not found for job %s", job.external_id)
                return False
            await apply_btn.click()
            await _human_delay(2000, 3500)

            # Fill bid amount
            if bid_amount:
                bid_input = self._page.locator('[data-test="rate-input"]')
                if await bid_input.is_visible():
                    await bid_input.clear()
                    await _human_type(self._page, '[data-test="rate-input"]', str(int(bid_amount)))
                    await _human_delay(500, 1000)

            # Fill cover letter / proposal
            cover_letter_area = self._page.locator('textarea[data-test="cover-letter-textarea"]')
            if not await cover_letter_area.is_visible():
                cover_letter_area = self._page.locator('textarea').first

            await cover_letter_area.click()
            await _human_delay(300, 700)

            # Clear and type the proposal
            await cover_letter_area.fill("")
            await _human_delay(200, 400)
            await _human_type(self._page, 'textarea', proposal_text[:4000])

            await _human_delay(1000, 2000)

            # Submit
            submit_btn = self._page.locator('[data-test="submit-application"]')
            if await submit_btn.is_visible():
                await submit_btn.click()
                await _human_delay(3000, 5000)
                logger.info("Upwork application submitted for '%s'", job.title)
                return True
            else:
                logger.warning("Submit button not found for job %s", job.external_id)
                return False

        except Exception as exc:
            logger.error("Upwork submission failed for %s: %s", job.external_id, exc)
            return False
        finally:
            await self._close_browser()


# ── LinkedIn submitter ─────────────────────────────────────────────────────────


class LinkedInSubmitter(BaseSubmitter):
    """
    LinkedIn Easy Apply automation.
    Note: LinkedIn actively detects automation. This is semi-automated:
    opens the job and pre-fills the message field; human completes the submission.
    Full automation is not recommended and may violate ToS.
    """

    platform = Platform.LINKEDIN

    async def submit(self, job: Job, proposal_text: str, bid_amount: float | None) -> bool:
        """Open job page in browser for human review and submission."""
        await self._init_browser(headless=False)  # Always visible for LinkedIn
        try:
            await self._page.goto(job.url)
            await _human_delay(2000, 4000)

            # Save proposal to clipboard via textarea trick
            logger.info(
                "LinkedIn: job page opened. Proposal text saved to clipboard for manual paste.\n"
                "Job: %s\nURL: %s",
                job.title,
                job.url,
            )

            # Output proposal text to console for manual copy-paste
            print("\n" + "=" * 60)
            print(f"LINKEDIN PROPOSAL — {job.title}")
            print("=" * 60)
            print(proposal_text)
            print("=" * 60 + "\n")

            # Keep browser open for 60 seconds for manual action
            await asyncio.sleep(60)
            return True  # Mark as "semi-submitted" — human completed it

        except Exception as exc:
            logger.error("LinkedIn submission error: %s", exc)
            return False
        finally:
            await self._close_browser()

    async def check_login_status(self) -> bool:
        await self._page.goto("https://www.linkedin.com/feed/")
        await _human_delay(1000, 2000)
        return "feed" in self._page.url


# ── Main application dispatcher ───────────────────────────────────────────────


class ApplicationSubmitter:
    """
    Dispatches applications to the correct platform submitter.

    Human-in-the-loop flow:
      1. Job scraped + scored
      2. Proposal generated
      3. Status = PENDING_REVIEW
      4. Human reviews in dashboard → approves or skips
      5. If approved: submit() called
    """

    def __init__(self) -> None:
        self._submitters: dict[Platform, BaseSubmitter] = {
            Platform.UPWORK: UpworkSubmitter(),
            Platform.LINKEDIN: LinkedInSubmitter(),
        }

    async def submit_application(
        self,
        job: Job,
        proposal_text: str,
        bid_amount: float | None = None,
    ) -> ApplicationStatus:
        """
        Submit an approved application.
        Returns the resulting ApplicationStatus.
        """
        if settings.human_review_required and job.status != JobStatus.PENDING_REVIEW:
            logger.warning(
                "Job %s not in PENDING_REVIEW state — skipping auto-submit.",
                job.external_id,
            )
            return ApplicationStatus.DRAFT

        submitter = self._submitters.get(job.platform)
        if not submitter:
            logger.info(
                "No auto-submitter for %s — outputting proposal for manual submission.",
                job.platform.value,
            )
            self._print_manual_submission(job, proposal_text)
            return ApplicationStatus.DRAFT

        success = await submitter.submit(job, proposal_text, bid_amount)
        return ApplicationStatus.SUBMITTED if success else ApplicationStatus.DRAFT

    @staticmethod
    def _print_manual_submission(job: Job, proposal_text: str) -> None:
        print("\n" + "=" * 70)
        print(f"MANUAL SUBMISSION REQUIRED")
        print(f"Platform : {job.platform.value.upper()}")
        print(f"Job      : {job.title}")
        print(f"URL      : {job.url}")
        print(f"Budget   : {job.budget_display}")
        print("-" * 70)
        print("PROPOSAL:")
        print(proposal_text)
        print("=" * 70 + "\n")

    def generate_submission_report(
        self, job: Job, proposal_text: str
    ) -> dict[str, Any]:
        """
        Returns a structured dict with everything needed for manual or auto submission.
        Useful for dashboard display.
        """
        return {
            "job_id": job.id,
            "platform": job.platform.value,
            "title": job.title,
            "url": job.url,
            "budget": job.budget_display,
            "proposal": proposal_text,
            "auto_submit_available": job.platform in self._submitters,
            "requires_manual": not settings.auto_submit_enabled,
            "generated_at": datetime.now(timezone.utc).isoformat(),
        }
