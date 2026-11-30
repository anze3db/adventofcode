"""Where `adventofcode login` keeps the session cookie, so every puzzle folder on the computer can use it."""

import os
import re
from pathlib import Path


def config_dir() -> Path:
    if base := os.getenv("XDG_CONFIG_HOME"):
        return Path(base) / "adventofcode"
    if os.name == "nt" and (appdata := os.getenv("APPDATA")):
        return Path(appdata) / "adventofcode"
    return Path.home() / ".config" / "adventofcode"


def saved_session_path() -> Path:
    return config_dir() / "session"


def read_saved_session() -> str | None:
    try:
        value = saved_session_path().read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return value or None


def save_session(session: str) -> Path:
    """Save the cookie in a file only its owner can read. Returns the file's path."""
    path = saved_session_path()
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    # Create the file with owner-only permissions before the secret goes into it.
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(f"{session}\n")
    path.chmod(0o600)  # The file may have existed with wider permissions.
    return path


def clean_session(value: str) -> str:
    """Accept what people paste: the bare value, `session=...`, quoted, or a whole Cookie header."""
    value = value.strip().strip("'\"")
    if match := re.search(r"(?:^|[;\s])session=([^;\s]+)", value):
        value = match[1]
    return value.strip().strip("'\"")
