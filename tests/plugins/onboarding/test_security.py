import json, time
from pathlib import Path


def test_is_admin_matches_string(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_ADMIN_CHAT_ID", "858748220")
    from plugins.onboarding import security
    assert security.is_admin(858748220) is True
    assert security.is_admin("858748220") is True
    assert security.is_admin(123) is False


def test_is_admin_disabled_when_unset(monkeypatch):
    monkeypatch.delenv("HERMES_ONBOARDING_ADMIN_CHAT_ID", raising=False)
    from plugins.onboarding import security
    assert security.is_admin(1) is False


def test_denylist_round_trip(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path))
    from plugins.onboarding import security
    security._state_dir = lambda: tmp_path  # type: ignore
    assert security.is_denylisted("123") is False
    security.add_to_denylist("123")
    assert security.is_denylisted("123") is True


def test_rate_limit_first_ok_then_throttled(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_RATE_LIMIT_SECONDS", "3600")
    from plugins.onboarding import security
    security._state_dir = lambda: tmp_path  # type: ignore
    assert security.rate_limited("999") is False   # first request allowed
    assert security.rate_limited("999") is True    # second within window throttled


def test_client_container_volumes(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    monkeypatch.setenv("HERMES_ONBOARDING_BUILDING_BLOCKS_DIR", str(tmp_path / "bb"))
    from plugins.onboarding import security
    vols = security.client_container_volumes("123")
    assert any(f"{tmp_path / 'clients' / '123'}:/workspace:rw" in v for v in vols)
    assert any(f"{tmp_path / 'bb'}:/building-blocks:ro" in v for v in vols)


def test_client_workspace_path_under_clients_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    from plugins.onboarding import security
    p = security.client_workspace_path("123")
    assert p == tmp_path / "clients" / "123"


def test_client_container_volumes_rejects_unsafe_id(tmp_path, monkeypatch):
    """Path-traversal defense: a non-numeric/empty chat_id must not become a
    bind-mount source path (would mount ../admin or the whole clients dir)."""
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    monkeypatch.setenv("HERMES_ONBOARDING_BUILDING_BLOCKS_DIR", str(tmp_path / "bb"))
    from plugins.onboarding import security
    import pytest
    for bad in ("", "../admin", "..", "a/b", "foo", "-100", None):
        with pytest.raises(ValueError):
            security.client_container_volumes(bad)


def test_client_workspace_path_rejects_unsafe_id(tmp_path, monkeypatch):
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    from plugins.onboarding import security
    import pytest
    for bad in ("", "../admin", "..", "a/b", "foo", "-100"):
        with pytest.raises(ValueError):
            security.client_workspace_path(bad)