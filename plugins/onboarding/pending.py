"""chat_id -> pairing-code glue. PairingStore stores pending codes keyed by a
random entry_id (not chat_id) and hashed; we keep the chat_id->code mapping so
the admin can approve by chat_id (look up the code, call pairing_store.approve_code).
Atomic JSON; pruned at TTL."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Optional

from plugins.onboarding.config import clients_dir, pending_ttl_seconds


def _state_dir() -> Path:
    d = clients_dir().parent / "onboarding"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _path() -> Path:
    return _state_dir() / "pending-requests.json"


def _load() -> dict:
    if _path().exists():
        try:
            return json.loads(_path().read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save(d: dict) -> None:
    p = _path()
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


class PendingRequests:
    def create(self, chat_id, name: str, username: str, pairing_store) -> Optional[str]:
        """Generate a pairing code via *pairing_store* and record chat_id->code.
        Returns the code, or None if PairingStore rate-limited / max-pending."""
        code = pairing_store.generate_code("telegram", str(chat_id), name or username or "")
        if not code:
            return None
        d = _load()
        d[str(chat_id)] = {
            "code": code, "name": name, "username": username,
            "created_at": time.time(),
        }
        _save(d)
        return code

    def get_code(self, chat_id) -> Optional[str]:
        return (d[str(chat_id)]["code"]) if str(chat_id) in (d := _load()) else None

    def get(self, chat_id) -> Optional[dict]:
        return _load().get(str(chat_id))

    def remove(self, chat_id) -> None:
        d = _load()
        d.pop(str(chat_id), None)
        _save(d)

    def list_pending(self) -> list:
        return [{"chat_id": k, **v} for k, v in _load().items()]

    def prune_expired(self) -> int:
        ttl = pending_ttl_seconds()
        d = _load()
        now = time.time()
        expired = [k for k, v in d.items()
                   if isinstance(v.get("created_at"), (int, float)) and now - v["created_at"] > ttl]
        for k in expired:
            d.pop(k, None)
        if expired:
            _save(d)
        return len(expired)