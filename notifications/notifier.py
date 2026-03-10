"""Notification system — Telegram and Email alerts."""

from __future__ import annotations

import asyncio
from email.mime.text import MIMEText

import aiosmtplib
import httpx
from loguru import logger

from config.settings import (
    NOTIFICATION_EMAIL,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USER,
    TELEGRAM_BOT_TOKEN,
    TELEGRAM_CHAT_ID,
)


class TelegramNotifier:
    """Send notifications via Telegram bot."""

    def __init__(self) -> None:
        self.token = TELEGRAM_BOT_TOKEN
        self.chat_id = TELEGRAM_CHAT_ID
        self.enabled = bool(self.token and self.chat_id)

    async def send(self, message: str) -> bool:
        if not self.enabled:
            logger.debug("Telegram not configured, skipping notification")
            return False
        url = f"https://api.telegram.org/bot{self.token}/sendMessage"
        payload = {"chat_id": self.chat_id, "text": message, "parse_mode": "Markdown"}
        try:
            async with httpx.AsyncClient(timeout=15) as client:
                resp = await client.post(url, json=payload)
                resp.raise_for_status()
                logger.info("Telegram notification sent")
                return True
        except Exception as e:
            logger.warning(f"Telegram send failed: {e}")
            return False


class EmailNotifier:
    """Send notifications via email (SMTP)."""

    def __init__(self) -> None:
        self.enabled = bool(SMTP_USER and SMTP_PASSWORD and NOTIFICATION_EMAIL)

    async def send(self, subject: str, body: str) -> bool:
        if not self.enabled:
            logger.debug("Email not configured, skipping notification")
            return False
        msg = MIMEText(body)
        msg["From"] = SMTP_USER
        msg["To"] = NOTIFICATION_EMAIL
        msg["Subject"] = subject
        try:
            await aiosmtplib.send(
                msg,
                hostname=SMTP_HOST,
                port=SMTP_PORT,
                username=SMTP_USER,
                password=SMTP_PASSWORD,
                use_tls=False,
                start_tls=True,
            )
            logger.info("Email notification sent")
            return True
        except Exception as e:
            logger.warning(f"Email send failed: {e}")
            return False


class NotificationManager:
    """Unified interface for all notification channels."""

    def __init__(self) -> None:
        self.telegram = TelegramNotifier()
        self.email = EmailNotifier()

    async def send_all(self, message: str, subject: str = "Job Bot Alert") -> None:
        """Send to all configured channels."""
        await self.telegram.send(message)
        await self.email.send(subject=subject, body=message)

    def send_sync(self, message: str, subject: str = "Job Bot Alert") -> None:
        """Synchronous wrapper for use in non-async contexts."""
        try:
            loop = asyncio.get_running_loop()
            loop.create_task(self.send_all(message, subject))
        except RuntimeError:
            asyncio.run(self.send_all(message, subject))
