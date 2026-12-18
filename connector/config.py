"""Settings for the connector. Every value can be overridden with an environment variable."""
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent                      # the repo: connector/, business-side/, login-page/


def _origins(value):
    return [o.strip().rstrip("/") for o in value.split(",") if o.strip()]


def load_secret():
    """Signing key for session tokens. FRIN_SECRET wins; otherwise one is generated once and kept in data/.secret."""
    env = os.environ.get("FRIN_SECRET")
    if env:
        return env
    path = HERE / "data" / ".secret"
    path.parent.mkdir(exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_hex(32))
        try:
            path.chmod(0o600)
        except OSError:
            pass
    return path.read_text().strip()


@dataclass
class Settings:
    business_url: str = os.environ.get("FRIN_BUSINESS_URL", "http://127.0.0.1:5000")
    gateway_port: int = int(os.environ.get("FRIN_GATEWAY_PORT", "5001"))
    login_origins: list = field(default_factory=lambda: _origins(os.environ.get(
        "FRIN_LOGIN_ORIGINS", "http://localhost:5500,http://127.0.0.1:5500")))
    login_url: str = os.environ.get("FRIN_LOGIN_URL", "http://localhost:5500/login.html")
    business_db: str = os.environ.get("FRIN_BUSINESS_DB", str(ROOT / "business-side" / "api" / "instance" / "foodrescue.db"))
    users_db: str = os.environ.get("FRIN_USERS_DB", str(HERE / "data" / "connector.db"))
    session_hours: int = int(os.environ.get("FRIN_SESSION_HOURS", "8"))
    secret: str = ""

    def __post_init__(self):
        self.secret = self.secret or load_secret()
