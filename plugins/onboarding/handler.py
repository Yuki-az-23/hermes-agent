"""Hook callbacks for the onboarding plugin.

pre_gateway_dispatch: the single interception point. Runs before auth/pairing
and before the agent. Order: internal -> non-telegram/non-DM -> admin command
-> approved client (register docker override, allow) -> denylisted (skip
silently) -> unregistered /start (pending + notify admin) -> allow-all fallback.
"""
from __future__ import annotations

import logging
import os

from plugins.onboarding.commands import handle_admin_command
from plugins.onboarding.config import (
    admin_chat_id, client_docker_image, client_docker_network,
)
from plugins.onboarding.pending import PendingRequests
from plugins.onboarding.security import (
    is_admin, is_denylisted, rate_limited, client_container_volumes,
)
from plugins.onboarding.audit import append_audit

try:
    from tools.terminal_tool import register_task_env_overrides, clear_task_env_overrides
except Exception:  # terminal_tool or its deps unavailable (host test env, etc.)
    register_task_env_overrides = None
    clear_task_env_overrides = None

logger = logging.getLogger("plugins.onboarding")


async def _send(adapter, chat_id, content):
    try:
        await adapter.send(str(chat_id), content)
    except Exception as e:
        logger.warning("onboarding: send to %s failed: %s", chat_id, e)


async def on_pre_gateway_dispatch(event, gateway, session_store, **kwargs):
    src = getattr(event, "source", None)
    if src is None or getattr(event, "internal", False):
        return None
    platform_val = getattr(getattr(src, "platform", None), "value", "")
    if platform_val != "telegram":
        return None
    if getattr(src, "chat_type", "dm") != "dm":
        return None

    chat_id = str(getattr(src, "chat_id", ""))
    user_id = str(getattr(src, "user_id", "") or chat_id)
    text = getattr(event, "text", "") or ""
    adapters = getattr(gateway, "adapters", None) or {}
    plat_key = getattr(src, "platform", None)
    try:
        adapter = adapters.get(plat_key)
    except TypeError:  # plat_key unhashable (e.g. SimpleNamespace in fakes)
        adapter = adapters.get(platform_val)
    pairing_store = getattr(gateway, "pairing_store", None)

    # 3. Admin command from the admin chat.
    if is_admin(chat_id):
        reply = handle_admin_command(text, chat_id, pairing_store)
        if reply:
            if adapter is not None:
                await _send(adapter, chat_id, reply)
            return {"action": "skip", "reason": "onboarding-admin-command"}
        # Admin sent a non-command message -> let it reach the agent normally.
        return None

    # Open gateway: don't gate if the operator explicitly allow-alled everyone.
    if os.getenv("TELEGRAM_ALLOW_ALL_USERS", "").lower() in {"true", "1", "yes"}:
        return None

    # 4. Approved client: register per-session docker override, then allow.
    #    Fail-closed: if the sandbox override can't be registered, DENY the
    #    turn rather than run it unsandboxed in the default environment.
    if pairing_store is not None and pairing_store.is_approved("telegram", user_id):
        if _register_client_override(event, gateway, session_store, chat_id):
            return None
        append_audit("sandbox-unavailable", chat_id, admin_chat_id(),
                      "override registration failed; denied")
        return {"action": "skip", "reason": "onboarding-sandbox-unavailable"}

    # 5. Denylisted: skip silently.
    if is_denylisted(chat_id):
        append_audit("denylisted-start", chat_id, admin_chat_id(), "ignored")
        return {"action": "skip", "reason": "onboarding-denylisted"}

    # 6. Unregistered DM: rate-limit, create pending, notify admin, reply.
    if rate_limited(chat_id):
        return {"action": "skip", "reason": "onboarding-rate-limited"}
    pr = PendingRequests()
    pr.prune_expired()
    name = getattr(src, "user_name", "") or ""
    code = pr.create(chat_id, name, name, pairing_store) if pairing_store is not None else None
    if code is None:
        # PairingStore declined (its own rate-limit / max-pending). Skip quietly.
        return {"action": "skip", "reason": "onboarding-pairing-throttled"}
    admin = admin_chat_id()
    if adapter is not None and admin:
        await _send(adapter, admin,
            f"📥 Access request from {chat_id} ({name}).\n"
            f"Approve: /approve {chat_id}\nDeny: /deny {chat_id}")
        await _send(adapter, chat_id,
            "Hi! Your access request was sent to the admin. "
            "You'll be able to chat once approved. Please wait.")
    append_audit("request", chat_id, admin, f"code issued to {name}")
    return {"action": "skip", "reason": "onboarding-pending"}


def _register_client_override(event, gateway, session_store, chat_id) -> bool:
    """Register the client's per-session Docker env override so terminal +
    file tools run inside their sandbox container. Returns True on success,
    False if the override could NOT be registered (caller must fail-closed)."""
    if register_task_env_overrides is None:
        logger.warning("onboarding: terminal_tool unavailable; cannot sandbox %s", chat_id)
        return False
    try:
        entry = session_store.get_or_create_session(event.source)
        session_id = entry.session_id
    except Exception as e:
        logger.warning("onboarding: session lookup failed for %s: %s", chat_id, e)
        return False
    register_task_env_overrides(session_id, {
        "docker_image": client_docker_image(),
        "cwd": "/workspace",
        "docker_volumes": client_container_volumes(chat_id),
        "docker_network": client_docker_network(),
        "container_persistent": True,
    })
    return True


def on_pre_tool_call(tool_name="", args=None, **kwargs):
    """Defense-in-depth: a client's terminal/file tools already run inside their
    container (no other mounts). No additional blocking needed here for B2 —
    the container IS the boundary. Kept as a hook for future per-tool policy."""
    return None


def on_session_reset(session_id="", platform="", **kwargs):
    """Session rotated (/new): clear the old override so we don't leak env state.
    The next inbound turn re-registers via _register_client_override."""
    if clear_task_env_overrides is None or not session_id:
        return None
    try:
        clear_task_env_overrides(session_id)
    except Exception as e:
        logger.debug("onboarding: clear override failed: %s", e)
    return None