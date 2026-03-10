"""Tailoring Agent — generates customised cover letters and resume highlights.

Uses Claude API to produce application materials tailored to each listing.
"""

from __future__ import annotations

import anthropic
from loguru import logger

from agents.base import BaseAgent
from config.settings import ANTHROPIC_API_KEY, FIT_SCORE_THRESHOLD
from models.database import JobStatus
from models.profile import UserProfile, load_profile
from storage.repository import ApplicationRepository, JobRepository


COVER_LETTER_PROMPT = """\
You are an expert career coach writing a cover letter for a finance and Web3 professional.

**Candidate profile:**
{profile_summary}

**Key skills:** {skills}

**Relevant experience:**
{experience}

**Job listing:**
- Title: {job_title}
- Company: {job_company}
- Description: {job_description}

Write a concise, compelling cover letter (250-350 words) that:
1. Opens with a strong hook relevant to the company/role
2. Highlights 2-3 most relevant experiences from the candidate's background
3. Demonstrates knowledge of the company's space (crypto/finance/Web3)
4. Closes with a confident call to action

Tone: professional but not stuffy, confident but not arrogant. No generic filler.
Output ONLY the cover letter text, no headers or metadata.
"""

RESUME_HIGHLIGHTS_PROMPT = """\
You are an expert career coach. Given the candidate profile and a target job listing,
select and rephrase the 5-8 most relevant resume bullet points that should be
emphasised for this specific application.

**Candidate profile:**
{profile_summary}

**All experience highlights:**
{all_highlights}

**Target job:**
- Title: {job_title}
- Company: {job_company}
- Description: {job_description}

Output a bulleted list of the selected highlights, rephrased to closely align
with the job requirements. Each bullet should start with a strong action verb.
Output ONLY the bullet points.
"""


class TailoringAgent(BaseAgent):
    """Generates cover letters and tailored resume highlights via Claude."""

    name = "tailoring"

    def __init__(self) -> None:
        super().__init__()
        self.repo = JobRepository()
        self.app_repo = ApplicationRepository()
        self.profile: UserProfile = load_profile()
        self.client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

    def _call_claude(self, prompt: str) -> str:
        """Send a prompt to Claude and return the response text."""
        message = self.client.messages.create(
            model="claude-sonnet-4-20250514",
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}],
        )
        return message.content[0].text

    def _format_experience(self) -> str:
        parts = []
        for exp in self.profile.experience:
            parts.append(f"**{exp.title}** ({exp.years})")
            for h in exp.highlights:
                parts.append(f"  - {h}")
        return "\n".join(parts)

    def _all_highlights(self) -> str:
        bullets = []
        for exp in self.profile.experience:
            bullets.extend(exp.highlights)
        return "\n".join(f"- {b}" for b in bullets)

    def generate_cover_letter(self, job_title: str, job_company: str, job_description: str) -> str:
        prompt = COVER_LETTER_PROMPT.format(
            profile_summary=self.profile.summary,
            skills=", ".join(self.profile.core_skills),
            experience=self._format_experience(),
            job_title=job_title,
            job_company=job_company,
            job_description=job_description[:3000],
        )
        return self._call_claude(prompt)

    def generate_resume_highlights(self, job_title: str, job_company: str, job_description: str) -> str:
        prompt = RESUME_HIGHLIGHTS_PROMPT.format(
            profile_summary=self.profile.summary,
            all_highlights=self._all_highlights(),
            job_title=job_title,
            job_company=job_company,
            job_description=job_description[:3000],
        )
        return self._call_claude(prompt)

    def run(self) -> int:
        """Tailor materials for all MATCHED listings above threshold. Returns count."""
        listings = self.repo.get_matched_listings(threshold=FIT_SCORE_THRESHOLD)
        self.log_action("tailor_start", f"Tailoring {len(listings)} matched listings")
        count = 0

        for job in listings:
            try:
                cover_letter = self.generate_cover_letter(
                    job.title or "", job.company or "", job.description or ""
                )
                highlights = self.generate_resume_highlights(
                    job.title or "", job.company or "", job.description or ""
                )

                # Save application record
                self.app_repo.create(
                    job_listing_id=job.id,
                    cover_letter=cover_letter,
                    resume_highlights=highlights,
                )
                self.repo.update_status(job.id, JobStatus.TAILORED)

                self.log_action(
                    "tailor_done",
                    f"Generated materials for: {job.title} @ {job.company}",
                    job_id=job.id,
                )
                count += 1
            except Exception as e:
                logger.error(f"Tailoring failed for job {job.id}: {e}")
                self.log_action("tailor_error", str(e), job_id=job.id)

        self.log_action("tailor_complete", f"Tailored {count} applications")
        return count
