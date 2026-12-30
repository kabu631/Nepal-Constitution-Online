"""Create the administrator password and signing secret in .env. Nothing is printed except where to look.

    python scripts/setup_admin.py            # generate a password and save it to .admin-password
    python scripts/setup_admin.py --prompt   # choose your own
"""
import getpass
import re
import secrets
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.app.core.security import hash_password  # noqa: E402

env = ROOT / ".env"
if not env.exists():
    shutil.copy(ROOT / ".env.example", env)
if "--prompt" in sys.argv:
    password = getpass.getpass("New administrator password (12+ characters): ")
    if len(password) < 12:
        raise SystemExit("Too short; nothing was changed.")
else:
    password = secrets.token_urlsafe(15)
    (ROOT / ".admin-password").write_text(password + "\n", encoding="utf-8")
text = env.read_text(encoding="utf-8")
for key, value in (("ADMIN_PASSWORD_HASH", hash_password(password)), ("ADMIN_TOKEN_SECRET", secrets.token_hex(32))):
    line = f"{key}={value}"
    text = re.sub(rf"(?m)^{key}=.*$", lambda _: line, text) if re.search(rf"(?m)^{key}=", text) else f"{text.rstrip()}\n{line}\n"
if not re.search(r"(?m)^ACCOUNT_SECRET=.+$", text):  # keep an existing one: changing it signs every reader out
    line = f"ACCOUNT_SECRET={secrets.token_hex(32)}"
    text = re.sub(r"(?m)^ACCOUNT_SECRET=.*$", line, text) if "ACCOUNT_SECRET=" in text else f"{text.rstrip()}\n{line}\n"
env.write_text(text, encoding="utf-8")
print("Saved the password hash to .env." + ("" if "--prompt" in sys.argv else " The password is in .admin-password: store it safely, then delete that file."))
