"""SQLAlchemy database models for job listings, applications, and audit logs."""

import datetime
from enum import Enum as PyEnum

from sqlalchemy import (
    Column,
    DateTime,
    Enum,
    Float,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from config.settings import DATABASE_URL


class Base(DeclarativeBase):
    pass


class JobStatus(PyEnum):
    NEW = "new"
    MATCHED = "matched"
    TAILORED = "tailored"
    APPLIED = "applied"
    REJECTED = "rejected"
    SKIPPED = "skipped"
    ERROR = "error"


class ApplicationStatus(PyEnum):
    PENDING = "pending"
    SUBMITTED = "submitted"
    CONFIRMED = "confirmed"
    FAILED = "failed"


class JobListing(Base):
    """A scraped job listing."""

    __tablename__ = "job_listings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    platform = Column(String(50), nullable=False)
    external_id = Column(String(255), nullable=True)
    url = Column(Text, nullable=False)
    title = Column(String(500), nullable=False)
    company = Column(String(300), nullable=True)
    location = Column(String(300), nullable=True)
    description = Column(Text, nullable=True)
    requirements = Column(Text, nullable=True)
    salary = Column(String(200), nullable=True)
    job_type = Column(String(100), nullable=True)  # full-time, contract, etc.
    seniority = Column(String(100), nullable=True)
    posted_date = Column(DateTime, nullable=True)
    scraped_at = Column(DateTime, default=datetime.datetime.utcnow)
    status = Column(Enum(JobStatus), default=JobStatus.NEW)
    fit_score = Column(Float, nullable=True)
    fit_rationale = Column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("platform", "url", name="uq_platform_url"),
    )

    def __repr__(self) -> str:
        return f"<JobListing(id={self.id}, title='{self.title}', company='{self.company}')>"


class Application(Base):
    """A submitted (or attempted) application."""

    __tablename__ = "applications"

    id = Column(Integer, primary_key=True, autoincrement=True)
    job_listing_id = Column(Integer, nullable=False)
    cover_letter = Column(Text, nullable=True)
    resume_highlights = Column(Text, nullable=True)
    status = Column(Enum(ApplicationStatus), default=ApplicationStatus.PENDING)
    submitted_at = Column(DateTime, nullable=True)
    response = Column(Text, nullable=True)  # confirmation or error details
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    def __repr__(self) -> str:
        return f"<Application(id={self.id}, job_id={self.job_listing_id}, status={self.status})>"


class AuditLog(Base):
    """Immutable log of every system action for auditability."""

    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    timestamp = Column(DateTime, default=datetime.datetime.utcnow)
    agent = Column(String(100), nullable=False)
    action = Column(String(200), nullable=False)
    details = Column(Text, nullable=True)
    job_listing_id = Column(Integer, nullable=True)


# Engine & session factory
engine = create_engine(DATABASE_URL, echo=False)
SessionLocal = sessionmaker(bind=engine)


def init_db() -> None:
    """Create all tables if they don't exist."""
    Base.metadata.create_all(engine)


def get_session() -> Session:
    """Return a new database session."""
    return SessionLocal()
