"""Core edit 1: terminal_tool container_config honours per-task
docker_volumes / docker_network / container_persistent overrides (override-wins)."""
import importlib

import pytest


@pytest.fixture
def terminal_tool(monkeypatch):
    import tools.terminal_tool as mod
    importlib.reload(mod)
    monkeypatch.setattr(mod, "_active_environments", {})
    monkeypatch.setattr(mod, "_task_env_overrides", {})
    monkeypatch.setattr(mod, "_creation_locks", {})
    return mod


def _build_container_config(terminal_tool, overrides):
    """Drive the same merge the production code will use, by calling the
    real override-resolution + the (post-edit) container_config build path
    through _get_env_config + the override-wins helper.

    We exercise the helper function directly so the test does not need a
    running Docker daemon."""
    cfg = terminal_tool._get_env_config()
    return terminal_tool._merge_container_config(cfg, overrides, "docker")


def test_docker_volumes_override_wins(terminal_tool):
    cfg = terminal_tool._get_env_config()
    # Pretend the global config mounts something sensitive.
    terminal_tool._task_env_overrides["sess_x"] = {"docker_image": "img",
        "docker_volumes": ["/opt/data/clients/123/workspace:/workspace:rw",
                           "/opt/data/building-blocks:/building-blocks:ro"]}
    overrides = terminal_tool.resolve_task_overrides("sess_x")
    cc = _build_container_config(terminal_tool, overrides)
    assert cc["docker_volumes"] == [
        "/opt/data/clients/123/workspace:/workspace:rw",
        "/opt/data/building-blocks:/building-blocks:ro",
    ]


def test_docker_volumes_falls_back_to_config_when_absent(terminal_tool):
    terminal_tool._task_env_overrides["sess_y"] = {"docker_image": "img"}  # no volumes
    overrides = terminal_tool.resolve_task_overrides("sess_y")
    cc = _build_container_config(terminal_tool, overrides)
    # Whatever the global config has, it is preserved (no override present).
    cfg = terminal_tool._get_env_config()
    assert cc["docker_volumes"] == cfg.get("docker_volumes", [])


def test_docker_network_override_wins(terminal_tool):
    terminal_tool._task_env_overrides["sess_n"] = {"docker_image": "img",
        "docker_network": False}
    overrides = terminal_tool.resolve_task_overrides("sess_n")
    cc = _build_container_config(terminal_tool, overrides)
    assert cc["docker_network"] is False


def test_container_persistent_override_wins(terminal_tool):
    terminal_tool._task_env_overrides["sess_p"] = {"docker_image": "img",
        "container_persistent": False}
    overrides = terminal_tool.resolve_task_overrides("sess_p")
    cc = _build_container_config(terminal_tool, overrides)
    assert cc["container_persistent"] is False