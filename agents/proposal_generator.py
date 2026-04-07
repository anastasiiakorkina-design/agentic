"""
AI-powered proposal generator using Claude with adaptive thinking.

Each proposal follows the structure:
  1. Hook         – first 2 lines that grab attention
  2. Understanding – show you understand the client's real problem
  3. Solution      – your specific approach
  4. Social proof  – relevant project/result
  5. CTA           – clear next step

Features:
  - Adaptive thinking for nuanced personalisation
  - Streaming for long proposals
  - A/B variant generation (different hooks/tones)
  - Relevance scoring for jobs
  - Human-readable tone (never robotic)
"""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass

import anthropic

from config import settings
from core.knowledge_base import KnowledgeBase
from core.profile_data import FREELANCER_NAME, RATES

logger = logging.getLogger(__name__)


@dataclass
class GeneratedProposal:
    text: str
    hook: str
    ab_variant: str
    tokens_used: int
    model: str
    relevance_score: float
    relevance_reason: str


# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = f"""\
You are a world-class freelance proposal writer specialising in website development \
and AI automation for small-to-medium businesses. You write on behalf of {FREELANCER_NAME}.

RULES (never break these):
1. First 2 lines must be a HOOK — do not start with "I" or the freelancer's name.
   Start by addressing the client's specific pain point or goal.
2. Show genuine understanding of their problem — reference specifics from their job post.
3. Explain the SOLUTION clearly (what you'll do, not just what you know).
4. Include ONE concrete result from a past project (numbers preferred).
5. End with a single, low-friction CTA (e.g., "Happy to jump on a quick call" or \
   "Can I send you a quick Loom walkthrough?").
6. Keep the tone: confident, warm, direct. Never robotic. Never sycophantic.
7. Length: 200–350 words. Clients skim — every sentence must earn its place.
8. No bullet points — flowing paragraphs only.
9. Never start sentences with "I am" — use active constructions.
10. Never include generic phrases like "I am a seasoned professional", \
    "I have extensive experience", or "I am the perfect candidate".

TONE VARIATIONS:
- conservative: formal, precise, more corporate tone
- balanced: warm-professional, like a trusted expert
- aggressive: bold, direct, emphasises urgency and results
"""

# ── Proposal prompt template ──────────────────────────────────────────────────

PROPOSAL_PROMPT = """\
Write a freelance proposal for the following job.

JOB DETAILS:
Title: {title}
Platform: {platform}
Budget: {budget}
Description:
{description}

MY PROFILE CONTEXT (use this to personalise):
Tagline: {tagline}
Relevant Skills: {skills}
Most Relevant Projects:
{projects}
Case Study (use if highly relevant):
{case_study}
Unique Selling Points:
{usps}

VARIANT: {variant_instruction}

TONE: {tone}

Write the proposal now. Start directly with the hook — no preamble, no "Here is the proposal:".
"""

VARIANT_INSTRUCTIONS = {
    "A": (
        "Standard variant. Lead with the client's pain point. "
        "Use a specific result number in the hook."
    ),
    "B": (
        "Pattern-interrupt variant. Start with a surprising insight or question "
        "that most freelancers wouldn't think of. Challenge a common assumption."
    ),
    "C": (
        "Social proof-first variant. Lead with the most relevant past result, "
        "then tie it directly to this client's situation."
    ),
}

# ── Relevance scoring prompt ──────────────────────────────────────────────────

RELEVANCE_PROMPT = """\
Score how well this job matches a website developer + AI automation specialist \
who focuses on small-medium businesses.

JOB: {title}
DESCRIPTION: {description}

Target skills: {target_keywords}
Exclude keywords: {exclude_keywords}

Respond with JSON only, no explanation outside the JSON:
{{
  "score": <0.0 to 1.0>,
  "reason": "<one sentence explaining the score>",
  "worth_applying": <true|false>,
  "estimated_budget_fit": "<low|medium|high>"
}}
"""


class ProposalGenerator:
    """Generates tailored proposals and scores job relevance using Claude."""

    def __init__(self) -> None:
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key)
        self.kb = KnowledgeBase()

    # ── Public API ────────────────────────────────────────────────────────────

    def score_job_relevance(
        self, title: str, description: str
    ) -> tuple[float, str, bool]:
        """
        Return (score 0–1, reason, worth_applying).
        Uses a fast non-thinking call for batch scoring.
        """
        try:
            prompt = RELEVANCE_PROMPT.format(
                title=title,
                description=(description or "")[:3000],
                target_keywords=", ".join(settings.target_keywords[:10]),
                exclude_keywords=", ".join(settings.exclude_keywords),
            )
            response = self.client.messages.create(
                model=settings.claude_model,
                max_tokens=256,
                messages=[{"role": "user", "content": prompt}],
            )
            raw = response.content[0].text.strip()
            # Strip markdown code fences if present
            raw = raw.strip("```json").strip("```").strip()
            data = json.loads(raw)
            return (
                float(data.get("score", 0.5)),
                data.get("reason", ""),
                bool(data.get("worth_applying", True)),
            )
        except Exception as exc:
            logger.warning("Relevance scoring failed: %s", exc)
            return 0.5, "Scoring unavailable", True

    def generate_proposal(
        self,
        job_title: str,
        job_description: str,
        platform: str,
        budget_display: str = "N/A",
        tone: str | None = None,
        variant: str = "A",
    ) -> GeneratedProposal:
        """
        Generate a personalised proposal using Claude with adaptive thinking.
        Returns a GeneratedProposal dataclass.
        """
        tone = tone or settings.proposal_tone
        context = self.kb.build_context_for_job(
            f"{job_title} {job_description}"
        )

        projects_text = self._format_projects(context["relevant_projects"])
        case_study_text = self._format_case_study(context.get("case_studies", []))
        usps_text = "\n".join(f"- {p}" for p in context["unique_selling_points"])

        prompt = PROPOSAL_PROMPT.format(
            title=job_title,
            platform=platform,
            budget=budget_display,
            description=(job_description or "")[:4000],
            tagline=context["tagline"],
            skills=", ".join(context["relevant_skills"][:10]),
            projects=projects_text,
            case_study=case_study_text,
            usps=usps_text,
            variant_instruction=VARIANT_INSTRUCTIONS.get(variant, VARIANT_INSTRUCTIONS["A"]),
            tone=tone,
        )

        logger.info("Generating proposal variant %s for '%s'...", variant, job_title[:50])

        # Use adaptive thinking for nuanced personalisation
        full_text = ""
        tokens_used = 0
        with self.client.messages.stream(
            model=settings.claude_model,
            max_tokens=2048,
            thinking={"type": "adaptive"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            for event in stream:
                if event.type == "content_block_delta":
                    if event.delta.type == "text_delta":
                        full_text += event.delta.text

            final = stream.get_final_message()
            tokens_used = (
                final.usage.input_tokens + final.usage.output_tokens
                if final.usage
                else 0
            )

        hook = self._extract_hook(full_text)
        score, reason, _ = self.score_job_relevance(job_title, job_description)

        return GeneratedProposal(
            text=full_text.strip(),
            hook=hook,
            ab_variant=variant,
            tokens_used=tokens_used,
            model=settings.claude_model,
            relevance_score=score,
            relevance_reason=reason,
        )

    def generate_all_variants(
        self,
        job_title: str,
        job_description: str,
        platform: str,
        budget_display: str = "N/A",
    ) -> list[GeneratedProposal]:
        """Generate A/B/C variants for a job. Use for A/B testing."""
        return [
            self.generate_proposal(
                job_title, job_description, platform, budget_display, variant=v
            )
            for v in ("A", "B", "C")
        ]

    def improve_proposal_from_feedback(
        self,
        original_proposal: str,
        feedback: str,
        job_description: str,
    ) -> str:
        """
        Refine a proposal based on feedback (e.g., 'make it shorter',
        'be more specific about the chatbot part', 'less formal').
        """
        prompt = f"""\
Here is an existing proposal:

---
{original_proposal}
---

Job description:
{job_description[:2000]}

User feedback / requested changes:
{feedback}

Rewrite the proposal incorporating the feedback. Keep everything that works; \
only change what the feedback addresses. Output the improved proposal only.
"""
        response = self.client.messages.create(
            model=settings.claude_model,
            max_tokens=1500,
            thinking={"type": "adaptive"},
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": prompt}],
        )
        return next(
            (b.text for b in response.content if b.type == "text"), original_proposal
        )

    # ── Private helpers ───────────────────────────────────────────────────────

    @staticmethod
    def _format_projects(projects: list[dict]) -> str:
        lines = []
        for i, p in enumerate(projects, 1):
            lines.append(
                f"Project {i}: {p['title']}\n"
                f"  Description: {p['description'][:300]}\n"
                f"  Results: {p['results']}\n"
                + (f"  Testimonial: \"{p['testimonial']}\"\n" if p.get("testimonial") else "")
            )
        return "\n".join(lines) or "No specific project retrieved."

    @staticmethod
    def _format_case_study(case_studies: list[dict]) -> str:
        if not case_studies:
            return "N/A"
        c = case_studies[0]
        return (
            f"Title: {c['title']}\n"
            f"Challenge: {c['challenge'][:300]}\n"
            f"Solution: {c['solution'][:300]}\n"
            f"Results: {c['results']}"
        )

    @staticmethod
    def _extract_hook(proposal_text: str) -> str:
        """Extract first 1–2 sentences as the hook."""
        sentences = proposal_text.split(". ")
        return ". ".join(sentences[:2]).strip()
