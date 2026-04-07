"""
Rich terminal dashboard for the job application agent.

Screens:
  1. Overview   – stats summary (jobs found, applied, reply rate)
  2. Review     – approve / edit / skip pending proposals
  3. Pipeline   – all applications with status
  4. A/B Report – which proposal variant gets most replies
  5. Settings   – toggle auto-submit, adjust filters

Usage:
  python -m dashboard.cli_dashboard
  or called from main.py
"""
from __future__ import annotations

import asyncio
import textwrap
from datetime import datetime, timezone
from typing import Any

import questionary  # type: ignore
from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.live import Live
from rich.panel import Panel
from rich.prompt import Confirm, Prompt
from rich.table import Table
from rich.text import Text

from config import settings
from core.database import (
    Application,
    ApplicationStatus,
    Job,
    JobStatus,
    Platform,
    Proposal,
    get_applications_today,
    get_jobs_pending_review,
    get_reply_rate,
    get_session,
)

console = Console()


# ── Formatters ────────────────────────────────────────────────────────────────

PLATFORM_COLORS = {
    Platform.UPWORK: "green",
    Platform.LINKEDIN: "blue",
    Platform.FIVERR: "cyan",
    Platform.FREELANCER: "yellow",
    Platform.PEOPLEPERHOUR: "magenta",
    Platform.OTHER: "white",
}

STATUS_COLORS = {
    ApplicationStatus.DRAFT: "dim",
    ApplicationStatus.APPROVED: "yellow",
    ApplicationStatus.SUBMITTED: "blue",
    ApplicationStatus.VIEWED: "cyan",
    ApplicationStatus.SHORTLISTED: "green",
    ApplicationStatus.REJECTED: "red",
    ApplicationStatus.HIRED: "bold green",
}

JOB_STATUS_COLORS = {
    JobStatus.NEW: "dim",
    JobStatus.FILTERED: "white",
    JobStatus.SCORED: "cyan",
    JobStatus.PENDING_REVIEW: "yellow bold",
    JobStatus.PROPOSAL_READY: "blue",
    JobStatus.SUBMITTED: "green",
    JobStatus.WON: "bold green",
    JobStatus.LOST: "red",
    JobStatus.SKIPPED: "dim",
}


def _platform_badge(platform: Platform) -> Text:
    color = PLATFORM_COLORS.get(platform, "white")
    return Text(f" {platform.value.upper()} ", style=f"bold {color} on black")


# ── Stats panel ───────────────────────────────────────────────────────────────


def render_stats_panel(session) -> Panel:
    from sqlalchemy import func
    from core.database import Job, Application, JobStatus, ApplicationStatus

    total_jobs = session.query(func.count(Job.id)).scalar() or 0
    pending_review = (
        session.query(func.count(Job.id))
        .filter(Job.status == JobStatus.PENDING_REVIEW)
        .scalar() or 0
    )
    submitted = (
        session.query(func.count(Application.id))
        .filter(Application.status == ApplicationStatus.SUBMITTED)
        .scalar() or 0
    )
    hired = (
        session.query(func.count(Application.id))
        .filter(Application.status == ApplicationStatus.HIRED)
        .scalar() or 0
    )
    apps_today = get_applications_today(session)
    reply_rate = get_reply_rate(session)

    table = Table(box=None, padding=(0, 2))
    table.add_column("Metric", style="bold")
    table.add_column("Value", style="cyan")

    table.add_row("Jobs scraped (total)", str(total_jobs))
    table.add_row("Pending your review", f"[yellow bold]{pending_review}[/]")
    table.add_row("Applications sent", str(submitted))
    table.add_row("Applications today", f"{apps_today} / {settings.max_daily_applications}")
    table.add_row("Reply rate", f"[green]{reply_rate}%[/]")
    table.add_row("Contracts won", f"[bold green]{hired}[/]")

    return Panel(
        table,
        title="[bold cyan]Job Application Agent — Overview[/]",
        border_style="cyan",
    )


# ── Jobs table ─────────────────────────────────────────────────────────────────


def render_jobs_table(jobs: list[Job], title: str = "Jobs") -> Table:
    table = Table(
        title=title,
        box=box.ROUNDED,
        highlight=True,
        show_lines=True,
    )
    table.add_column("#", width=4)
    table.add_column("Platform", width=12)
    table.add_column("Title", width=40, no_wrap=False)
    table.add_column("Budget", width=14)
    table.add_column("Score", width=8)
    table.add_column("Status", width=18)
    table.add_column("Posted", width=14)

    for i, job in enumerate(jobs, 1):
        color = PLATFORM_COLORS.get(job.platform, "white")
        status_color = JOB_STATUS_COLORS.get(job.status, "white")
        score_text = (
            f"[green]{job.relevance_score:.2f}[/]"
            if job.relevance_score and job.relevance_score >= 0.7
            else f"[yellow]{job.relevance_score:.2f}[/]"
            if job.relevance_score
            else "—"
        )

        posted = ""
        if job.posted_at:
            delta = datetime.now(timezone.utc) - job.posted_at
            hours = int(delta.total_seconds() // 3600)
            posted = f"{hours}h ago"

        table.add_row(
            str(i),
            f"[{color}]{job.platform.value}[/]",
            job.title[:40],
            job.budget_display,
            score_text,
            f"[{status_color}]{job.status.value}[/]",
            posted,
        )
    return table


# ── Review workflow ───────────────────────────────────────────────────────────


def review_pending_jobs(session) -> None:
    """Interactive review loop for pending proposals."""
    jobs = get_jobs_pending_review(session)

    if not jobs:
        console.print("\n[green]No jobs pending review.[/] Run the scraper to fetch new jobs.\n")
        return

    console.print(f"\n[yellow bold]{len(jobs)} job(s) pending your review.[/]\n")

    for i, job in enumerate(jobs, 1):
        console.rule(f"[bold]Job {i}/{len(jobs)}")
        _display_job_detail(job, session)

        action = questionary.select(
            "What do you want to do?",
            choices=[
                "✅ Approve & Queue for submission",
                "✏️  Edit proposal before approving",
                "🔄 Regenerate proposal",
                "⏭️  Skip (apply later)",
                "🚫 Reject (not relevant)",
                "🛑 Stop reviewing",
            ],
        ).ask()

        if action is None or "Stop" in action:
            break
        elif "Approve" in action:
            _approve_job(job, session)
        elif "Edit" in action:
            _edit_proposal(job, session)
        elif "Regenerate" in action:
            _regenerate_proposal(job, session)
        elif "Skip" in action:
            job.status = JobStatus.SKIPPED
            session.commit()
            console.print("[yellow]Skipped.[/]")
        elif "Reject" in action:
            job.status = JobStatus.SKIPPED
            session.commit()
            console.print("[red]Marked as not relevant.[/]")


def _display_job_detail(job: Job, session) -> None:
    """Print full job details and proposal to console."""
    platform_color = PLATFORM_COLORS.get(job.platform, "white")

    console.print(
        Panel(
            f"[bold]{job.title}[/]\n"
            f"[{platform_color}]{job.platform.value.upper()}[/] | "
            f"Budget: [cyan]{job.budget_display}[/] | "
            f"Score: [green]{job.relevance_score:.2f}[/] | "
            f"URL: [link={job.url}]{job.url[:60]}[/link]\n\n"
            f"[dim]{job.relevance_reason or ''}[/dim]",
            title="Job Details",
            border_style="blue",
        )
    )

    if job.description:
        desc = textwrap.fill(job.description[:800], width=80)
        console.print(Panel(desc, title="Job Description (excerpt)", border_style="dim"))

    # Show latest proposal
    proposal = (
        session.query(Proposal)
        .filter_by(job_id=job.id)
        .order_by(Proposal.version.desc())
        .first()
    )
    if proposal:
        console.print(
            Panel(
                proposal.text,
                title=f"[bold]Proposal (Variant {proposal.ab_variant})[/]",
                border_style="green",
            )
        )
    else:
        console.print("[yellow]No proposal generated yet.[/]")


def _approve_job(job: Job, session) -> None:
    job.status = JobStatus.SUBMITTED
    proposal = (
        session.query(Proposal)
        .filter_by(job_id=job.id)
        .order_by(Proposal.version.desc())
        .first()
    )
    if proposal:
        from core.database import Application, ApplicationStatus
        app = Application(
            job_id=job.id,
            proposal_id=proposal.id,
            status=ApplicationStatus.APPROVED,
        )
        session.add(app)
    session.commit()
    console.print("[green bold]Approved! Queued for submission.[/]")


def _edit_proposal(job: Job, session) -> None:
    proposal = (
        session.query(Proposal)
        .filter_by(job_id=job.id)
        .order_by(Proposal.version.desc())
        .first()
    )
    if not proposal:
        console.print("[red]No proposal to edit.[/]")
        return

    console.print("\nCurrent proposal:\n")
    console.print(proposal.text)
    console.print("\n[yellow]Enter your edited proposal (paste and press Enter twice to finish):[/]")

    lines = []
    while True:
        try:
            line = input()
            if line == "" and lines and lines[-1] == "":
                break
            lines.append(line)
        except EOFError:
            break

    new_text = "\n".join(lines[:-1]).strip()
    if new_text:
        new_proposal = Proposal(
            job_id=job.id,
            version=(proposal.version or 1) + 1,
            text=new_text,
            hook=new_text[:100],
            tone="manual_edit",
            ab_variant=proposal.ab_variant,
            model="manual",
        )
        session.add(new_proposal)
        session.commit()
        console.print("[green]Proposal updated.[/]")
        _approve_job(job, session)


def _regenerate_proposal(job: Job, session) -> None:
    feedback = Prompt.ask("What should be different? (e.g., 'shorter', 'more specific')")
    console.print("[yellow]Regenerating...[/]")

    from agents.proposal_generator import ProposalGenerator
    gen = ProposalGenerator()

    old_proposal = (
        session.query(Proposal)
        .filter_by(job_id=job.id)
        .order_by(Proposal.version.desc())
        .first()
    )

    if old_proposal and feedback:
        new_text = gen.improve_proposal_from_feedback(
            old_proposal.text, feedback, job.description or ""
        )
    else:
        result = gen.generate_proposal(
            job.title, job.description or "", job.platform.value,
            job.budget_display
        )
        new_text = result.text

    version = (old_proposal.version if old_proposal else 0) + 1
    new_proposal = Proposal(
        job_id=job.id,
        version=version,
        text=new_text,
        hook=new_text[:100],
        tone=settings.proposal_tone,
        ab_variant="A",
        model=settings.claude_model,
    )
    session.add(new_proposal)
    session.commit()
    console.print("[green]Proposal regenerated.[/]")
    _display_job_detail(job, session)


# ── Pipeline view ─────────────────────────────────────────────────────────────


def render_pipeline(session) -> None:
    apps = (
        session.query(Application)
        .order_by(Application.last_updated.desc())
        .limit(50)
        .all()
    )

    table = Table(
        title="Application Pipeline",
        box=box.ROUNDED,
        highlight=True,
    )
    table.add_column("Job Title", width=40)
    table.add_column("Platform", width=12)
    table.add_column("Budget", width=14)
    table.add_column("Status", width=16)
    table.add_column("Submitted", width=16)
    table.add_column("Response", width=10)

    for app in apps:
        job = app.job
        status_color = STATUS_COLORS.get(app.status, "white")
        platform_color = PLATFORM_COLORS.get(job.platform, "white")

        submitted = ""
        if app.submitted_at:
            delta = datetime.now(timezone.utc) - app.submitted_at
            hours = int(delta.total_seconds() // 3600)
            submitted = f"{hours}h ago"

        table.add_row(
            job.title[:40],
            f"[{platform_color}]{job.platform.value}[/]",
            job.budget_display,
            f"[{status_color}]{app.status.value}[/]",
            submitted,
            "✅" if app.response_received else "—",
        )

    console.print(table)


# ── A/B report ────────────────────────────────────────────────────────────────


def render_ab_report(session) -> None:
    from sqlalchemy import func
    from core.database import Application, Proposal

    results = (
        session.query(
            Proposal.ab_variant,
            func.count(Application.id).label("total"),
            func.sum(
                (Application.response_received == True).cast(func.Integer)
            ).label("responses"),
        )
        .join(Application, Application.proposal_id == Proposal.id)
        .group_by(Proposal.ab_variant)
        .all()
    )

    table = Table(
        title="A/B Proposal Variant Performance",
        box=box.ROUNDED,
    )
    table.add_column("Variant", width=10)
    table.add_column("Applications", width=14)
    table.add_column("Responses", width=12)
    table.add_column("Reply Rate", width=12)

    for row in results:
        rate = (row.responses or 0) / row.total * 100 if row.total else 0
        color = "green" if rate >= 15 else "yellow" if rate >= 8 else "red"
        table.add_row(
            f"Variant {row.ab_variant}",
            str(row.total),
            str(row.responses or 0),
            f"[{color}]{rate:.1f}%[/]",
        )

    if not results:
        console.print("[dim]No A/B data yet. Apply to more jobs.[/]")
    else:
        console.print(table)


# ── Main dashboard entry ──────────────────────────────────────────────────────


def run_dashboard() -> None:
    session = get_session()
    try:
        while True:
            console.clear()
            console.print(render_stats_panel(session))
            console.print("")

            choice = questionary.select(
                "What would you like to do?",
                choices=[
                    "🔍 Review pending proposals",
                    "📋 View application pipeline",
                    "📊 A/B variant report",
                    "🚀 Run job scraper now",
                    "✏️  View jobs table",
                    "🚪 Exit",
                ],
            ).ask()

            if choice is None or "Exit" in choice:
                break
            elif "Review pending" in choice:
                review_pending_jobs(session)
            elif "pipeline" in choice:
                render_pipeline(session)
                input("\nPress Enter to continue...")
            elif "A/B" in choice:
                render_ab_report(session)
                input("\nPress Enter to continue...")
            elif "Run job scraper" in choice:
                console.print("[yellow]Starting scraper...[/]")
                from main import run_scrape_cycle
                run_scrape_cycle(session)
            elif "View jobs table" in choice:
                from core.database import Job
                jobs = session.query(Job).order_by(Job.scraped_at.desc()).limit(30).all()
                console.print(render_jobs_table(jobs, "Recent Jobs"))
                input("\nPress Enter to continue...")

    finally:
        session.close()


if __name__ == "__main__":
    run_dashboard()
