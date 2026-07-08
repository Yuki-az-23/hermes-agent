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