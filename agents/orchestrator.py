"""Orchestrator — coordinates the full pipeline and runs on a schedule.

Pipeline: Scrape → Match → Tailor → Apply
Each step feeds into the next via database state transitions.
"""

from __future__ import annotations

import time
from datetime import datetime

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.interval import IntervalTrigger
from loguru import logger

from agents.applicant import ApplicantAgent
from agents.base import BaseAgent
from agents.matcher import MatcherAgent
from agents.scraper import ScraperAgent
from agents.tailoring import TailoringAgent
from config.settings import SCRAPE_INTERVAL_MINUTES
from models.database import init_db
from notifications.notifier import NotificationManager


class Orchestrator(BaseAgent):
    """Runs the full scrape→match→tailor→apply pipeline."""

    name = "orchestrator"

    def __init__(self) -> None:
        super().__init__()
        self.scraper = ScraperAgent()
        self.matcher = MatcherAgent()
        self.tailoring = TailoringAgent()
        self.applicant = ApplicantAgent()
        self.notifier = NotificationManager()

    def run_pipeline(self) -> dict:
        """Execute a single full pipeline cycle."""
        self.log_action("pipeline_start", f"Starting pipeline at {datetime.utcnow().isoformat()}")
        results: dict = {}

        try:
            # Step 1: Scrape
            scrape_counts = self.scraper.run()
            results["scraped"] = scrape_counts
            total_scraped = sum(scrape_counts.values())
            logger.info(f"Scraping done: {total_scraped} new listings")

            # Step 2: Match
            matched = self.matcher.run()
            results["matched"] = matched
            logger.info(f"Matching done: {matched} listings scored")

            # Step 3: Tailor
            tailored = self.tailoring.run()
            results["tailored"] = tailored
            logger.info(f"Tailoring done: {tailored} applications prepared")

            # Step 4: Apply
            applied = self.applicant.run()
            results["applied"] = applied
            logger.info(f"Applying done: {applied} applications submitted")

            # Notify
            summary = (
                f"Pipeline complete:\n"
                f"  Scraped: {total_scraped} new listings\n"
                f"  Matched: {matched} scored\n"
                f"  Tailored: {tailored} prepared\n"
                f"  Applied: {applied} submitted"
            )
            self.log_action("pipeline_complete", summary)
            self.notifier.send_sync(f"Job Pipeline Report\n{summary}")

        except Exception as e:
            error_msg = f"Pipeline error: {e}"
            logger.error(error_msg)
            self.log_action("pipeline_error", error_msg)
            self.notifier.send_sync(f"ALERT: {error_msg}")
            results["error"] = str(e)

        return results

    def run(self) -> None:
        """Start the scheduler for continuous 24/7 operation."""
        init_db()
        self.log_action("orchestrator_start", f"Starting scheduler (interval={SCRAPE_INTERVAL_MINUTES}min)")

        # Run once immediately
        self.run_pipeline()

        # Then schedule
        scheduler = BlockingScheduler()
        scheduler.add_job(
            self.run_pipeline,
            trigger=IntervalTrigger(minutes=SCRAPE_INTERVAL_MINUTES),
            id="pipeline",
            name="Job Application Pipeline",
            replace_existing=True,
        )

        try:
            logger.info(f"Scheduler started — running every {SCRAPE_INTERVAL_MINUTES} minutes")
            scheduler.start()
        except (KeyboardInterrupt, SystemExit):
            logger.info("Scheduler stopped")
            self.log_action("orchestrator_stop", "Scheduler stopped by user")
