"""Main entry point — run the full pipeline or individual agents."""

import argparse
import sys

from loguru import logger

from models.database import init_db


def main() -> None:
    parser = argparse.ArgumentParser(description="Autonomous Job Application System")
    parser.add_argument(
        "command",
        choices=["run", "scrape", "match", "tailor", "apply", "dashboard", "init-db"],
        help="Command to execute",
    )
    args = parser.parse_args()

    init_db()
    logger.info(f"Running command: {args.command}")

    if args.command == "init-db":
        logger.info("Database initialized successfully")

    elif args.command == "run":
        from agents.orchestrator import Orchestrator
        Orchestrator().run()

    elif args.command == "scrape":
        from agents.scraper import ScraperAgent
        counts = ScraperAgent().run()
        logger.info(f"Scrape results: {counts}")

    elif args.command == "match":
        from agents.matcher import MatcherAgent
        count = MatcherAgent().run()
        logger.info(f"Matched {count} listings")

    elif args.command == "tailor":
        from agents.tailoring import TailoringAgent
        count = TailoringAgent().run()
        logger.info(f"Tailored {count} applications")

    elif args.command == "apply":
        from agents.applicant import ApplicantAgent
        count = ApplicantAgent().run()
        logger.info(f"Submitted {count} applications")

    elif args.command == "dashboard":
        from dashboard.app import run_dashboard
        run_dashboard()


if __name__ == "__main__":
    main()
