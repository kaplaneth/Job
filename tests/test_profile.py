"""Tests for user profile loading and methods."""

import json
from pathlib import Path

import pytest

from models.profile import UserProfile, load_profile


@pytest.fixture
def sample_profile_path(tmp_path: Path) -> Path:
    data = {
        "name": "Test User",
        "title": "Finance Professional",
        "summary": "5+ years in finance and crypto.",
        "target_locations": ["remote", "dubai"],
        "education": [
            {"degree": "MBA", "institution": "Test School", "certifications": ["CFA"]}
        ],
        "experience": [
            {
                "title": "Head of Trading",
                "years": "2022-present",
                "highlights": ["Managed $50M portfolio", "Built algo trading desk"],
            }
        ],
        "ventures": [{"name": "TestVenture", "type": "Web3"}],
        "core_skills": ["Python", "Trading", "DeFi"],
        "industries": ["Crypto", "Finance"],
        "network": ["Pantera"],
        "target_roles": ["Head of Trading", "Portfolio Manager"],
        "seniority_levels": ["senior", "head"],
        "min_experience_years": 5,
    }
    path = tmp_path / "profile.json"
    path.write_text(json.dumps(data))
    return path


def test_load_profile(sample_profile_path: Path) -> None:
    profile = load_profile(sample_profile_path)
    assert profile.name == "Test User"
    assert len(profile.core_skills) == 3
    assert "Python" in profile.core_skills


def test_embedding_text(sample_profile_path: Path) -> None:
    profile = load_profile(sample_profile_path)
    text = profile.to_embedding_text()
    assert "Trading" in text
    assert "Managed $50M portfolio" in text
    assert "Target roles:" in text


def test_profile_validation() -> None:
    with pytest.raises(Exception):
        UserProfile(name="")  # Missing required fields
