"""
Dynamic CV / portfolio tailoring engine.

For each job application, generates:
  1. A tailored plain-text CV summary (used in proposals)
  2. A short portfolio brief (top 3 relevant projects)
  3. An optional .docx CV file with the relevant sections emphasised
  4. An optional Loom video script

The engine uses Claude to re-order and re-word sections based on the job.
"""
from __future__ import annotations

import logging
from pathlib import Path

import anthropic

from config import settings
from core.knowledge_base import KnowledgeBase
from core.profile_data import (
    CASE_STUDIES,
    CV_SUMMARY_TEMPLATE,
    FREELANCER_NAME,
    HEADLINE,
    PROJECTS,
    RATES,
    SKILLS,
    TAGLINE,
    UNIQUE_SELLING_POINTS,
    YEARS_EXPERIENCE,
)

logger = logging.getLogger(__name__)

OUTPUT_DIR = Path(__file__).parent.parent / "output" / "cvs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


TAILORING_PROMPT = """\
You are helping a freelancer tailor their CV summary and portfolio brief for a specific job.

FREELANCER PROFILE:
Name: {name}
Headline: {headline}
Years of experience: {years}
Tagline: {tagline}

ALL SKILLS:
{all_skills}

ALL PROJECTS (titles + results):
{all_projects}

UNIQUE SELLING POINTS:
{usps}

JOB DESCRIPTION:
{job_description}

TASK: Generate two sections:

1. CV_SUMMARY (60–80 words):
   A tight professional summary that highlights skills and experience most relevant \
   to this specific job. Start with the most relevant skill/strength. \
   Do NOT use generic phrases like "results-driven" or "passionate about".

2. PORTFOLIO_BRIEF (3 projects):
   Select the 3 most relevant projects and write one sentence each: \
   what was built + the quantified result. Be specific.

Format your response EXACTLY like this (no other text):
CV_SUMMARY:
<the summary here>

PORTFOLIO_BRIEF:
- <project 1 sentence>
- <project 2 sentence>
- <project 3 sentence>
"""

LOOM_SCRIPT_PROMPT = """\
Write a 90-second Loom video script for a freelancer applying for this job:

JOB: {job_title}
DESCRIPTION EXCERPT: {description_excerpt}

Freelancer: {name}, website developer + AI automation specialist.
Most relevant project for this job: {top_project}

The script should:
1. Open by mentioning the client's specific goal (5 seconds)
2. Show empathy for their likely frustration (10 seconds)
3. Briefly explain the approach (30 seconds)
4. Reference the relevant past project and result (20 seconds)
5. Clear CTA to respond or book a call (10 seconds)

Format: narration text only, no stage directions. Conversational language. \
Under 200 words. First word cannot be "I".
"""


class CVTailoringEngine:
    """Generates tailored CV summaries and portfolio briefs per job."""

    def __init__(self) -> None:
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.kb = KnowledgeBase()

    # ── Public API ────────────────────────────────────────────────────────────

    def generate_tailored_cv_text(
        self, job_title: str, job_description: str
    ) -> tuple[str, str]:
        """
        Returns (cv_summary, portfolio_brief) as plain strings.
        """
        context = self.kb.build_context_for_job(f"{job_title} {job_description}")

        all_skills_text = "\n".join(
            f"{cat}: {', '.join(skills[:6])}"
            for cat, skills in SKILLS.items()
        )
        all_projects_text = "\n".join(
            f"- {p.title}: {p.results}" for p in PROJECTS
        )
        usps_text = "\n".join(f"- {u}" for u in UNIQUE_SELLING_POINTS)

        prompt = TAILORING_PROMPT.format(
            name=FREELANCER_NAME,
            headline=HEADLINE,
            years=YEARS_EXPERIENCE,
            tagline=TAGLINE,
            all_skills=all_skills_text,
            all_projects=all_projects_text,
            usps=usps_text,
            job_description=(job_description or "")[:3000],
        )

        response = self.client.messages.create(
            model=settings.claude_model,
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        raw = next(
            (b.text for b in response.content if b.type == "text"), ""
        )

        cv_summary, portfolio_brief = self._parse_tailored_output(raw)
        return cv_summary, portfolio_brief

    def generate_loom_script(
        self, job_title: str, job_description: str
    ) -> str:
        """Generate a 90-second Loom video script for the job."""
        projects = self.kb.find_relevant_projects(
            f"{job_title} {job_description}", top_k=1
        )
        top_project = (
            f"{projects[0][0].title}: {projects[0][0].results}"
            if projects
            else "a recent client project with measurable results"
        )

        prompt = LOOM_SCRIPT_PROMPT.format(
            job_title=job_title,
            description_excerpt=(job_description or "")[:500],
            name=FREELANCER_NAME,
            top_project=top_project,
        )

        response = self.client.messages.create(
            model=settings.claude_model,
            max_tokens=512,
            messages=[{"role": "user", "content": prompt}],
        )
        return next(
            (b.text for b in response.content if b.type == "text"), ""
        )

    def generate_docx_cv(
        self, job_title: str, job_description: str, output_filename: str | None = None
    ) -> Path | None:
        """
        Generate a tailored .docx CV file.
        Returns the path to the generated file, or None if python-docx unavailable.
        """
        try:
            from docx import Document  # type: ignore
            from docx.shared import Pt, RGBColor  # type: ignore
        except ImportError:
            logger.warning("python-docx not installed — skipping .docx generation.")
            return None

        cv_summary, portfolio_brief = self.generate_tailored_cv_text(
            job_title, job_description
        )
        relevant_projects = self.kb.find_relevant_projects(
            f"{job_title} {job_description}", top_k=3
        )
        relevant_skills = self.kb.get_relevant_skills(f"{job_title} {job_description}")

        doc = Document()
        self._apply_doc_styles(doc)

        # Header
        title_para = doc.add_heading(FREELANCER_NAME, level=1)
        doc.add_paragraph(HEADLINE)
        doc.add_paragraph(f"Experience: {YEARS_EXPERIENCE} years | Remote | Fast Turnaround")

        doc.add_heading("Summary", level=2)
        doc.add_paragraph(cv_summary)

        doc.add_heading("Relevant Skills", level=2)
        doc.add_paragraph(", ".join(relevant_skills[:15]))

        doc.add_heading("Selected Projects", level=2)
        for project, _ in relevant_projects:
            p = doc.add_paragraph()
            run = p.add_run(project.title)
            run.bold = True
            doc.add_paragraph(project.description[:250])
            result_para = doc.add_paragraph()
            result_para.add_run("Result: ").bold = True
            result_para.add_run(project.results)
            if project.testimonial:
                quote_para = doc.add_paragraph()
                quote_para.add_run(f'"{project.testimonial}"').italic = True

        doc.add_heading("Portfolio Brief", level=2)
        for line in portfolio_brief.split("\n"):
            if line.strip():
                doc.add_paragraph(line.strip(), style="List Bullet")

        # Save
        safe_title = "".join(c for c in job_title[:30] if c.isalnum() or c in " -_")
        filename = output_filename or f"cv_{safe_title.replace(' ', '_')}.docx"
        path = OUTPUT_DIR / filename
        doc.save(str(path))
        logger.info("CV saved: %s", path)
        return path

    # ── Private helpers ────────────────────────────────────────────────────────

    @staticmethod
    def _parse_tailored_output(raw: str) -> tuple[str, str]:
        """Parse the structured response into (cv_summary, portfolio_brief)."""
        cv_summary = ""
        portfolio_brief = ""

        if "CV_SUMMARY:" in raw and "PORTFOLIO_BRIEF:" in raw:
            parts = raw.split("PORTFOLIO_BRIEF:")
            cv_part = parts[0].replace("CV_SUMMARY:", "").strip()
            brief_part = parts[1].strip()
            cv_summary = cv_part
            portfolio_brief = brief_part
        else:
            # Fallback: treat whole response as summary
            cv_summary = raw.strip()
            portfolio_brief = "See attached portfolio for project details."

        return cv_summary, portfolio_brief

    @staticmethod
    def _apply_doc_styles(doc) -> None:
        """Apply minimal styling to the Word document."""
        try:
            from docx.shared import Pt  # type: ignore
            style = doc.styles["Normal"]
            style.font.name = "Calibri"
            style.font.size = Pt(11)
        except Exception:
            pass
