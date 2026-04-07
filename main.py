"""
AI Job Application Agent — Main Orchestrator

Commands:
  python main.py scrape        – scrape jobs from all platforms
  python main.py generate      – generate proposals for filtered jobs
  python main.py dashboard     – open the interactive review dashboard
  python main.py run           – full cycle: scrape → score → generate → dashboard
  python main.py submit        – submit all approved applications
  python main.py demo          – demo: generate one proposal for a test job

Environment:
  Copy .env.example → .env and fill in your API keys and credentials.
"""
from __future__ import annotations

import asyncio
import logging
import sys
from datetime import datetime, timezone

import click
from rich.console import Console

from config import settings
from core.database import (
    Job,
    JobStatus,
    Platform,
    Proposal,
    get_jobs_pending_review,
    get_session,
    init_db,
    upsert_job,
)
from utils.helpers import notify_new_jobs, setup_logging

console = Console()
logger = logging.getLogger(__name__)


# ── Core pipeline functions ───────────────────────────────────────────────────


def run_scrape_cycle(session) -> int:
    """Scrape all platforms, deduplicate, and save to DB. Returns new job count."""
    from agents.job_scraper import JobScraper

    console.print("[cyan]Starting job scrape...[/]")
    scraper = JobScraper()

    try:
        raw_jobs = scraper.scrape_all(max_per_platform=30)
    finally:
        scraper.close()

    new_count = 0
    for job_data in raw_jobs:
        job, is_new = upsert_job(session, job_data)
        if is_new:
            new_count += 1
            job.status = JobStatus.FILTERED

    session.commit()
    console.print(
        f"[green]Scraped {len(raw_jobs)} jobs — {new_count} new.[/]"
    )
    return new_count


def run_scoring_cycle(session) -> int:
    """Score all FILTERED jobs for relevance. Returns number scored."""
    from agents.proposal_generator import ProposalGenerator

    jobs = (
        session.query(Job)
        .filter(Job.status == JobStatus.FILTERED)
        .limit(50)
        .all()
    )

    if not jobs:
        console.print("[dim]No jobs to score.[/]")
        return 0

    console.print(f"[cyan]Scoring {len(jobs)} jobs...[/]")
    generator = ProposalGenerator()
    scored = 0

    for job in jobs:
        try:
            score, reason, worth_applying = generator.score_job_relevance(
                job.title, job.description or ""
            )
            job.relevance_score = score
            job.relevance_reason = reason
            job.status = (
                JobStatus.SCORED if worth_applying and score >= 0.5
                else JobStatus.SKIPPED
            )
            scored += 1
        except Exception as exc:
            logger.warning("Scoring failed for job %s: %s", job.external_id, exc)

    session.commit()
    console.print(f"[green]Scored {scored} jobs.[/]")
    return scored


def run_proposal_generation(session) -> int:
    """Generate proposals for SCORED jobs above threshold. Returns count."""
    from agents.proposal_generator import ProposalGenerator

    jobs = (
        session.query(Job)
        .filter(Job.status == JobStatus.SCORED)
        .filter(Job.relevance_score >= 0.6)
        .order_by(Job.relevance_score.desc())
        .limit(settings.max_daily_applications)
        .all()
    )

    if not jobs:
        console.print("[dim]No jobs ready for proposal generation.[/]")
        return 0

    console.print(f"[cyan]Generating proposals for {len(jobs)} jobs...[/]")
    generator = ProposalGenerator()
    generated = 0

    for job in jobs:
        try:
            result = generator.generate_proposal(
                job_title=job.title,
                job_description=job.description or "",
                platform=job.platform.value,
                budget_display=job.budget_display,
            )

            proposal = Proposal(
                job_id=job.id,
                version=1,
                text=result.text,
                hook=result.hook,
                tone=settings.proposal_tone,
                ab_variant=result.ab_variant,
                tokens_used=result.tokens_used,
                model=result.model,
            )
            session.add(proposal)

            job.relevance_score = result.relevance_score
            job.status = JobStatus.PENDING_REVIEW
            generated += 1

            console.print(f"  [green]✓[/] {job.title[:60]}")

        except Exception as exc:
            logger.error(
                "Proposal generation failed for job %s: %s", job.external_id, exc
            )

    session.commit()
    console.print(f"[green]Generated {generated} proposals.[/]")
    return generated


def run_submission_cycle(session) -> int:
    """Submit all APPROVED applications. Returns count submitted."""
    from agents.auto_submitter import ApplicationSubmitter
    from core.database import Application, ApplicationStatus

    approved_apps = (
        session.query(Application)
        .filter(Application.status == ApplicationStatus.APPROVED)
        .limit(10)
        .all()
    )

    if not approved_apps:
        console.print("[dim]No approved applications to submit.[/]")
        return 0

    submitter = ApplicationSubmitter()
    submitted = 0

    for app in approved_apps:
        job = app.job
        proposal = app.proposal
        if not proposal:
            continue

        console.print(f"[cyan]Submitting: {job.title[:50]}...[/]")

        try:
            # Generate submission report (for manual review)
            report = submitter.generate_submission_report(job, proposal.text)

            if settings.auto_submit_enabled:
                status = asyncio.run(
                    submitter.submit_application(job, proposal.text)
                )
            else:
                # Print for manual submission
                submitter._print_manual_submission(job, proposal.text)
                status = ApplicationStatus.SUBMITTED

            app.status = status
            if status == ApplicationStatus.SUBMITTED:
                app.submitted_at = datetime.now(timezone.utc)
                job.status = JobStatus.SUBMITTED
                submitted += 1
                console.print(f"  [green]✓ Submitted[/]")
            else:
                console.print(f"  [yellow]Queued for manual submission[/]")

        except Exception as exc:
            logger.error("Submission failed for %s: %s", job.external_id, exc)

    session.commit()
    return submitted


# ── CLI commands ──────────────────────────────────────────────────────────────


@click.group()
@click.option("--verbose", "-v", is_flag=True, help="Enable verbose logging")
def cli(verbose: bool) -> None:
    """AI Job Application Agent — automates finding and applying for freelance jobs."""
    setup_logging("DEBUG" if verbose else "INFO")
    init_db()


@cli.command()
def scrape() -> None:
    """Scrape jobs from all platforms."""
    session = get_session()
    try:
        count = run_scrape_cycle(session)
        pending = len(get_jobs_pending_review(session))
        notify_new_jobs(count, pending)
    finally:
        session.close()


@cli.command()
def generate() -> None:
    """Score and generate proposals for new jobs."""
    session = get_session()
    try:
        run_scoring_cycle(session)
        run_proposal_generation(session)
    finally:
        session.close()


@cli.command()
def submit() -> None:
    """Submit all approved applications."""
    session = get_session()
    try:
        run_submission_cycle(session)
    finally:
        session.close()


@cli.command()
def dashboard() -> None:
    """Open the interactive review dashboard."""
    from dashboard.cli_dashboard import run_dashboard
    run_dashboard()


@cli.command()
def run() -> None:
    """Full cycle: scrape → score → generate proposals → open dashboard."""
    session = get_session()
    try:
        console.rule("[bold cyan]Job Application Agent — Full Cycle[/]")

        new_jobs = run_scrape_cycle(session)
        if new_jobs > 0:
            run_scoring_cycle(session)
            run_proposal_generation(session)

        pending = len(get_jobs_pending_review(session))
        notify_new_jobs(new_jobs, pending)

        if pending > 0:
            console.print(
                f"\n[yellow bold]{pending} proposals ready for your review.[/]"
            )
            from dashboard.cli_dashboard import run_dashboard
            run_dashboard()
        else:
            console.print("\n[green]All done. No proposals pending review.[/]")

    finally:
        session.close()


@cli.command()
@click.option("--title", default="Build a modern business website with lead gen automation",
              help="Job title to test with")
@click.option("--description", default=(
    "We are a small plumbing company looking for someone to redesign our website. "
    "We need a modern, mobile-friendly site that converts visitors into leads. "
    "We also want some automation to follow up with leads automatically. "
    "Budget: $1,500-$3,000 fixed price."
), help="Job description to test with")
@click.option("--platform", default="upwork", help="Platform name")
def demo(title: str, description: str, platform: str) -> None:
    """Generate a demo proposal for a test job (no API calls to platforms)."""
    from agents.proposal_generator import ProposalGenerator
    from agents.cv_tailoring import CVTailoringEngine

    console.rule("[bold cyan]Demo: Proposal Generation[/]")
    console.print(f"[bold]Job:[/] {title}")
    console.print(f"[bold]Description:[/] {description[:200]}...\n")

    console.print("[cyan]Generating proposal (using Claude with adaptive thinking)...[/]")

    gen = ProposalGenerator()
    result = gen.generate_proposal(
        job_title=title,
        job_description=description,
        platform=platform,
        budget_display="$1,500-$3,000",
    )

    from rich.panel import Panel
    console.print(
        Panel(
            result.text,
            title=f"[bold green]Generated Proposal (Variant {result.ab_variant})[/]",
            border_style="green",
        )
    )

    console.print(f"\n[dim]Relevance score: {result.relevance_score:.2f} — {result.relevance_reason}[/]")
    console.print(f"[dim]Tokens used: {result.tokens_used} | Model: {result.model}[/]")

    console.print("\n[cyan]Generating tailored CV summary...[/]")
    cv_engine = CVTailoringEngine()
    cv_summary, portfolio_brief = cv_engine.generate_tailored_cv_text(title, description)

    from rich.panel import Panel
    console.print(Panel(cv_summary, title="[bold]Tailored CV Summary[/]", border_style="blue"))
    console.print(Panel(portfolio_brief, title="[bold]Portfolio Brief[/]", border_style="blue"))


@cli.command()
def status() -> None:
    """Show current pipeline status."""
    from rich.panel import Panel
    from dashboard.cli_dashboard import render_stats_panel, render_jobs_table

    session = get_session()
    try:
        console.print(render_stats_panel(session))

        pending = get_jobs_pending_review(session)
        if pending:
            console.print(render_jobs_table(pending[:10], "Jobs Pending Review"))
        else:
            console.print("\n[dim]No jobs pending review.[/]")
    finally:
        session.close()


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    cli()
