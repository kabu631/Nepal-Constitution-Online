"""Sending one-time codes by email. The connection is always encrypted, and neither the code nor the address is ever logged."""
from __future__ import annotations

import logging
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from ..core.config import ROOT, settings

log = logging.getLogger("constitution")
TEST_FILE = ROOT / "data" / "processed" / "test-mail.txt"
SITE = "Nepal Constitution Explorer"


class MailError(Exception):
    pass


def mode() -> str:
    """"live", "test" (messages are written to a file on this computer) or "off"."""
    if settings.email_provider == "test":
        return "test"
    return "live" if settings.email_provider == "smtp" and settings.smtp_host and settings.smtp_user and settings.smtp_password else "off"


def code_message(code: str, minutes: int) -> tuple[str, str]:
    """Subject and text, in both languages. The code is not in the subject, which a locked screen may show."""
    from ingestion.normalizers.text import to_nepali_digits
    return f"तपाईंको कोड / Your code: {SITE}", (
        f"{code}\n\n"
        f"माथिको अङ्क {SITE} मा तपाईंको कोड हो। यो {to_nepali_digits(minutes)} मिनेट काम गर्छ। यो कोड कसैलाई नदिनुहोस्।\n"
        f"तपाईंले माग्नुभएको होइन भने यो इमेल बेवास्ता गर्नुहोस्।\n\n"
        f"The number above is your code for {SITE}. It works for {minutes} minutes. Do not give it to anyone.\n"
        "If you did not ask for it, ignore this email.\n")


def send(address: str, subject: str, text: str) -> None:
    if mode() == "off":
        raise MailError("Email is not set up.")
    if mode() == "test":
        TEST_FILE.parent.mkdir(parents=True, exist_ok=True)
        with TEST_FILE.open("a", encoding="utf-8") as f:
            f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S}  {address}  {text.split(maxsplit=1)[0]}\n")
        return
    sender = settings.email_from or settings.smtp_user
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = subject, formataddr((SITE, sender)), address
    m["Message-ID"] = make_msgid(domain=sender.rpartition("@")[2] or None)
    m["Auto-Submitted"] = "auto-generated"
    m.set_content(text)
    tls = ssl.create_default_context()
    try:
        if settings.smtp_port == 465:
            server = smtplib.SMTP_SSL(settings.smtp_host, 465, timeout=15, context=tls)
        else:
            server = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15)
        with server:
            if settings.smtp_port != 465:
                server.starttls(context=tls)  # fails rather than going on unencrypted
            server.login(settings.smtp_user, settings.smtp_password.replace(" ", "") if "gmail" in settings.smtp_host else settings.smtp_password)
            server.send_message(m)
    except (smtplib.SMTPException, OSError, UnicodeError) as e:
        log.warning("email failed", extra={"fields": {"reason": type(e).__name__}})
        raise MailError("The message could not be sent.") from e
