"""Hook callbacks for the onboarding plugin. Filled in across later tasks."""
from __future__ import annotations


def on_pre_gateway_dispatch(event, gateway, session_store, **kwargs):
    return None


def on_pre_tool_call(tool_name="", args=None, **kwargs):
    return None


def on_session_reset(session_id="", platform="", **kwargs):
    return None