"""Security helpers: admin authz, denylist, rate-limit, client path/volume
computation. All state is file-based under <clients_dir>/../onboarding/ so it
survives gateway restarts. Atomic writes (temp+rename) everywhere."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import List

from plugins.onboarding.config import (
    admin_chat_id, building_blocks_dir, clients_dir,
    host_building_blocks_dir, host_clients_dir, rate_limit_window_seconds,
)


def is_admin(chat_id) -> bool:
    aid = admin_chat_id()
    return bool(aid) and str(chat_id) == str(aid)


def is_safe_client_id(chat_id) -> bool:
    """A client id must be a non-empty digit string. Telegram chat_ids are
    numeric; rejecting anything else closes a path-traversal vector (e.g.
    '../admin', '..', 'a/b', '') at the boundary that decides which host
    directory gets bind-mounted into a client container or written under
    clients_dir. This is the strictest rule that admits every real chat_id."""
    s = str(chat_id)
    return bool(s) and s.isdigit()


def _state_dir() -> Path:
    d = clients_dir().parent / "onboarding"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _load(path: Path) -> dict:
    if path.exists():
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save(path: Path, data: dict) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _denylist_path() -> Path:
    return _state_dir() / "denylist.json"


def is_denylisted(chat_id) -> bool:
    return str(chat_id) in _load(_denylist_path())


def add_to_denylist(chat_id) -> None:
    d = _load(_denylist_path())
    d[str(chat_id)] = {"blocked_at": time.time()}
    _save(_denylist_path(), d)


def _rate_path() -> Path:
    return _state_dir() / "rate-limit.json"


def rate_limited(chat_id) -> bool:
    """Return True if a pending request from *chat_id* is too recent.
    Records the request timestamp as a side effect when allowed."""
    p = _rate_path()
    d = _load(p)
    key = str(chat_id)
    now = time.time()
    last = d.get(key)
    if isinstance(last, (int, float)) and (now - last) < rate_limit_window_seconds():
        return True
    d[key] = now
    _save(p, d)
    return False


def client_workspace_path(chat_id) -> Path:
    """The client's root folder = a copy of the template tree. This whole
    folder is mounted rw at /workspace in the client's container, so the
    template's .claude/, 01_enterprice/, 02_SandBox/, 03_social/ all appear
    under /workspace for the agent."""
    if not is_safe_client_id(chat_id):
        raise ValueError(f"unsafe client id: {chat_id!r}")
    return clients_dir() / str(chat_id)


def client_container_volumes(chat_id) -> List[str]:
    """Docker -v specs for a client's container: workspace rw + building-blocks ro.
    Bind SOURCES are host-absolute paths (the Docker daemon resolves them, not
    the gateway container); TARGETS are in-sibling-container paths. These are
    the ONLY mounts — .env, other profiles, other clients are absent."""
    if not is_safe_client_id(chat_id):
        raise ValueError(f"unsafe client id: {chat_id!r}")
    ws = str(host_clients_dir() / str(chat_id))
    bb = str(host_building_blocks_dir())
    return [
        f"{ws}:/workspace:rw",
        f"{bb}:/building-blocks:ro",
    ]