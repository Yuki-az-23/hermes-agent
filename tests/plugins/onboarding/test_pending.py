import json
from pathlib import Path


class FakePairingStore:
    def __init__(self):
        self.codes = {}  # user_id -> code
    def generate_code(self, platform, user_id, user_name=""):
        code = f"CODE-{user_id}"
        self.codes[user_id] = code
        return code


def test_pending_create_and_get(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    from plugins.onboarding import pending
    pending._state_dir = lambda: tmp_path  # type: ignore
    ps = FakePairingStore()
    code = pending.PendingRequests().create("123", "Jafri", "jafri_x", ps)
    assert code == "CODE-123"
    assert pending.PendingRequests().get_code("123") == "CODE-123"


def test_pending_remove(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    from plugins.onboarding import pending
    pending._state_dir = lambda: tmp_path  # type: ignore
    ps = FakePairingStore()
    pr = pending.PendingRequests()
    pr.create("123", "Jafri", "jafri_x", ps)
    pr.remove("123")
    assert pr.get_code("123") is None


def test_audit_append(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    from plugins.onboarding import audit
    audit._state_dir = lambda: tmp_path  # type: ignore
    audit.append_audit("approve", "123", "858748220", "ok")
    log = (tmp_path / "audit.log").read_text(encoding="utf-8")
    assert "approve" in log and "123" in log and "858748220" in log