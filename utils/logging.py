"""Centralized logging configuration using loguru."""

import sys

from loguru import logger

from config.settings import LOG_FILE, LOG_LEVEL


def setup_logging() -> None:
    """Configure application-wide logging."""
    logger.remove()  # Remove default handler

    # Console output
    logger.add(
        sys.stderr,
        level=LOG_LEVEL,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | "
               "<level>{level: <8}</level> | "
               "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
               "<level>{message}</level>",
    )

    # File output with rotation
    logger.add(
        LOG_FILE,
        level=LOG_LEVEL,
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} | {message}",
        rotation="10 MB",
        retention="30 days",
        compression="zip",
    )


setup_logging()
