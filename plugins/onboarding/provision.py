"""Per-client workspace provisioning. Transactional: mkdir workspace + write
registry; on any failure, roll back the partial dir and do not write registry.
Idempotent: re-provisioning an active client is a no-op + log. Revoking marks
status=revoked in the registry (files preserved for audit)."""
from __future__ import annotations

import json
import os
import shutil
import time
from pathlib import Path
from typing import List

from plugins.onboarding.config import clients_dir, template_dir
from plugins.onboarding.security import is_safe_client_id


def _registry_path() -> Path:
    return clients_dir() / "registry.json"


def _load_registry() -> dict:
    if _registry_path().exists():
        try:
            return json.loads(_registry_path().read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return {}
    return {}


def _save_registry(d: dict) -> None:
    p = _registry_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(d, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, p)


def provision_workspace(chat_id, name: str = "") -> Path:
    """Copy the template tree to clients/<chat_id>/ and register the client.
    The copied folder IS the workspace (mounted rw at /workspace). Idempotent:
    re-provisioning an active client is a no-op + log; dirs_exist_ok=True
    makes a re-provision after a partial failure safe."""
    if not is_safe_client_id(chat_id):
        # Fail closed BEFORE touching the filesystem: a non-numeric chat_id
        # (e.g. '../admin') must never become a clients/ subdirectory.
        raise ValueError(f"unsafe client id: {chat_id!r}")
    reg = _load_registry()
    key = str(chat_id)
    if key in reg and reg[key].get("status") == "active":
        return clients_dir() / key
    client_root = clients_dir() / key
    tmpl = template_dir()
    try:
        if not tmpl.exists():
            raise RuntimeError(f"template dir missing: {tmpl}")
        shutil.copytree(tmpl, client_root, dirs_exist_ok=True)
    except OSError as e:
        # Rollback: remove a partial copy so a retry starts clean.
        if client_root.exists():
            shutil.rmtree(client_root, ignore_errors=True)
        raise RuntimeError(f"provision failed for {key}: {e}") from e
    entry = reg.get(key, {})
    entry.update({
        "name": name or entry.get("name", ""),
        "status": "active",
        "provisioned_at": entry.get("provisioned_at") or time.time(),
        "workspace_path": str(client_root),
    })
    _save_registry({**reg, key: entry})
    return client_root


def revoke_workspace(chat_id) -> bool:
    reg = _load_registry()
    key = str(chat_id)
    if key not in reg:
        return False
    reg[key]["status"] = "revoked"
    reg[key]["revoked_at"] = time.time()
    _save_registry(reg)
    return True


def list_clients() -> List[dict]:
    return [{"chat_id": k, **v} for k, v in _load_registry().items()]