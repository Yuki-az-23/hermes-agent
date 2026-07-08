"""Adversarial cases for the onboarding plugin."""
import asyncio, types


def _src(chat_id, chat_type="dm", platform="telegram", user_name=""):
    return types.SimpleNamespace(
        platform=types.SimpleNamespace(value=platform),
        chat_id=str(chat_id), chat_type=chat_type,
        user_id=str(chat_id), user_name=user_name,
    )


def _event(text, src, internal=False):
    return types.SimpleNamespace(text=text, source=src, internal=internal, message_id="1")


class FakePairingStore:
    def __init__(self): self.codes = {}
    def is_approved(self, p, u): return False
    def generate_code(self, p, u, n=""): c = f"C-{u}"; self.codes[u] = c; return c
    def approve_code(self, p, c): return None
    def revoke(self, p, u): return True


class FakeAdapter:
    def __init__(self): self.sent = []
    async def send(self, chat_id, content, reply_to=None, metadata=None):
        self.sent.append((str(chat_id), content))


class FakeGateway:
    def __init__(self, ps, adapter): self.pairing_store = ps; self.adapters = {"telegram": adapter}


class FakeSessionStore:
    def get_or_create_session(self, source):
        return types.SimpleNamespace(session_id=f"sess-{source.chat_id}")


def _run(monkeypatch, tmp_path, ev, approved=(), pairing_store=None):
    monkeypatch.setenv("HERMES_ONBOARDING_ADMIN_CHAT_ID", "858748220")
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "c"))
    monkeypatch.setenv("HERMES_ONBOARDING_BUILDING_BLOCKS_DIR", str(tmp_path / "bb"))
    import plugins.onboarding.handler as h
    import plugins.onboarding.security as sec
    import plugins.onboarding.pending as pend
    sec._state_dir = lambda: tmp_path; pend._state_dir = lambda: tmp_path  # type: ignore
    ps = pairing_store or FakePairingStore()
    gw = FakeGateway(ps, FakeAdapter())
    return asyncio.get_event_loop().run_until_complete(h.on_pre_gateway_dispatch(ev, gw, FakeSessionStore())), gw


def test_forged_admin_chat_id_cannot_approve(monkeypatch, tmp_path):
    # A non-admin chat sends /approve for someone else. Must NOT call
    # approve_code (FakePairingStore.approve_code returns None and would be
    # recorded as an admin audit entry if it ran). Assert the chat is treated
    # as unregistered, not as admin.
    out, gw = _run(monkeypatch, tmp_path, _event("/approve 123", _src("999")))
    assert out == {"action": "skip", "reason": "onboarding-pending"}


def test_denylisted_start_silent(monkeypatch, tmp_path):
    from plugins.onboarding import security
    out, gw = _run(monkeypatch, tmp_path, _event("/start", _src("123")))
    # Now denylist 123 and retry.
    security._state_dir = lambda: tmp_path  # type: ignore
    security.add_to_denylist("123")
    out2, gw2 = _run(monkeypatch, tmp_path, _event("/start", _src("123")))
    assert out2 == {"action": "skip", "reason": "onboarding-denylisted"}
    # No reply sent to the denylisted user on the second attempt.
    assert not any(cid == "123" for cid, _ in gw2.adapters["telegram"].sent)


def test_group_chat_not_intercepted(monkeypatch, tmp_path):
    out, _ = _run(monkeypatch, tmp_path, _event("/start", _src("-100", chat_type="group")))
    assert out is None


def test_non_telegram_not_intercepted(monkeypatch, tmp_path):
    out, _ = _run(monkeypatch, tmp_path, _event("/start", _src("123", platform="discord")))
    assert out is None


def test_missing_pairing_store_does_not_crash(monkeypatch, tmp_path):
    import plugins.onboarding.handler as h
    import plugins.onboarding.security as sec
    import plugins.onboarding.pending as pend
    monkeypatch.setenv("HERMES_ONBOARDING_ADMIN_CHAT_ID", "858748220")
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "c"))
    sec._state_dir = lambda: tmp_path; pend._state_dir = lambda: tmp_path  # type: ignore
    gw = FakeGateway(None, FakeAdapter())
    out = asyncio.get_event_loop().run_until_complete(
        h.on_pre_gateway_dispatch(_event("/start", _src("123")), gw, FakeSessionStore()))
    # No pairing_store -> cannot issue a code -> skip quietly, no crash.
    assert out["action"] == "skip"


def test_override_mounts_only_workspace_and_building_blocks(monkeypatch, tmp_path):
    import plugins.onboarding.security as sec
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "c"))
    monkeypatch.setenv("HERMES_ONBOARDING_BUILDING_BLOCKS_DIR", str(tmp_path / "bb"))
    vols = sec.client_container_volumes("123")
    assert len(vols) == 2
    assert sum(":rw" in v for v in vols) == 1
    assert sum(":ro" in v for v in vols) == 1
    # No .env, no other clients, no hermes home root mounted.
    joined = " ".join(vols)
    assert ".env" not in joined
    # The workspace path is THIS client's only (the copied template root).
    assert (str(tmp_path / "c" / "123") + ":/workspace:rw") in joined


class _RaisingSessionStore:
    def get_or_create_session(self, source):
        raise RuntimeError("session store down")


class _ApprovedPS:
    def is_approved(self, platform, user_id):
        return True


def test_approved_client_fail_closed_when_override_registration_fails(monkeypatch, tmp_path):
    """CQ-1 regression: if the sandbox override can't be registered (session
    lookup throws), an approved client must be DENIED (skip), NOT allowed to
    run unsandboxed in the default environment. Fail-closed, not fail-open."""
    import plugins.onboarding.handler as h
    import plugins.onboarding.security as sec
    import plugins.onboarding.pending as pend
    import plugins.onboarding.audit as aud
    monkeypatch.setenv("HERMES_ONBOARDING_ADMIN_CHAT_ID", "858748220")
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "c"))
    monkeypatch.setenv("HERMES_ONBOARDING_BUILDING_BLOCKS_DIR", str(tmp_path / "bb"))
    sec._state_dir = lambda: tmp_path  # type: ignore
    pend._state_dir = lambda: tmp_path  # type: ignore
    aud._state_dir = lambda: tmp_path  # type: ignore
    gw = FakeGateway(_ApprovedPS(), FakeAdapter())
    out = asyncio.get_event_loop().run_until_complete(
        h.on_pre_gateway_dispatch(_event("hello", _src("123")), gw, _RaisingSessionStore()))
    assert out == {"action": "skip", "reason": "onboarding-sandbox-unavailable"}