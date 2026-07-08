"""Env-driven configuration for the onboarding plugin. All values come from
environment variables so nothing sensitive is committed and an operator can
reconfigure without a code change."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def admin_chat_id() -> Optional[str]:
    """The Telegram chat_id authorized to approve/deny/create clients.
    Sourced from HERMES_ONBOARDING_ADMIN_CHAT_ID. None = feature disabled."""
    v = os.getenv("HERMES_ONBOARDING_ADMIN_CHAT_ID", "").strip()
    return v or None


def clients_dir() -> Path:
    """Host-side directory holding per-client workspaces + registry.json.
    Defaults to <HERMES_HOME>/clients."""
    base = os.getenv("HERMES_ONBOARDING_CLIENTS_DIR", "").strip()
    if base:
        return Path(base)
    from hermes_constants import get_hermes_home
    return get_hermes_home() / "clients"


def building_blocks_dir() -> Path:
    """Host-side shared library mounted read-only into every client container.
    Deployment sets HERMES_ONBOARDING_BUILDING_BLOCKS_DIR=D:\\Hermes\\02_building_blocks\\Build_block."""
    base = os.getenv("HERMES_ONBOARDING_BUILDING_BLOCKS_DIR", "").strip()
    if base:
        return Path(base)
    from hermes_constants import get_hermes_home
    return get_hermes_home() / "building-blocks"


def template_dir() -> Path:
    """Host-side template tree copied as the base filesystem for each new
    client. Deployment sets HERMES_ONBOARDING_TEMPLATE_DIR=
    D:\\Hermes\\01_clients\\New-ACCOUNT-TAMPLEATE (note the folder's actual
    spelling on disk). Defaults to <clients_dir>/New-ACCOUNT-TAMPLEATE."""
    base = os.getenv("HERMES_ONBOARDING_TEMPLATE_DIR", "").strip()
    if base:
        return Path(base)
    return clients_dir() / "New-ACCOUNT-TAMPLEATE"


def host_clients_dir() -> Path:
    """Host-absolute path of the clients dir AS THE DOCKER DAEMON SEES IT —
    used as the bind-mount SOURCE for sibling client containers. Defaults to
    clients_dir() (the simple case: gateway runs on the host, no path
    duality). In a Docker-in-Docker gateway, set HERMES_ONBOARDING_HOST_CLIENTS_DIR
    to the real host path (D:\\Hermes\\01_clients) while HERMES_ONBOARDING_CLIENTS_DIR
    is the in-gateway mount path the plugin reads/writes through."""
    base = os.getenv("HERMES_ONBOARDING_HOST_CLIENTS_DIR", "").strip()
    if base:
        return Path(base)
    return clients_dir()


def host_building_blocks_dir() -> Path:
    """Host-absolute path of the building-blocks dir for bind-mount sources.
    Defaults to building_blocks_dir()."""
    base = os.getenv("HERMES_ONBOARDING_HOST_BUILDING_BLOCKS_DIR", "").strip()
    if base:
        return Path(base)
    return building_blocks_dir()


def client_docker_image() -> str:
    """Image used for per-client containers. Defaults to the gateway's
    TERMINAL_DOCKER_IMAGE so clients run the same base as the admin."""
    return (os.getenv("HERMES_ONBOARDING_CLIENT_IMAGE", "").strip()
            or os.getenv("TERMINAL_DOCKER_IMAGE", "").strip()
            or "hermes-agent:latest")


def client_docker_network() -> bool:
    """Whether client containers have network access. Default False
    (air-gapped) — clients reach the model via the host gateway process,
    not from inside their container, so they don't need network."""
    return os.getenv("HERMES_ONBOARDING_CLIENT_NETWORK", "0").strip() in {"1", "true", "yes", "on"}


def rate_limit_window_seconds() -> int:
    """Minimum seconds between pending requests from the same chat_id."""
    return int(os.getenv("HERMES_ONBOARDING_RATE_LIMIT_SECONDS", "3600"))


def pending_ttl_seconds() -> int:
    """Pending requests auto-prune after this many seconds."""
    return int(os.getenv("HERMES_ONBOARDING_PENDING_TTL_SECONDS", "259200"))  # 72h