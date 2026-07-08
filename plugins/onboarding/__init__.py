"""Onboarding plugin — Telegram client-workspace auto-provisioning (B2)."""
from plugins.onboarding.handler import (
    on_pre_gateway_dispatch,
    on_pre_tool_call,
    on_session_reset,
)

__all__ = [
    "register",
    "on_pre_gateway_dispatch",
    "on_pre_tool_call",
    "on_session_reset",
]


def register(ctx) -> None:
    """Plugin entry point — called by the Hermes plugin system."""
    ctx.register_hook("pre_gateway_dispatch", on_pre_gateway_dispatch)
    ctx.register_hook("pre_tool_call", on_pre_tool_call)
    ctx.register_hook("on_session_reset", on_session_reset)