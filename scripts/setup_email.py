"""Set up the Gmail account that sends the one-time codes: python scripts/setup_email.py

Needs an app password: https://myaccount.google.com/apppasswords (2-Step Verification must be on).
A trial message is sent to the same address. Only when that works are the settings written to .env.
"""
import getpass
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.core.config import settings  # noqa: E402
from backend.app.services import mailer  # noqa: E402


def write(values: dict[str, str]) -> None:
    path = ROOT / ".env"
    text = path.read_text(encoding="utf-8")
    for k, v in values.items():
        line = f"{k}={v}"
        text, n = re.subn(rf"^{k}=.*$", lambda _: line, text, flags=re.M)
        if not n:
            text = text.rstrip("\n") + f"\n{line}\n"
    path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    user = input("Gmail address that will send the codes: ").strip()
    password = re.sub(r"\s", "", getpass.getpass("App password (16 letters, not shown while you type): "))
    if not re.fullmatch(r"[^\s@]+@[^\s@]+\.[a-z]+", user, re.I) or not re.fullmatch(r"[a-z]{16}", password, re.I):
        raise SystemExit("That is not an address and a 16-letter app password. Your normal Gmail password does not work here. Nothing was changed.")
    values = {"EMAIL_PROVIDER": "smtp", "SMTP_HOST": "smtp.gmail.com", "SMTP_PORT": "587", "SMTP_USER": user, "SMTP_PASSWORD": password}
    for k, v in values.items():
        setattr(settings, k.lower(), int(v) if k == "SMTP_PORT" else v)
    try:
        mailer.send(user, "Nepal Constitution Explorer: trial message", "It works. Readers can now get their codes by email.\n")
    except mailer.MailError as e:
        raise SystemExit(f"Gmail did not accept it ({type(e.__cause__).__name__}). Check the address and the app password. Nothing was changed.")
    write(values)
    print("A trial message was sent to that address, and the settings are saved in .env. Restart the site to use them.")
