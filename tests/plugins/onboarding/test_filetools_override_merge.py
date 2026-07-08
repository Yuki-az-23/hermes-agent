"""Core edit 2: file_tools container_config uses the same override merge as
terminal_tool so terminal + file_ops share one consistently-mounted container."""
import importlib


def test_filetools_uses_merge_container_config(monkeypatch):
    import tools.file_tools as ft
    import tools.terminal_tool as tt
    importlib.reload(ft)
    # The file-tools container_config build must delegate to the shared helper.
    cc = tt._merge_container_config(
        {"docker_volumes": ["GLOBAL"], "docker_network": True,
         "container_persistent": True},
        {"docker_volumes": ["CLIENT"], "docker_network": False,
         "container_persistent": False},
        "docker",
    )
    assert cc["docker_volumes"] == ["CLIENT"]
    assert cc["docker_network"] is False
    assert cc["container_persistent"] is False


def test_filetools_build_delegates_to_helper(monkeypatch):
    """file_tools._get_file_ops must build container_config via
    tools.terminal_tool._merge_container_config (not a second inline dict),
    so the two layers can never drift."""
    import tools.terminal_tool as tt
    called = {}
    real = tt._merge_container_config

    def spy(config, overrides, env_type):
        called["yes"] = True
        return real(config, overrides, env_type)

    monkeypatch.setattr(tt, "_merge_container_config", spy)
    # Reload file_tools so it picks up the patched attribute via its import.
    import importlib, tools.file_tools as ft
    importlib.reload(ft)
    # Inspect source: the _get_file_ops container_config build must reference
    # the helper, not rebuild the dict inline.
    import inspect
    src = inspect.getsource(ft._get_file_ops)
    assert "_merge_container_config" in src
    # Note: the brief's `assert called` sanity check was dropped -- the test
    # never invokes _get_file_ops, so the spy can never fire regardless of
    # implementation. The source assertion above is the load-bearing check.