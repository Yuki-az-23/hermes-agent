"""Plugin scaffold: register() wires the three hooks."""
def test_register_wires_three_hooks():
    from plugins.onboarding import register
    wired = []
    class Ctx:
        def register_hook(self, name, fn):
            wired.append((name, fn.__name__))
    register(Ctx())
    assert ("pre_gateway_dispatch", "on_pre_gateway_dispatch") in wired
    assert ("pre_tool_call", "on_pre_tool_call") in wired
    assert ("on_session_reset", "on_session_reset") in wired


"""handler: pre_gateway_dispatch interception + per-session docker override."""
import types


def _src(chat_id, user_id=None, chat_type="dm", platform="telegram", user_name=""):
    return types.SimpleNamespace(
        platform=types.SimpleNamespace(value=platform),
        chat_id=str(chat_id), chat_type=chat_type,
        user_id=str(user_id) if user_id is not None else str(chat_id),
        user_name=user_name,
    )


def _event(text, src, internal=False):
    return types.SimpleNamespace(text=text, source=src, internal=internal, message_id="1")


class FakePairingStore:
    def __init__(self, approved=()):
        self._approved = set(str(a) for a in approved); self.codes = {}
    def is_approved(self, platform, user_id):
        return str(user_id) in self._approved
    def generate_code(self, platform, user_id, user_name=""):
        c = f"CODE-{user_id}"; self.codes[user_id] = c; return c
    def approve_code(self, platform, code):
        for uid, c in self.codes.items():
            if c == code:
                self._approved.add(uid); return {"user_id": uid}
        return None
    def revoke(self, platform, user_id):
        return self._approved.discard(str(user_id)) or True


class FakeAdapter:
    def __init__(self):
        self.sent = []  # list of (chat_id, content)
    async def send(self, chat_id, content, reply_to=None, metadata=None):
        self.sent.append((str(chat_id), content))
        return types.SimpleNamespace(success=True, message_id="m1")


class FakeGateway:
    def __init__(self, pairing_store, adapter):
        self.pairing_store = pairing_store
        self.adapters = {"telegram": adapter}


class FakeSessionStore:
    def __init__(self):
        self.counter = 0
    def get_or_create_session(self, source):
        self.counter += 1
        return types.SimpleNamespace(session_id=f"sess-{source.chat_id}-{self.counter}")


def _setup(monkeypatch, tmp_path, approved=()):
    monkeypatch.setenv("HERMES_ONBOARDING_ADMIN_CHAT_ID", "858748220")
    monkeypatch.setenv("HERMES_ONBOARDING_CLIENTS_DIR", str(tmp_path / "clients"))
    monkeypatch.setenv("HERMES_ONBOARDING_BUILDING_BLOCKS_DIR", str(tmp_path / "bb"))
    tmpl = tmp_path / "template"
    (tmpl / ".claude").mkdir(parents=True)
    (tmpl / ".claude" / "settings.json").write_text("{}")
    monkeypatch.setenv("HERMES_ONBOARDING_TEMPLATE_DIR", str(tmpl))
    import plugins.onboarding.handler as h
    import plugins.onboarding.security as sec
    import plugins.onboarding.pending as pend
    sec._state_dir = lambda: tmp_path; pend._state_dir = lambda: tmp_path  # type: ignore
    ps = FakePairingStore(approved=approved)
    adapter = FakeAdapter()
    gw = FakeGateway(ps, adapter)
    ss = FakeSessionStore()
    return h, ps, adapter, gw, ss


def test_internal_event_passthrough(monkeypatch, tmp_path):
    h, *_ , gw, ss = _setup(monkeypatch, tmp_path)
    ev = _event("hi", _src("1"), internal=True)
    import asyncio
    out = asyncio.get_event_loop().run_until_complete(h.on_pre_gateway_dispatch(ev, gw, ss))
    assert out is None


def test_unregistered_start_creates_pending_and_notifies_admin(monkeypatch, tmp_path):
    h, ps, adapter, gw, ss = _setup(monkeypatch, tmp_path)
    ev = _event("/start", _src("123", user_name="Jafri"))
    import asyncio
    out = asyncio.get_event_loop().run_until_complete(h.on_pre_gateway_dispatch(ev, gw, ss))
    assert out == {"action": "skip", "reason": "onboarding-pending"}
    # Admin notified + user replied.
    admin_msgs = [c for cid, c in adapter.sent if cid == "858748220"]
    user_msgs = [c for cid, c in adapter.sent if cid == "123"]
    assert any("/approve 123" in m for m in admin_msgs)
    assert user_msgs  # user got a "please wait" reply


def test_approved_client_gets_docker_override_and_allowed(monkeypatch, tmp_path):
    h, ps, adapter, gw, ss = _setup(monkeypatch, tmp_path, approved=("123",))
    import asyncio, plugins.onboarding.handler as hmod
    overrides = {}
    hmod.register_task_env_overrides = lambda tid, ov: overrides.update({tid: ov})
    ev = _event("hello", _src("123"))
    out = asyncio.get_event_loop().run_until_complete(h.on_pre_gateway_dispatch(ev, gw, ss))
    assert out is None  # allow
    sess = next(k for k in overrides if k.startswith("sess-123"))
    ov = overrides[sess]
    assert ov["docker_image"]
    assert ov["cwd"] == "/workspace"
    assert any(":rw" in v and "/workspace" in v for v in ov["docker_volumes"])
    assert any(":ro" in v and "/building-blocks" in v for v in ov["docker_volumes"])


def test_admin_command_handled_and_skipped(monkeypatch, tmp_path):
    h, ps, adapter, gw, ss = _setup(monkeypatch, tmp_path)
    # Make a pending request first.
    import asyncio
    asyncio.get_event_loop().run_until_complete(
        h.on_pre_gateway_dispatch(_event("/start", _src("123", user_name="J")), gw, ss))
    adapter.sent.clear()
    out = asyncio.get_event_loop().run_until_complete(
        h.on_pre_gateway_dispatch(_event("/approve 123", _src("858748220")), gw, ss))
    assert out == {"action": "skip", "reason": "onboarding-admin-command"}
    assert any("approved" in c.lower() for cid, c in adapter.sent if cid == "858748220")


def test_non_admin_approve_ignored(monkeypatch, tmp_path):
    h, ps, adapter, gw, ss = _setup(monkeypatch, tmp_path)
    import asyncio
    out = asyncio.get_event_loop().run_until_complete(
        h.on_pre_gateway_dispatch(_event("/approve 123", _src("999")), gw, ss))
    # Non-admin /approve is not an admin command from this chat's perspective;
    # chat 999 is also unregistered -> treated as unregistered DM (pending), skipped.
    assert out == {"action": "skip", "reason": "onboarding-pending"}


def test_group_chat_not_intercepted(monkeypatch, tmp_path):
    h, ps, adapter, gw, ss = _setup(monkeypatch, tmp_path)
    import asyncio
    out = asyncio.get_event_loop().run_until_complete(
        h.on_pre_gateway_dispatch(_event("/start", _src("-100", chat_type="group")), gw, ss))
    assert out is None