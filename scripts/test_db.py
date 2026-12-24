"""Simple DB connectivity diagnostic.

Usage:
  python scripts/test_db.py

It reads `DB_URL` or the individual `DB_USER` / `DB_PASSWORD` / `DB_HOST` / `DB_PORT` / `DB_NAME`
environment variables and performs:
  - TCP reachability check to the DB host/port
  - SQLAlchemy connect() attempt (prints exception type/message on failure)

The script never prints passwords; it masks usernames when showing the URL.
"""

from urllib.parse import urlparse, quote_plus
import os
import socket
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "database" / ".env")


def _normalize_db_host_port(host_value: str | None, port_value: str | None):
    host = (host_value or "localhost").strip()
    port = int(port_value or "3306")

    if ":" in host and host.count(":") == 1:
        candidate_host, candidate_port = host.rsplit(":", 1)
        if candidate_port.isdigit():
            host = candidate_host
            port = int(candidate_port)

    return host, port


def _is_placeholder(val: str) -> bool:
    if not val:
        return True
    v = str(val).strip().lower()
    placeholders = ("user", "password", "your_mysql_user", "your_mysql_password", "changeme", "replace_me")
    return any(p in v for p in placeholders)


def mask(s: str) -> str:
    if not s:
        return ""
    s = str(s)
    if len(s) <= 2:
        return "*" * len(s)
    return s[0] + "*" * (len(s) - 2) + s[-1]


def main():
    db_url = os.environ.get("DB_URL")

    if db_url:
        parsed = urlparse(db_url)
        host = parsed.hostname or os.environ.get("DB_HOST") or "localhost"
        port = parsed.port or int(os.environ.get("DB_PORT", "3306"))
        host, port = _normalize_db_host_port(host, str(port))
        user = parsed.username or os.environ.get("DB_USER")
        print(f"Using DB_URL (user={mask(user)}, host={host}, port={port})")
    else:
        db_user = os.environ.get("DB_USER")
        db_password = os.environ.get("DB_PASSWORD")
        host, port = _normalize_db_host_port(os.environ.get("DB_HOST"), os.environ.get("DB_PORT"))
        db_name = os.environ.get("DB_NAME")

        if any(_is_placeholder(v) for v in (db_user, db_password, host, db_name)):
            print("Missing or placeholder DB environment variables. Fill .env or set DB_URL.")
            print("See .env.example for the expected variables.")
            sys.exit(2)

        user = db_user
        # construct a full URL for SQLAlchemy (do not print the password)
        db_url = f"mysql+pymysql://{db_user}:{quote_plus(db_password)}@{host}:{port}/{db_name}"
        print(f"Using constructed DB_URL (user={mask(user)}, host={host}, port={port})")

    # TCP reachability check
    print("\nChecking TCP reachability...")
    try:
        with socket.create_connection((host, port), timeout=3):
            print(f"TCP: {host}:{port} reachable")
    except Exception as e:
        print(f"TCP: cannot reach {host}:{port} — {type(e).__name__}: {e}")
        print("If the host is remote, ensure the server allows connections from your IP and the port is open.")

    # Attempt SQLAlchemy connection
    print("\nAttempting SQLAlchemy connect() (will not print secrets)...")
    try:
        engine = create_engine(db_url, pool_pre_ping=True)
        with engine.connect() as conn:
            print("SQLAlchemy: connection successful")
    except SQLAlchemyError as e:
        print(f"SQLAlchemy error: {type(e).__name__}: {e}")
        print("Common causes: wrong user/password, user lacks privileges, or database does not exist.")
        sys.exit(3)
    except Exception as e:
        print(f"Unexpected error: {type(e).__name__}: {e}")
        sys.exit(4)


if __name__ == "__main__":
    main()
