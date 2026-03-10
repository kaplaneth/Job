"""Tests for database models and repository layer."""

import os

import pytest

# Use in-memory SQLite for tests
os.environ["DATABASE_URL"] = "sqlite:///:memory:"

from models.database import Base, JobListing, JobStatus, engine, init_db
from storage.repository import AuditRepository, JobRepository


@pytest.fixture(autouse=True)
def setup_db():
    """Create fresh tables for each test."""
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


class TestJobRepository:
    def test_upsert_new_listing(self) -> None:
        repo = JobRepository()
        result = repo.upsert_listing({
            "platform": "test",
            "url": "https://example.com/job/1",
            "title": "Head of Trading",
            "company": "TestCo",
            "location": "Remote",
        })
        assert result is not None
        assert result.title == "Head of Trading"

    def test_upsert_duplicate(self) -> None:
        repo = JobRepository()
        listing = {
            "platform": "test",
            "url": "https://example.com/job/1",
            "title": "Head of Trading",
            "company": "TestCo",
        }
        first = repo.upsert_listing(listing)
        second = repo.upsert_listing(listing)
        assert first is not None
        assert second is None  # Duplicate

    def test_get_new_listings(self) -> None:
        repo = JobRepository()
        repo.upsert_listing({
            "platform": "test",
            "url": "https://example.com/job/1",
            "title": "Job 1",
        })
        repo.upsert_listing({
            "platform": "test",
            "url": "https://example.com/job/2",
            "title": "Job 2",
        })
        listings = repo.get_new_listings()
        assert len(listings) == 2

    def test_update_status(self) -> None:
        repo = JobRepository()
        job = repo.upsert_listing({
            "platform": "test",
            "url": "https://example.com/job/1",
            "title": "Job 1",
        })
        repo.update_status(job.id, JobStatus.MATCHED, fit_score=85.0)
        matched = repo.get_matched_listings(threshold=80)
        assert len(matched) == 1
        assert matched[0].fit_score == 85.0


class TestAuditRepository:
    def test_log_and_retrieve(self) -> None:
        audit = AuditRepository()
        audit.log(agent="test", action="test_action", details="some details")
        recent = audit.get_recent(limit=10)
        assert len(recent) == 1
        assert recent[0].agent == "test"
