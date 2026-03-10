"""Base agent interface that all agents implement."""

from abc import ABC, abstractmethod

from loguru import logger

from storage.repository import AuditRepository


class BaseAgent(ABC):
    """Every agent must implement `run` and declares its name for logging."""

    name: str = "base"

    def __init__(self) -> None:
        self.audit = AuditRepository()

    def log_action(self, action: str, details: str = "", job_id: int | None = None) -> None:
        """Write to both loguru and the audit table."""
        logger.info(f"[{self.name}] {action}: {details[:120]}")
        self.audit.log(agent=self.name, action=action, details=details, job_listing_id=job_id)

    @abstractmethod
    def run(self, *args, **kwargs):
        """Execute the agent's primary task."""
        ...
