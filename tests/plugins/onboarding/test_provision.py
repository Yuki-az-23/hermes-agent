import json
from pathlib import Path

import pytest


def _make_template(tmp_path: Path) -> Path:
    """Create a fake template tree (mirrors the real New-ACCOUNT-TAMPLEATE
    shape: .claude/ + content dirs) and return its path."""
    tmpl = tmp_path / "template"
    (tmpl / ".claude").mkdir(parents=True)
    (tmpl / ".claude" / "settings.json").write_text("{}")
    (tmpl / "02_SandBox").mkdir()
    (tmpl / "02_SandBox" / "hello.txt").write_text("hi")
    return tmpl


def test_provision_copies_template_and_writes_registry(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    monkeypatch.setenv("HERMES_ONBOARDING_TEMPLATE_DIR", str(_make_template(tmp_path)))
    from plugins.onboarding import provision
    p = provision.provision_workspace("123", "Jafri")
    assert p == tmp_path / "clients" / "123"
    assert p.is_dir()
    # Template contents were copied — this IS the new user's base filesystem.
    assert (p / ".claude" / "settings.json").is_file()
    assert (p / "02_SandBox" / "hello.txt").read_text() == "hi"
    reg = json.loads((tmp_path / "clients" / "registry.json").read_text())
    assert reg["123"]["name"] == "Jafri"
    assert reg["123"]["status"] == "active"
    assert reg["123"]["workspace_path"] == str(p)


def test_provision_idempotent(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    monkeypatch.setenv("HERMES_ONBOARDING_TEMPLATE_DIR", str(_make_template(tmp_path)))
    from plugins.onboarding import provision
    provision.provision_workspace("123", "Jafri")
    provision.provision_workspace("123", "Jafri")  # no error, no duplicate
    reg = json.loads((tmp_path / "clients" / "registry.json").read_text())
    assert len(reg) == 1


def test_provision_missing_template_raises_and_rolls_back(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    monkeypatch.setenv("HERMES_ONBOARDING_TEMPLATE_DIR", str(tmp_path / "nope"))
    from plugins.onboarding import provision
    with pytest.raises(RuntimeError):
        provision.provision_workspace("123", "Jafri")
    # No partial client dir left behind.
    assert not (tmp_path / "clients" / "123").exists()


def test_revoke_marks_status(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    monkeypatch.setenv("HERMES_ONBOARDING_TEMPLATE_DIR", str(_make_template(tmp_path)))
    from plugins.onboarding import provision
    provision.provision_workspace("123", "Jafri")
    provision.revoke_workspace("123")
    reg = json.loads((tmp_path / "clients" / "registry.json").read_text())
    assert reg["123"]["status"] == "revoked"


def test_provision_rejects_unsafe_id(tmp_path, monkeypatch):
    """Path-traversal defense: a non-numeric chat_id must not become a clients
    subdirectory (would write clients/../admin/ etc). Fails closed — raises
    before touching the filesystem, so no partial dir is created."""
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    monkeypatch.setenv("HERMES_ONBOARDING_TEMPLATE_DIR", str(_make_template(tmp_path)))
    from plugins.onboarding import provision
    for bad in ("", "../admin", "..", "a/b", "foo", "-100"):
        with pytest.raises(ValueError):
            provision.provision_workspace(bad, "x")
    # Nothing was provisioned.
    assert not (tmp_path / "clients").exists() or not any(
        p.name not in ("registry.json",) for p in (tmp_path / "clients").iterdir()
    ) if (tmp_path / "clients").exists() else True