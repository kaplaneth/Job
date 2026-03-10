"""Tests for the Matcher Agent scoring logic."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest


@pytest.fixture
def mock_profile(tmp_path: Path):
    data = {
        "name": "Test User",
        "title": "Finance Pro",
        "summary": "Finance and Web3 expert",
        "target_locations": ["remote", "dubai", "abu dhabi"],
        "education": [{"degree": "MBA", "institution": "School", "certifications": []}],
        "experience": [
            {"title": "Trader", "years": "2020-now", "highlights": ["Algo trading", "Market making"]}
        ],
        "ventures": [],
        "core_skills": ["Algorithmic Trading", "Market Making", "Python", "DeFi", "Business Development"],
        "industries": ["Crypto", "Finance", "Web3"],
        "network": [],
        "target_roles": ["Head of Trading", "Portfolio Manager", "BD Lead"],
        "seniority_levels": ["senior", "head", "director"],
        "min_experience_years": 5,
    }
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data))
    return path


def test_keyword_scoring(mock_profile: Path) -> None:
    with patch("agents.matcher.load_profile") as mock_load:
        from models.profile import UserProfile

        profile = UserProfile(**json.loads(mock_profile.read_text()))
        mock_load.return_value = profile

        from agents.matcher import MatcherAgent

        agent = MatcherAgent()

        # Job with many matching keywords should score higher
        score_high = agent._keyword_score(
            "Looking for someone with Algorithmic Trading, Market Making, Python, and DeFi experience"
        )
        score_low = agent._keyword_score(
            "We need a graphic designer with Photoshop skills"
        )
        assert score_high > score_low


def test_location_scoring(mock_profile: Path) -> None:
    with patch("agents.matcher.load_profile") as mock_load:
        from models.profile import UserProfile

        profile = UserProfile(**json.loads(mock_profile.read_text()))
        mock_load.return_value = profile

        from agents.matcher import MatcherAgent

        agent = MatcherAgent()

        assert agent._location_score("Remote") == 1.0
        assert agent._location_score("Dubai, UAE") == 1.0
        assert agent._location_score("Abu Dhabi") == 1.0
        assert agent._location_score("New York, NY") == 0.0


def test_role_title_scoring(mock_profile: Path) -> None:
    with patch("agents.matcher.load_profile") as mock_load:
        from models.profile import UserProfile

        profile = UserProfile(**json.loads(mock_profile.read_text()))
        mock_load.return_value = profile

        from agents.matcher import MatcherAgent

        agent = MatcherAgent()

        score_match = agent._role_title_score("Head of Trading")
        score_partial = agent._role_title_score("Trading Analyst")
        score_none = agent._role_title_score("UX Designer")
        assert score_match > score_partial
        assert score_partial > score_none


def test_composite_score(mock_profile: Path) -> None:
    with patch("agents.matcher.load_profile") as mock_load:
        from models.profile import UserProfile

        profile = UserProfile(**json.loads(mock_profile.read_text()))
        mock_load.return_value = profile

        from agents.matcher import MatcherAgent

        agent = MatcherAgent()

        score, rationale = agent.score(
            title="Head of Trading",
            company="CryptoFund",
            location="Remote",
            description="We need a senior head of algorithmic trading with DeFi and market making experience. Python required.",
        )
        assert score > 0
        assert isinstance(rationale, str)
