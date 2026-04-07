"""
SQLAlchemy models and database helpers.

Tables:
  - jobs         : scraped job listings
  - applications : sent/queued applications
  - proposals    : generated proposal text (versioned)
  - ab_variants  : A/B test variants for proposals
"""
from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    create_engine,
    func,
)
from sqlalchemy.orm import DeclarativeBase, Session, relationship, sessionmaker

from config import settings


# ── Enums ─────────────────────────────────────────────────────────────────────


class Platform(str, enum.Enum):
    UPWORK = "upwork"
    LINKEDIN = "linkedin"
    FIVERR = "fiverr"
    FREELANCER = "freelancer"
    PEOPLEPERHOUR = "peopleperhour"
    INDEED = "indeed"
    OTHER = "other"


class JobStatus(str, enum.Enum):
    NEW = "new"
    FILTERED = "filtered"        # passed keyword/budget filter
    SCORED = "scored"            # AI relevance scored
    PROPOSAL_READY = "proposal_ready"
    PENDING_REVIEW = "pending_review"  # waiting for human approval
    SUBMITTED = "submitted"
    INTERVIEWING = "interviewing"
    WON = "won"
    LOST = "lost"
    SKIPPED = "skipped"


class ApplicationStatus(str, enum.Enum):
    DRAFT = "draft"
    APPROVED = "approved"
    SUBMITTED = "submitted"
    VIEWED = "viewed"
    SHORTLISTED = "shortlisted"
    REJECTED = "rejected"
    HIRED = "hired"


# ── ORM base ──────────────────────────────────────────────────────────────────


class Base(DeclarativeBase):
    pass


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ── Models ────────────────────────────────────────────────────────────────────


class Job(Base):
    __tablename__ = "jobs"

    id = Column(Integer, primary_key=True)
    platform = Column(Enum(Platform), nullable=False)
    external_id = Column(String(255), unique=True, index=True)  # platform job ID
    url = Column(String(1024))
    title = Column(String(512), nullable=False)
    description = Column(Text)
    budget_min = Column(Float)
    budget_max = Column(Float)
    budget_type = Column(String(50))   # fixed / hourly
    client_name = Column(String(255))
    client_rating = Column(Float)
    client_total_spent = Column(Float)
    client_hire_rate = Column(Float)
    client_location = Column(String(255))
    skills_required = Column(JSON)     # list[str]
    posted_at = Column(DateTime(timezone=True))
    scraped_at = Column(DateTime(timezone=True), default=utcnow)
    status = Column(Enum(JobStatus), default=JobStatus.NEW, index=True)
    relevance_score = Column(Float)    # AI-assigned 0–1
    relevance_reason = Column(Text)

    applications = relationship("Application", back_populates="job")

    def __repr__(self) -> str:
        return f"<Job {self.platform.value}:{self.external_id} '{self.title[:40]}'>"

    @property
    def budget_display(self) -> str:
        if self.budget_min and self.budget_max:
            return f"${self.budget_min:.0f}–${self.budget_max:.0f}"
        if self.budget_min:
            return f"${self.budget_min:.0f}+"
        return "N/A"


class Proposal(Base):
    __tablename__ = "proposals"

    id = Column(Integer, primary_key=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    version = Column(Integer, default=1)
    text = Column(Text, nullable=False)
    hook = Column(Text)
    tone = Column(String(50))
    ab_variant = Column(String(10))    # A / B / C
    generated_at = Column(DateTime(timezone=True), default=utcnow)
    tokens_used = Column(Integer)
    model = Column(String(100))

    job = relationship("Job")
    application = relationship("Application", back_populates="proposal", uselist=False)


class Application(Base):
    __tablename__ = "applications"

    id = Column(Integer, primary_key=True)
    job_id = Column(Integer, ForeignKey("jobs.id"), nullable=False)
    proposal_id = Column(Integer, ForeignKey("proposals.id"))
    status = Column(Enum(ApplicationStatus), default=ApplicationStatus.DRAFT, index=True)
    submitted_at = Column(DateTime(timezone=True))
    last_updated = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    bid_amount = Column(Float)
    cover_letter = Column(Text)
    cv_variant = Column(String(255))   # filename of tailored CV
    notes = Column(Text)
    response_received = Column(Boolean, default=False)
    response_at = Column(DateTime(timezone=True))
    outcome = Column(String(100))      # won / lost / no response

    job = relationship("Job", back_populates="applications")
    proposal = relationship("Proposal", back_populates="application")


class DailyStats(Base):
    __tablename__ = "daily_stats"

    id = Column(Integer, primary_key=True)
    date = Column(DateTime(timezone=True), default=utcnow, unique=True)
    jobs_scraped = Column(Integer, default=0)
    jobs_filtered = Column(Integer, default=0)
    proposals_generated = Column(Integer, default=0)
    applications_sent = Column(Integer, default=0)
    responses_received = Column(Integer, default=0)
    interviews = Column(Integer, default=0)
    contracts_won = Column(Integer, default=0)


# ── Engine & session factory ──────────────────────────────────────────────────

_engine = create_engine(
    settings.database_url,
    connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
    echo=False,
)

SessionLocal = sessionmaker(bind=_engine, autoflush=False, autocommit=False)


def init_db() -> None:
    """Create all tables if they don't exist."""
    Base.metadata.create_all(bind=_engine)


def get_session() -> Session:
    """Return a new DB session. Caller must close it."""
    return SessionLocal()


# ── Convenience helpers ───────────────────────────────────────────────────────


def upsert_job(session: Session, job_data: dict) -> tuple[Job, bool]:
    """Insert or return existing job. Returns (job, is_new)."""
    existing = (
        session.query(Job)
        .filter_by(external_id=job_data["external_id"])
        .first()
    )
    if existing:
        return existing, False

    job = Job(**job_data)
    session.add(job)
    session.flush()
    return job, True


def get_jobs_pending_review(session: Session) -> list[Job]:
    return (
        session.query(Job)
        .filter(Job.status == JobStatus.PENDING_REVIEW)
        .order_by(Job.relevance_score.desc())
        .all()
    )


def get_applications_today(session: Session) -> int:
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    return (
        session.query(func.count(Application.id))
        .filter(Application.submitted_at >= today_start)
        .scalar()
        or 0
    )


def get_reply_rate(session: Session) -> float:
    total = session.query(func.count(Application.id)).filter(
        Application.status == ApplicationStatus.SUBMITTED
    ).scalar() or 0
    replied = session.query(func.count(Application.id)).filter(
        Application.response_received.is_(True)
    ).scalar() or 0
    return round(replied / total * 100, 1) if total else 0.0
