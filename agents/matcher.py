"""Matcher Agent — scores each listing against the user profile.

Uses a combination of:
  1. Keyword overlap scoring (fast, no API call)
  2. Semantic similarity via OpenAI embeddings (optional, for deeper matching)
  3. Rule-based boosts/penalties (location, seniority, industry)
"""

from __future__ import annotations

import re

import numpy as np
from loguru import logger

from agents.base import BaseAgent
from config.settings import FIT_SCORE_THRESHOLD, OPENAI_API_KEY, TARGET_LOCATIONS
from models.database import JobStatus
from models.profile import UserProfile, load_profile
from storage.repository import JobRepository


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Cosine similarity between two vectors."""
    va, vb = np.array(a), np.array(b)
    denom = np.linalg.norm(va) * np.linalg.norm(vb)
    if denom == 0:
        return 0.0
    return float(np.dot(va, vb) / denom)


def _get_embedding(text: str) -> list[float] | None:
    """Get OpenAI embedding for a text string."""
    if not OPENAI_API_KEY:
        return None
    try:
        import openai

        client = openai.OpenAI(api_key=OPENAI_API_KEY)
        resp = client.embeddings.create(
            input=text[:8000],  # Token limit safety
            model="text-embedding-3-small",
        )
        return resp.data[0].embedding
    except Exception as e:
        logger.warning(f"Embedding API error: {e}")
        return None


class MatcherAgent(BaseAgent):
    """Scores job listings against the user profile."""

    name = "matcher"

    def __init__(self) -> None:
        super().__init__()
        self.repo = JobRepository()
        self.profile: UserProfile = load_profile()
        self._profile_embedding: list[float] | None = None

    @property
    def profile_embedding(self) -> list[float] | None:
        if self._profile_embedding is None:
            self._profile_embedding = _get_embedding(self.profile.to_embedding_text())
        return self._profile_embedding

    # ------------------------------------------------------------------
    # Scoring components
    # ------------------------------------------------------------------

    def _keyword_score(self, text: str) -> float:
        """Fraction of profile skills found in the listing text (0-1)."""
        text_lower = text.lower()
        matches = sum(
            1 for skill in self.profile.core_skills if skill.lower() in text_lower
        )
        return matches / max(len(self.profile.core_skills), 1)

    def _industry_score(self, text: str) -> float:
        """Fraction of target industries mentioned (0-1)."""
        text_lower = text.lower()
        matches = sum(
            1 for ind in self.profile.industries if ind.lower() in text_lower
        )
        return matches / max(len(self.profile.industries), 1)

    def _role_title_score(self, title: str) -> float:
        """How closely the job title matches target roles (0-1)."""
        title_lower = title.lower()
        best = 0.0
        for target in self.profile.target_roles:
            target_words = set(target.lower().split())
            title_words = set(title_lower.split())
            overlap = len(target_words & title_words)
            score = overlap / max(len(target_words), 1)
            best = max(best, score)
        return best

    def _location_score(self, location: str) -> float:
        """1.0 if location matches target, 0.0 otherwise."""
        loc_lower = location.lower()
        for target in TARGET_LOCATIONS:
            if target in loc_lower:
                return 1.0
        return 0.0

    def _seniority_score(self, title: str, description: str) -> float:
        """1.0 if seniority keywords appear, 0.0 otherwise."""
        combined = f"{title} {description}".lower()
        for level in self.profile.seniority_levels:
            if level in combined:
                return 1.0
        return 0.0

    def _semantic_score(self, text: str) -> float:
        """Cosine similarity between profile embedding and listing text (0-1)."""
        if self.profile_embedding is None:
            return 0.0
        listing_emb = _get_embedding(text)
        if listing_emb is None:
            return 0.0
        return max(0.0, _cosine_similarity(self.profile_embedding, listing_emb))

    # ------------------------------------------------------------------
    # Composite scoring
    # ------------------------------------------------------------------

    def score(self, title: str, company: str, location: str, description: str) -> tuple[float, str]:
        """Return a fit score (0-100) and a rationale string."""
        full_text = f"{title} {company} {description}"

        keyword = self._keyword_score(full_text)
        industry = self._industry_score(full_text)
        role_title = self._role_title_score(title)
        loc = self._location_score(location)
        seniority = self._seniority_score(title, description)
        semantic = self._semantic_score(full_text)

        # Weighted combination
        weights = {
            "keyword": 0.20,
            "industry": 0.15,
            "role_title": 0.20,
            "location": 0.15,
            "seniority": 0.10,
            "semantic": 0.20,
        }

        raw = (
            keyword * weights["keyword"]
            + industry * weights["industry"]
            + role_title * weights["role_title"]
            + loc * weights["location"]
            + seniority * weights["seniority"]
            + semantic * weights["semantic"]
        )

        score = round(raw * 100, 1)

        rationale_parts = []
        if keyword > 0.3:
            rationale_parts.append(f"Strong skill overlap ({keyword:.0%})")
        if role_title > 0.5:
            rationale_parts.append(f"Title matches target roles ({role_title:.0%})")
        if loc == 1.0:
            rationale_parts.append("Location matches (remote/UAE)")
        elif loc == 0.0:
            rationale_parts.append("Location mismatch")
        if industry > 0.2:
            rationale_parts.append(f"Industry alignment ({industry:.0%})")
        if seniority == 1.0:
            rationale_parts.append("Seniority level appropriate")
        if semantic > 0.7:
            rationale_parts.append(f"High semantic similarity ({semantic:.0%})")

        rationale = "; ".join(rationale_parts) if rationale_parts else "Low overall fit"

        return score, rationale

    # ------------------------------------------------------------------
    # Run
    # ------------------------------------------------------------------

    def run(self) -> int:
        """Score all NEW listings and update their status. Returns count processed."""
        listings = self.repo.get_new_listings(limit=100)
        self.log_action("match_start", f"Scoring {len(listings)} new listings")
        processed = 0

        for job in listings:
            try:
                fit, rationale = self.score(
                    title=job.title or "",
                    company=job.company or "",
                    location=job.location or "",
                    description=job.description or "",
                )
                status = JobStatus.MATCHED if fit >= FIT_SCORE_THRESHOLD else JobStatus.SKIPPED
                self.repo.update_status(
                    job.id,
                    status=status,
                    fit_score=fit,
                    fit_rationale=rationale,
                )
                self.log_action(
                    "match_scored",
                    f"[{fit}] {job.title} @ {job.company} → {status.value}: {rationale}",
                    job_id=job.id,
                )
                processed += 1
            except Exception as e:
                logger.error(f"Scoring failed for job {job.id}: {e}")
                self.log_action("match_error", str(e), job_id=job.id)

        self.log_action("match_complete", f"Processed {processed} listings")
        return processed
