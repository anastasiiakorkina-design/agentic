"""
Knowledge base with semantic search over your profile, projects, and case studies.

Uses sentence-transformers for local embeddings (no external API needed).
Falls back to TF-IDF keyword matching if transformers aren't available.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import numpy as np

from core.profile_data import (
    CASE_STUDIES,
    PROJECTS,
    SKILLS,
    TAGLINE,
    UNIQUE_SELLING_POINTS,
    CaseStudy,
    Project,
)

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

CACHE_PATH = Path(__file__).parent.parent / ".kb_cache.json"


class KnowledgeBase:
    """Semantic search over your portfolio and profile data."""

    def __init__(self, use_embeddings: bool = True):
        self._encoder = None
        self._use_embeddings = use_embeddings
        self._project_texts: list[str] = []
        self._project_embeddings: np.ndarray | None = None
        self._case_study_texts: list[str] = []
        self._case_study_embeddings: np.ndarray | None = None

        self._build_index()

    # ── Build ────────────────────────────────────────────────────────────────

    def _build_index(self) -> None:
        self._project_texts = [self._project_to_text(p) for p in PROJECTS]
        self._case_study_texts = [self._case_study_to_text(c) for c in CASE_STUDIES]

        if self._use_embeddings:
            try:
                self._encoder = self._load_encoder()
                if self._encoder:
                    logger.info("Building semantic embeddings...")
                    all_texts = self._project_texts + self._case_study_texts
                    embeddings = self._encoder.encode(all_texts, show_progress_bar=False)
                    n = len(self._project_texts)
                    self._project_embeddings = embeddings[:n]
                    self._case_study_embeddings = embeddings[n:]
                    logger.info("Embeddings ready (%d projects, %d case studies).",
                                len(PROJECTS), len(CASE_STUDIES))
            except Exception as exc:
                logger.warning("Embeddings unavailable (%s). Using keyword fallback.", exc)
                self._encoder = None

    def _load_encoder(self):
        try:
            from sentence_transformers import SentenceTransformer  # type: ignore
            return SentenceTransformer("all-MiniLM-L6-v2")
        except ImportError:
            return None

    # ── Text serialisers ─────────────────────────────────────────────────────

    @staticmethod
    def _project_to_text(p: Project) -> str:
        return (
            f"{p.title} | {p.category} | "
            f"{' '.join(p.tags)} | "
            f"{p.description} | "
            f"Results: {p.results} | "
            f"Industry: {p.client_industry} | "
            f"Stack: {' '.join(p.tech_stack)}"
        )

    @staticmethod
    def _case_study_to_text(c: CaseStudy) -> str:
        return (
            f"{c.title} | {' '.join(c.tags)} | "
            f"{c.challenge} | {c.solution} | {c.results}"
        )

    # ── Similarity helpers ───────────────────────────────────────────────────

    def _cosine_similarity(self, a: np.ndarray, b: np.ndarray) -> np.ndarray:
        a_norm = a / (np.linalg.norm(a) + 1e-10)
        b_norm = b / (np.linalg.norm(b, axis=-1, keepdims=True) + 1e-10)
        return b_norm @ a_norm

    def _keyword_score(self, query: str, text: str) -> float:
        q_words = set(query.lower().split())
        t_words = set(text.lower().split())
        if not q_words:
            return 0.0
        return len(q_words & t_words) / len(q_words)

    # ── Public API ────────────────────────────────────────────────────────────

    def find_relevant_projects(
        self,
        job_description: str,
        top_k: int = 3,
    ) -> list[tuple[Project, float]]:
        """Return top-k projects most relevant to a job description."""
        if self._encoder and self._project_embeddings is not None:
            query_emb = self._encoder.encode([job_description], show_progress_bar=False)[0]
            scores = self._cosine_similarity(query_emb, self._project_embeddings)
        else:
            scores = np.array([
                self._keyword_score(job_description, t)
                for t in self._project_texts
            ])

        indices = np.argsort(scores)[::-1][:top_k]
        return [(PROJECTS[i], float(scores[i])) for i in indices]

    def find_relevant_case_studies(
        self,
        job_description: str,
        top_k: int = 2,
    ) -> list[tuple[CaseStudy, float]]:
        """Return top-k case studies most relevant to a job description."""
        if self._encoder and self._case_study_embeddings is not None:
            query_emb = self._encoder.encode([job_description], show_progress_bar=False)[0]
            scores = self._cosine_similarity(query_emb, self._case_study_embeddings)
        else:
            scores = np.array([
                self._keyword_score(job_description, t)
                for t in self._case_study_texts
            ])

        indices = np.argsort(scores)[::-1][:top_k]
        return [(CASE_STUDIES[i], float(scores[i])) for i in indices]

    def get_relevant_skills(self, job_description: str) -> list[str]:
        """Return flattened list of skills matching the job description."""
        jd_lower = job_description.lower()
        matched: list[str] = []
        for category, skill_list in SKILLS.items():
            for skill in skill_list:
                if skill.lower() in jd_lower or any(
                    word in jd_lower for word in skill.lower().split()
                ):
                    matched.append(skill)
        return matched or [s for skills in SKILLS.values() for s in skills[:3]]

    def build_context_for_job(self, job_description: str) -> dict:
        """Build a rich context dict to pass to the proposal generator."""
        projects = self.find_relevant_projects(job_description, top_k=3)
        case_studies = self.find_relevant_case_studies(job_description, top_k=1)
        skills = self.get_relevant_skills(job_description)

        return {
            "tagline": TAGLINE,
            "unique_selling_points": UNIQUE_SELLING_POINTS[:4],
            "relevant_skills": skills[:12],
            "relevant_projects": [
                {
                    "title": p.title,
                    "description": p.description,
                    "results": p.results,
                    "tech_stack": p.tech_stack,
                    "industry": p.client_industry,
                    "testimonial": p.testimonial,
                }
                for p, _ in projects
            ],
            "case_studies": [
                {
                    "title": c.title,
                    "challenge": c.challenge,
                    "solution": c.solution,
                    "results": c.results,
                }
                for c, _ in case_studies
            ],
        }
