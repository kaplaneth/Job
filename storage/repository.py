"""Data access layer — all DB operations go through here."""

import datetime
from typing import Optional

from loguru import logger
from sqlalchemy import select

from models.database import (
    Application,
    ApplicationStatus,
    AuditLog,
    JobListing,
    JobStatus,
    get_session,
)


class JobRepository:
    """CRUD operations for job listings."""

    def upsert_listing(self, listing: dict) -> Optional[JobListing]:
        """Insert a listing if it doesn't already exist (dedup by platform+url)."""
        with get_session() as session:
            existing = session.execute(
                select(JobListing).where(
                    JobListing.platform == listing["platform"],
                    JobListing.url == listing["url"],
                )
            ).scalar_one_or_none()

            if existing:
                logger.debug(f"Duplicate skipped: {listing['url']}")
                return None

            job = JobListing(**listing)
            session.add(job)
            session.commit()
            session.refresh(job)
            logger.info(f"New listing saved: {job.title} @ {job.company}")
            return job

    def get_new_listings(self, limit: int = 50) -> list[JobListing]:
        """Get listings that haven't been scored yet."""
        with get_session() as session:
            results = session.execute(
                select(JobListing)
                .where(JobListing.status == JobStatus.NEW)
                .order_by(JobListing.scraped_at.desc())
                .limit(limit)
            ).scalars().all()
            # Expunge so objects remain usable outside session
            for r in results:
                session.expunge(r)
            return list(results)

    def get_matched_listings(self, threshold: float) -> list[JobListing]:
        """Get listings scored above the fit threshold."""
        with get_session() as session:
            results = session.execute(
                select(JobListing)
                .where(
                    JobListing.status == JobStatus.MATCHED,
                    JobListing.fit_score >= threshold,
                )
                .order_by(JobListing.fit_score.desc())
            ).scalars().all()
            for r in results:
                session.expunge(r)
            return list(results)

    def get_tailored_listings(self) -> list[JobListing]:
        """Get listings that are tailored and ready for application."""
        with get_session() as session:
            results = session.execute(
                select(JobListing)
                .where(JobListing.status == JobStatus.TAILORED)
                .order_by(JobListing.fit_score.desc())
            ).scalars().all()
            for r in results:
                session.expunge(r)
            return list(results)

    def update_status(self, job_id: int, status: JobStatus, **kwargs) -> None:
        """Update a listing's status and optional fields."""
        with get_session() as session:
            job = session.get(JobListing, job_id)
            if job:
                job.status = status
                for key, value in kwargs.items():
                    setattr(job, key, value)
                session.commit()


class ApplicationRepository:
    """CRUD operations for applications."""

    def create(self, job_listing_id: int, cover_letter: str, resume_highlights: str) -> Application:
        with get_session() as session:
            app = Application(
                job_listing_id=job_listing_id,
                cover_letter=cover_letter,
                resume_highlights=resume_highlights,
            )
            session.add(app)
            session.commit()
            session.refresh(app)
            session.expunge(app)
            return app

    def mark_submitted(self, app_id: int, response: str = "") -> None:
        with get_session() as session:
            app = session.get(Application, app_id)
            if app:
                app.status = ApplicationStatus.SUBMITTED
                app.submitted_at = datetime.datetime.utcnow()
                app.response = response
                session.commit()

    def mark_failed(self, app_id: int, error: str) -> None:
        with get_session() as session:
            app = session.get(Application, app_id)
            if app:
                app.status = ApplicationStatus.FAILED
                app.response = error
                session.commit()

    def get_all(self, limit: int = 100) -> list[Application]:
        with get_session() as session:
            results = session.execute(
                select(Application).order_by(Application.created_at.desc()).limit(limit)
            ).scalars().all()
            for r in results:
                session.expunge(r)
            return list(results)


class AuditRepository:
    """Append-only audit log."""

    def log(self, agent: str, action: str, details: str = "", job_listing_id: int | None = None) -> None:
        with get_session() as session:
            entry = AuditLog(
                agent=agent,
                action=action,
                details=details,
                job_listing_id=job_listing_id,
            )
            session.add(entry)
            session.commit()
            logger.debug(f"[AUDIT] {agent} | {action} | {details[:80]}")

    def get_recent(self, limit: int = 200) -> list[AuditLog]:
        with get_session() as session:
            results = session.execute(
                select(AuditLog).order_by(AuditLog.timestamp.desc()).limit(limit)
            ).scalars().all()
            for r in results:
                session.expunge(r)
            return list(results)
