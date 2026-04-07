"""Shared utility functions."""
from __future__ import annotations

import asyncio
import logging
import time
from functools import wraps
from typing import Callable, TypeVar

import httpx

logger = logging.getLogger(__name__)
T = TypeVar("T")


def retry_on_error(
    max_attempts: int = 3,
    delay: float = 2.0,
    backoff: float = 2.0,
    exceptions: tuple = (httpx.HTTPError, Exception),
):
    """Decorator: retry a function with exponential backoff."""
    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        @wraps(fn)
        def wrapper(*args, **kwargs):
            last_exc = None
            wait = delay
            for attempt in range(1, max_attempts + 1):
                try:
                    return fn(*args, **kwargs)
                except exceptions as exc:
                    last_exc = exc
                    if attempt < max_attempts:
                        logger.warning(
                            "%s attempt %d/%d failed: %s — retrying in %.1fs",
                            fn.__name__, attempt, max_attempts, exc, wait,
                        )
                        time.sleep(wait)
                        wait *= backoff
            raise last_exc  # type: ignore
        return wrapper
    return decorator


def send_webhook_notification(url: str, payload: dict) -> None:
    """POST a JSON payload to a Slack/Discord webhook URL."""
    if not url:
        return
    try:
        with httpx.Client(timeout=10) as client:
            client.post(url, json=payload)
    except Exception as exc:
        logger.warning("Webhook notification failed: %s", exc)


def notify_new_jobs(count: int, pending_review: int) -> None:
    from config import settings
    if not settings.webhook_url:
        return
    send_webhook_notification(
        settings.webhook_url,
        {
            "text": (
                f"🤖 Job Agent: Scraped {count} new jobs. "
                f"{pending_review} awaiting your review."
            )
        },
    )


def setup_logging(level: str = "INFO") -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # Reduce noise from third-party libraries
    for noisy in ("httpx", "httpcore", "playwright", "urllib3"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
