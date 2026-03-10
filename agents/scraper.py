"""Scraper Agent — crawls job platforms and extracts structured listings.

Each platform has its own adapter. The agent orchestrates them and
feeds results into the database via the repository layer.
"""

from __future__ import annotations

import asyncio
import re
import time
from abc import ABC, abstractmethod
from datetime import datetime
from typing import Any

import httpx
from bs4 import BeautifulSoup
from loguru import logger

from agents.base import BaseAgent
from config.settings import RATE_LIMIT_DELAY_SECONDS, TARGET_LOCATIONS
from storage.repository import JobRepository


# ---------------------------------------------------------------------------
# Platform adapter interface
# ---------------------------------------------------------------------------

class PlatformAdapter(ABC):
    """One adapter per job board."""

    platform_name: str = ""

    @abstractmethod
    async def search(self, keywords: list[str], location: str) -> list[dict]:
        """Return a list of raw listing dicts."""
        ...

    # Helpers shared across adapters
    @staticmethod
    def clean_text(html: str) -> str:
        """Strip HTML tags and collapse whitespace."""
        soup = BeautifulSoup(html, "lxml")
        text = soup.get_text(separator=" ", strip=True)
        return re.sub(r"\s+", " ", text)


# ---------------------------------------------------------------------------
# Crypto-native boards (public, API-friendly)
# ---------------------------------------------------------------------------

class CryptoJobsListAdapter(PlatformAdapter):
    """Scraper for CryptoJobsList (public JSON API)."""

    platform_name = "cryptojobslist"
    BASE_URL = "https://cryptojobslist.com/api/jobs"

    async def search(self, keywords: list[str], location: str) -> list[dict]:
        listings: list[dict] = []
        async with httpx.AsyncClient(timeout=30) as client:
            for kw in keywords:
                try:
                    resp = await client.get(
                        self.BASE_URL,
                        params={"query": kw, "location": location},
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    for item in data.get("jobs", data if isinstance(data, list) else []):
                        listings.append(self._normalise(item))
                    await asyncio.sleep(RATE_LIMIT_DELAY_SECONDS)
                except Exception as e:
                    logger.warning(f"CryptoJobsList error ({kw}): {e}")
        return listings

    def _normalise(self, raw: dict) -> dict:
        return {
            "platform": self.platform_name,
            "external_id": str(raw.get("id", "")),
            "url": raw.get("url", raw.get("apply_url", "")),
            "title": raw.get("title", ""),
            "company": raw.get("company", {}).get("name", "") if isinstance(raw.get("company"), dict) else raw.get("company", ""),
            "location": raw.get("location", ""),
            "description": raw.get("description", ""),
            "requirements": raw.get("requirements", ""),
            "salary": raw.get("salary", ""),
            "job_type": raw.get("type", ""),
            "seniority": raw.get("seniority", ""),
            "posted_date": None,
        }


class Web3CareerAdapter(PlatformAdapter):
    """Scraper for Web3.career (HTML scraping)."""

    platform_name = "web3career"
    BASE_URL = "https://web3.career"

    async def search(self, keywords: list[str], location: str) -> list[dict]:
        listings: list[dict] = []
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            for kw in keywords:
                try:
                    url = f"{self.BASE_URL}/{kw.lower().replace(' ', '-')}-jobs"
                    resp = await client.get(url)
                    resp.raise_for_status()
                    soup = BeautifulSoup(resp.text, "lxml")
                    rows = soup.select("tr.table_row, div.job-card")
                    for row in rows[:20]:  # Limit per keyword
                        listing = self._parse_row(row)
                        if listing:
                            listings.append(listing)
                    await asyncio.sleep(RATE_LIMIT_DELAY_SECONDS)
                except Exception as e:
                    logger.warning(f"Web3Career error ({kw}): {e}")
        return listings

    def _parse_row(self, row) -> dict | None:
        link = row.select_one("a[href*='/job/']") or row.select_one("a")
        if not link:
            return None
        title = link.get_text(strip=True)
        href = link.get("href", "")
        if not href.startswith("http"):
            href = f"{self.BASE_URL}{href}"
        company_el = row.select_one(".company-name, td:nth-child(2)")
        location_el = row.select_one(".location, td:nth-child(3)")
        return {
            "platform": self.platform_name,
            "external_id": href,
            "url": href,
            "title": title,
            "company": company_el.get_text(strip=True) if company_el else "",
            "location": location_el.get_text(strip=True) if location_el else "",
            "description": "",
            "requirements": "",
            "salary": "",
            "job_type": "",
            "seniority": "",
            "posted_date": None,
        }


# ---------------------------------------------------------------------------
# LinkedIn (public search, no auth — limited but legal)
# ---------------------------------------------------------------------------

class LinkedInAdapter(PlatformAdapter):
    """LinkedIn public job search (guest endpoint, no login)."""

    platform_name = "linkedin"
    BASE_URL = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"

    async def search(self, keywords: list[str], location: str) -> list[dict]:
        listings: list[dict] = []
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            for kw in keywords:
                try:
                    params = {
                        "keywords": kw,
                        "location": location,
                        "start": 0,
                    }
                    resp = await client.get(self.BASE_URL, params=params)
                    if resp.status_code != 200:
                        logger.warning(f"LinkedIn returned {resp.status_code} for '{kw}'")
                        continue
                    soup = BeautifulSoup(resp.text, "lxml")
                    cards = soup.select("li div.base-card")
                    for card in cards[:15]:
                        listing = self._parse_card(card)
                        if listing:
                            listings.append(listing)
                    await asyncio.sleep(RATE_LIMIT_DELAY_SECONDS)
                except Exception as e:
                    logger.warning(f"LinkedIn error ({kw}): {e}")
        return listings

    def _parse_card(self, card) -> dict | None:
        title_el = card.select_one("h3.base-search-card__title")
        company_el = card.select_one("h4.base-search-card__subtitle a")
        location_el = card.select_one("span.job-search-card__location")
        link_el = card.select_one("a.base-card__full-link")
        if not title_el or not link_el:
            return None
        return {
            "platform": self.platform_name,
            "external_id": link_el.get("href", "").split("?")[0],
            "url": link_el.get("href", "").split("?")[0],
            "title": title_el.get_text(strip=True),
            "company": company_el.get_text(strip=True) if company_el else "",
            "location": location_el.get_text(strip=True) if location_el else "",
            "description": "",
            "requirements": "",
            "salary": "",
            "job_type": "",
            "seniority": "",
            "posted_date": None,
        }


# ---------------------------------------------------------------------------
# Indeed
# ---------------------------------------------------------------------------

class IndeedAdapter(PlatformAdapter):
    """Indeed public search scraper."""

    platform_name = "indeed"
    BASE_URL = "https://www.indeed.com/jobs"

    async def search(self, keywords: list[str], location: str) -> list[dict]:
        listings: list[dict] = []
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=headers) as client:
            for kw in keywords:
                try:
                    params = {"q": kw, "l": location, "sort": "date"}
                    resp = await client.get(self.BASE_URL, params=params)
                    if resp.status_code != 200:
                        logger.warning(f"Indeed returned {resp.status_code} for '{kw}'")
                        continue
                    soup = BeautifulSoup(resp.text, "lxml")
                    cards = soup.select("div.job_seen_beacon, div.jobsearch-ResultsList > div")
                    for card in cards[:15]:
                        listing = self._parse_card(card)
                        if listing:
                            listings.append(listing)
                    await asyncio.sleep(RATE_LIMIT_DELAY_SECONDS)
                except Exception as e:
                    logger.warning(f"Indeed error ({kw}): {e}")
        return listings

    def _parse_card(self, card) -> dict | None:
        title_el = card.select_one("h2.jobTitle a, a.jcs-JobTitle")
        company_el = card.select_one("span[data-testid='company-name'], span.companyName")
        location_el = card.select_one("div[data-testid='text-location'], div.companyLocation")
        if not title_el:
            return None
        href = title_el.get("href", "")
        if href and not href.startswith("http"):
            href = f"https://www.indeed.com{href}"
        return {
            "platform": self.platform_name,
            "external_id": href,
            "url": href,
            "title": title_el.get_text(strip=True),
            "company": company_el.get_text(strip=True) if company_el else "",
            "location": location_el.get_text(strip=True) if location_el else "",
            "description": "",
            "requirements": "",
            "salary": "",
            "job_type": "",
            "seniority": "",
            "posted_date": None,
        }


# ---------------------------------------------------------------------------
# Glassdoor
# ---------------------------------------------------------------------------

class GlassdoorAdapter(PlatformAdapter):
    """Glassdoor public search scraper."""

    platform_name = "glassdoor"
    BASE_URL = "https://www.glassdoor.com/Job/jobs.htm"

    async def search(self, keywords: list[str], location: str) -> list[dict]:
        listings: list[dict] = []
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        async with httpx.AsyncClient(timeout=30, follow_redirects=True, headers=headers) as client:
            for kw in keywords:
                try:
                    params = {"sc.keyword": kw, "locT": "C", "locKeyword": location}
                    resp = await client.get(self.BASE_URL, params=params)
                    if resp.status_code != 200:
                        logger.warning(f"Glassdoor returned {resp.status_code}")
                        continue
                    soup = BeautifulSoup(resp.text, "lxml")
                    cards = soup.select("li.react-job-listing, ul.job-list > li")
                    for card in cards[:15]:
                        listing = self._parse_card(card)
                        if listing:
                            listings.append(listing)
                    await asyncio.sleep(RATE_LIMIT_DELAY_SECONDS)
                except Exception as e:
                    logger.warning(f"Glassdoor error ({kw}): {e}")
        return listings

    def _parse_card(self, card) -> dict | None:
        title_el = card.select_one("a.jobLink, a[data-test='job-link']")
        company_el = card.select_one("div.job-search-8wag7x, a.employer-name")
        location_el = card.select_one("span.job-search-e1 abhq, span.loc")
        if not title_el:
            return None
        href = title_el.get("href", "")
        if href and not href.startswith("http"):
            href = f"https://www.glassdoor.com{href}"
        return {
            "platform": self.platform_name,
            "external_id": href,
            "url": href,
            "title": title_el.get_text(strip=True),
            "company": company_el.get_text(strip=True) if company_el else "",
            "location": location_el.get_text(strip=True) if location_el else "",
            "description": "",
            "requirements": "",
            "salary": "",
            "job_type": "",
            "seniority": "",
            "posted_date": None,
        }


# ---------------------------------------------------------------------------
# Bayt (MENA region)
# ---------------------------------------------------------------------------

class BaytAdapter(PlatformAdapter):
    """Bayt.com scraper for MENA-region roles."""

    platform_name = "bayt"
    BASE_URL = "https://www.bayt.com/en/uae/jobs"

    async def search(self, keywords: list[str], location: str) -> list[dict]:
        listings: list[dict] = []
        async with httpx.AsyncClient(timeout=30, follow_redirects=True) as client:
            for kw in keywords:
                try:
                    url = f"{self.BASE_URL}/{kw.lower().replace(' ', '-')}-jobs/"
                    resp = await client.get(url)
                    if resp.status_code != 200:
                        logger.warning(f"Bayt returned {resp.status_code}")
                        continue
                    soup = BeautifulSoup(resp.text, "lxml")
                    cards = soup.select("li.has-card, div[data-js-aid='jobListing']")
                    for card in cards[:15]:
                        listing = self._parse_card(card)
                        if listing:
                            listings.append(listing)
                    await asyncio.sleep(RATE_LIMIT_DELAY_SECONDS)
                except Exception as e:
                    logger.warning(f"Bayt error ({kw}): {e}")
        return listings

    def _parse_card(self, card) -> dict | None:
        title_el = card.select_one("h2 a, a.jb-title")
        company_el = card.select_one("div.t-mute a, span.company-name")
        location_el = card.select_one("span.location, div.t-mute span")
        if not title_el:
            return None
        href = title_el.get("href", "")
        if href and not href.startswith("http"):
            href = f"https://www.bayt.com{href}"
        return {
            "platform": self.platform_name,
            "external_id": href,
            "url": href,
            "title": title_el.get_text(strip=True),
            "company": company_el.get_text(strip=True) if company_el else "",
            "location": location_el.get_text(strip=True) if location_el else "",
            "description": "",
            "requirements": "",
            "salary": "",
            "job_type": "",
            "seniority": "",
            "posted_date": None,
        }


# ---------------------------------------------------------------------------
# Registry of all adapters
# ---------------------------------------------------------------------------

ALL_ADAPTERS: list[type[PlatformAdapter]] = [
    CryptoJobsListAdapter,
    Web3CareerAdapter,
    LinkedInAdapter,
    IndeedAdapter,
    GlassdoorAdapter,
    BaytAdapter,
]


# ---------------------------------------------------------------------------
# Scraper Agent
# ---------------------------------------------------------------------------

class ScraperAgent(BaseAgent):
    """Coordinates platform adapters, deduplicates, and stores listings."""

    name = "scraper"

    SEARCH_KEYWORDS = [
        "head of trading crypto",
        "head of business development web3",
        "director digital assets",
        "quantitative trader",
        "market making lead",
        "portfolio manager crypto",
        "VP institutional sales digital assets",
        "head of partnerships blockchain",
        "investment director web3",
        "algorithmic trading",
        "capital markets crypto",
        "DeFi business development",
        "trading desk manager",
        "wealth management director",
    ]

    def __init__(self) -> None:
        super().__init__()
        self.repo = JobRepository()
        self.adapters = [cls() for cls in ALL_ADAPTERS]

    async def run_async(self) -> dict[str, int]:
        """Scrape all platforms and return counts per platform."""
        self.log_action("scrape_start", f"Starting scrape across {len(self.adapters)} platforms")
        counts: dict[str, int] = {}

        for adapter in self.adapters:
            platform_count = 0
            for loc in TARGET_LOCATIONS:
                try:
                    listings = await adapter.search(self.SEARCH_KEYWORDS, loc)
                    for listing in listings:
                        result = self.repo.upsert_listing(listing)
                        if result:
                            platform_count += 1
                except Exception as e:
                    logger.error(f"Adapter {adapter.platform_name} failed for {loc}: {e}")
                    self.log_action("scrape_error", f"{adapter.platform_name}/{loc}: {e}")

            counts[adapter.platform_name] = platform_count
            self.log_action("scrape_platform_done", f"{adapter.platform_name}: {platform_count} new listings")

        total = sum(counts.values())
        self.log_action("scrape_complete", f"Total new listings: {total}")
        return counts

    def run(self) -> dict[str, int]:
        """Synchronous wrapper."""
        return asyncio.run(self.run_async())
