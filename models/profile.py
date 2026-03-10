"""Pydantic models for the user profile / resume data."""

import json
from pathlib import Path

from pydantic import BaseModel

from config.settings import DATA_DIR


class Education(BaseModel):
    degree: str
    institution: str
    certifications: list[str] = []


class Experience(BaseModel):
    title: str
    years: str
    highlights: list[str] = []


class Venture(BaseModel):
    name: str
    type: str


class UserProfile(BaseModel):
    name: str
    title: str
    summary: str
    target_locations: list[str]
    education: list[Education]
    experience: list[Experience]
    ventures: list[Venture]
    core_skills: list[str]
    industries: list[str]
    network: list[str]
    target_roles: list[str]
    seniority_levels: list[str]
    min_experience_years: int

    def to_embedding_text(self) -> str:
        """Flatten profile into a single text block for embedding."""
        parts = [
            self.summary,
            "Skills: " + ", ".join(self.core_skills),
            "Industries: " + ", ".join(self.industries),
            "Target roles: " + ", ".join(self.target_roles),
        ]
        for exp in self.experience:
            parts.append(f"{exp.title}: " + "; ".join(exp.highlights))
        return "\n".join(parts)


def load_profile(path: Path | None = None) -> UserProfile:
    """Load the user profile from JSON."""
    path = path or DATA_DIR / "profile.json"
    with open(path) as f:
        return UserProfile(**json.load(f))
