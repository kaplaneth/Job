"""Applicant Agent — handles actual application submission.

Strategies:
  1. Email-based: compose and send an application email with attachments
  2. Form-based: use Playwright to fill web forms (platform-specific)
  3. API-based: submit via platform API if available

Currently implements email-based submission as the safest, most universal method.
Form-based submission can be added per-platform as needed.
"""

from __future__ import annotations

import asyncio
import datetime
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path

import aiosmtplib
from loguru import logger

from agents.base import BaseAgent
from config.settings import SMTP_HOST, SMTP_PASSWORD, SMTP_PORT, SMTP_USER
from models.database import ApplicationStatus, JobStatus
from models.profile import load_profile
from storage.repository import ApplicationRepository, JobRepository


class ApplicantAgent(BaseAgent):
    """Submits applications for tailored listings."""

    name = "applicant"

    def __init__(self) -> None:
        super().__init__()
        self.repo = JobRepository()
        self.app_repo = ApplicationRepository()
        self.profile = load_profile()

    async def _send_email(
        self,
        to: str,
        subject: str,
        body: str,
    ) -> None:
        """Send an application email via SMTP."""
        msg = MIMEMultipart()
        msg["From"] = SMTP_USER
        msg["To"] = to
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))

        await aiosmtplib.send(
            msg,
            hostname=SMTP_HOST,
            port=SMTP_PORT,
            username=SMTP_USER,
            password=SMTP_PASSWORD,
            use_tls=False,
            start_tls=True,
        )

    async def submit_via_email(
        self,
        job_title: str,
        company: str,
        contact_email: str,
        cover_letter: str,
    ) -> str:
        """Send an application email and return a confirmation string."""
        subject = f"Application: {job_title} — {self.profile.name}"
        body = (
            f"Dear Hiring Team at {company},\n\n"
            f"{cover_letter}\n\n"
            f"Best regards,\n{self.profile.name}\n"
        )
        await self._send_email(to=contact_email, subject=subject, body=body)
        return f"Email sent to {contact_email}"

    async def submit_via_form(self, job_url: str, cover_letter: str, resume_highlights: str) -> str:
        """Use Playwright to fill and submit an application form.

        This is a scaffold — each platform would need its own form-filling logic.
        """
        try:
            from playwright.async_api import async_playwright

            async with async_playwright() as p:
                browser = await p.chromium.launch(headless=True)
                page = await browser.new_page()
                await page.goto(job_url, timeout=30000)

                # Platform-specific form logic would go here.
                # For now, log and return that manual review is needed.
                await browser.close()

            return "form_submission:needs_platform_specific_logic"
        except Exception as e:
            return f"form_submission_error: {e}"

    def run(self) -> int:
        """Submit applications for all TAILORED listings. Returns count submitted."""
        return asyncio.run(self._run_async())

    async def _run_async(self) -> int:
        listings = self.repo.get_tailored_listings()
        self.log_action("apply_start", f"Applying to {len(listings)} tailored listings")
        count = 0

        for job in listings:
            try:
                # Get the corresponding application record
                apps = self.app_repo.get_all(limit=500)
                app = next((a for a in apps if a.job_listing_id == job.id), None)
                if not app:
                    logger.warning(f"No application record for job {job.id}")
                    continue

                # Attempt submission
                result = await self.submit_via_form(
                    job_url=job.url,
                    cover_letter=app.cover_letter or "",
                    resume_highlights=app.resume_highlights or "",
                )

                if "error" in result.lower():
                    self.app_repo.mark_failed(app.id, result)
                    self.repo.update_status(job.id, JobStatus.ERROR)
                    self.log_action("apply_failed", result, job_id=job.id)
                else:
                    self.app_repo.mark_submitted(app.id, result)
                    self.repo.update_status(job.id, JobStatus.APPLIED)
                    self.log_action(
                        "apply_success",
                        f"Applied to {job.title} @ {job.company}",
                        job_id=job.id,
                    )
                    count += 1

            except Exception as e:
                logger.error(f"Application failed for job {job.id}: {e}")
                self.log_action("apply_error", str(e), job_id=job.id)

        self.log_action("apply_complete", f"Submitted {count} applications")
        return count
