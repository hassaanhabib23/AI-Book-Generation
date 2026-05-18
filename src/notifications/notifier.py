from __future__ import annotations

import logging
import smtplib
from email.mime.text import MIMEText

import httpx

logger = logging.getLogger(__name__)

from src.config import (
    NOTIFY_EMAIL_FROM,
    NOTIFY_EMAIL_TO,
    SMTP_HOST,
    SMTP_PASSWORD,
    SMTP_PORT,
    SMTP_USER,
    TEAMS_WEBHOOK_URL,
)


class Notifier:
    def send(self, subject: str, body: str) -> None:
        try:
            self._send_email(subject, body)
        except Exception as exc:
            logger.warning("Email notification failed: %s", exc)
        try:
            self._send_teams(subject, body)
        except Exception as exc:
            logger.warning("Teams notification failed: %s", exc)

    def _send_email(self, subject: str, body: str) -> None:
        if not all([SMTP_HOST, SMTP_USER, SMTP_PASSWORD, NOTIFY_EMAIL_TO, NOTIFY_EMAIL_FROM]):
            return
        msg = MIMEText(body)
        msg["Subject"] = subject
        msg["From"] = NOTIFY_EMAIL_FROM
        msg["To"] = NOTIFY_EMAIL_TO
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(NOTIFY_EMAIL_FROM, [NOTIFY_EMAIL_TO], msg.as_string())

    def _send_teams(self, subject: str, body: str) -> None:
        if not TEAMS_WEBHOOK_URL:
            return
        payload = {
            "@type": "MessageCard",
            "@context": "http://schema.org/extensions",
            "summary": subject,
            "themeColor": "0078D7",
            "title": subject,
            "text": body,
        }
        httpx.post(TEAMS_WEBHOOK_URL, json=payload, timeout=15.0).raise_for_status()
