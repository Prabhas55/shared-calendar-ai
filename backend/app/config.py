"""Environment-driven config. Read at call time so tests can monkeypatch."""
import os

from dotenv import load_dotenv

load_dotenv()


def env(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def pairs(name: str) -> dict[str, str]:
    """Parse 'k1=v1;k2=v2' into a dict."""
    out: dict[str, str] = {}
    for chunk in env(name).split(";"):
        if "=" in chunk:
            k, v = chunk.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def default_tz() -> str:
    return env("DEFAULT_TZ", "Asia/Kolkata")
