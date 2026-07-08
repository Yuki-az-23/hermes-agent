"""Append-only audit log. One JSON line per approve/deny/provision/revoke."""
from __future__ import annotations

import json
import time
from pathlib import Path

from plugins.onboarding.config import clients_dir


def _state_dir() -> Path:
    d = clients_dir().parent / "onboarding"
    d.mkdir(parents=True, exist_ok=True)
    return d


def append_audit(action: str, chat_id, admin, detail: str = "") -> None:
    entry = {
        "ts": time.time(), "action": action, "chat_id": str(chat_id),
        "admin": str(admin), "detail": detail,
    }
    with open(_state_dir() / "audit.log", "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")