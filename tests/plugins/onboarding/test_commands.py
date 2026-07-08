import json
from pathlib import Path


class FakePairingStore:
    def __init__(self):
        self.codes = {}; self.approved = {}
    def generate_code(self, platform, user_id, user_name=""):
        code = f"CODE-{user_id}"; self.codes[user_id] = code; return code
    def approve_code(self, platform, code):
        for uid, c in self.codes.items():
            if c == code:
                self.approved[uid] = {"user_name": "", "approved_at": 0}
                return {"user_id": uid, "user_name": ""}
        return None
    def revoke(self, platform, user_id):
        return self.approved.pop(user_id, None) is not None


def _setup(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_ADMIN_CHAT_ID", "858748220")
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    tmpl = tmp_path / "template"
    (tmpl / ".claude").mkdir(parents=True)
    (tmpl / ".claude" / "settings.json").write_text("{}")
    monkeypatch.setenv("HERMES_ONBOARDING_TEMPLATE_DIR", str(tmpl))
    from plugins.onboarding import pending, provision
    pending._state_dir = lambda: tmp_path  # type: ignore
    return FakePairingStore()


def test_approve_full_flow(tmp_path, monkeypatch):
    ps = _setup(tmp_path, monkeypatch)
    from plugins.onboarding import commands, pending
    # A pending request exists for chat 123.
    pending.PendingRequests().create("123", "Jafri", "jafri_x", ps)
    reply = commands.handle_admin_command("/approve 123", "858748220", ps)
    assert "approved" in reply.lower() or "welcome" in reply.lower()
    assert ps.is_approved_telegram("123") if hasattr(ps, "is_approved_telegram") else "123" in ps.approved
    # Workspace provisioned (template copied to clients/123/).
    assert (tmp_path / "clients" / "123").is_dir()
    assert (tmp_path / "clients" / "123" / ".claude" / "settings.json").is_file()


def test_non_admin_ignored(tmp_path, monkeypatch):
    ps = _setup(tmp_path, monkeypatch)
    from plugins.onboarding import commands
    assert commands.handle_admin_command("/approve 123", "999", ps) == ""


def test_deny_adds_denylist(tmp_path, monkeypatch):
    ps = _setup(tmp_path, monkeypatch)
    from plugins.onboarding import commands, pending, security
    pending.PendingRequests().create("123", "Jafri", "j", ps)
    security._state_dir = lambda: tmp_path  # type: ignore
    reply = commands.handle_admin_command("/deny 123", "858748220", ps)
    assert security.is_denylisted("123")
    assert pending.PendingRequests().get_code("123") is None


def test_newuser_skips_pending(tmp_path, monkeypatch):
    ps = _setup(tmp_path, monkeypatch)
    from plugins.onboarding import commands
    reply = commands.handle_admin_command("/newuser 456 Bob", "858748220", ps)
    assert "456" in reply
    assert (tmp_path / "clients" / "456").is_dir()


def test_pending_lists(tmp_path, monkeypatch):
    ps = _setup(tmp_path, monkeypatch)
    from plugins.onboarding import commands, pending
    pending.PendingRequests().create("123", "Jafri", "j", ps)
    reply = commands.handle_admin_command("/pending", "858748220", ps)
    assert "123" in reply and "Jafri" in reply


def test_clients_lists(tmp_path, monkeypatch):
    ps = _setup(tmp_path, monkeypatch)
    from plugins.onboarding import commands, provision
    provision.provision_workspace("123", "Jafri")
    reply = commands.handle_admin_command("/clients", "858748220", ps)
    assert "123" in reply


def test_empty_and_whitespace_text_ignored(tmp_path, monkeypatch):
    """An admin sticker/photo (text=None/"") must not crash the dispatcher;
    it returns '' like any other non-command. Regression for the IndexError
    on empty split in _is_admin_cmd."""
    ps = _setup(tmp_path, monkeypatch)
    from plugins.onboarding import commands
    for text in (None, "", "   ", "\n\t "):
        assert commands.handle_admin_command(text, "858748220", ps) == ""


def test_non_admin_empty_text_ignored(tmp_path, monkeypatch):
    """Non-admin + empty text: still '' (is_admin gate short-circuits first)."""
    ps = _setup(tmp_path, monkeypatch)
    from plugins.onboarding import commands
    assert commands.handle_admin_command(None, "999", ps) == ""
    assert commands.handle_admin_command("", "999", ps) == ""