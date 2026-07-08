"""Admin slash-command dispatch. Pure function: parse text, act, return reply.
Security: every entry point checks is_admin(chat_id) first; non-admin -> ''.
Commands:
  /approve <chat_id>     approve a pending request, provision, allow access
  /deny <chat_id>        deny + denylist + remove pending
  /newuser <chat_id> [name...]   create a client without a /start request
  /revoke <chat_id>      revoke access + mark workspace revoked
  /pending               list pending requests
  /clients               list provisioned clients
"""
from __future__ import annotations

from plugins.onboarding.security import is_admin, add_to_denylist
from plugins.onboarding.pending import PendingRequests
from plugins.onboarding.provision import (
    provision_workspace, revoke_workspace, list_clients,
)
from plugins.onboarding.audit import append_audit


_ADMIN_CMDS = ("/approve", "/deny", "/newuser", "/revoke", "/pending", "/clients")


def _is_admin_cmd(text: str) -> bool:
    parts = (text or "").strip().split(maxsplit=1)
    head = parts[0].lower() if parts else ""
    return head in _ADMIN_CMDS


def handle_admin_command(text: str, chat_id, pairing_store) -> str:
    if not is_admin(chat_id):
        return ""
    if not _is_admin_cmd(text):
        return ""
    parts = (text or "").strip().split()
    cmd = parts[0].lower()
    pr = PendingRequests()

    if cmd == "/approve":
        if len(parts) < 2:
            return "Usage: /approve <chat_id>"
        target = parts[1]
        code = pr.get_code(target)
        if not code:
            return f"No pending request for {target}."
        res = pairing_store.approve_code("telegram", code)
        if not res:
            return f"Approve failed (invalid/expired code) for {target}."
        provision_workspace(target, pr.get(target) and pr.get(target).get("name") or "")
        pr.remove(target)
        append_audit("approve", target, chat_id, "provisioned")
        return f"✅ Approved {target}. Workspace provisioned. They can now talk to the bot."

    if cmd == "/deny":
        if len(parts) < 2:
            return "Usage: /deny <chat_id>"
        target = parts[1]
        add_to_denylist(target)
        pr.remove(target)
        append_audit("deny", target, chat_id, "denylisted")
        return f"🚫 Denied {target} and added to denylist."

    if cmd == "/newuser":
        if len(parts) < 2:
            return "Usage: /newuser <chat_id> [name]"
        target = parts[1]
        name = " ".join(parts[2:]) if len(parts) > 2 else ""
        # Generate+approve a code in one shot so PairingStore admits them.
        code = pairing_store.generate_code("telegram", target, name)
        if code:
            pairing_store.approve_code("telegram", code)
        provision_workspace(target, name)
        append_audit("newuser", target, chat_id, name)
        return f"✅ Created client {target} ({name or 'no name'}). Workspace provisioned."

    if cmd == "/revoke":
        if len(parts) < 2:
            return "Usage: /revoke <chat_id>"
        target = parts[1]
        pairing_store.revoke("telegram", target)
        revoke_workspace(target)
        append_audit("revoke", target, chat_id, "revoked")
        return f"🔒 Revoked {target}. Access removed; workspace preserved."

    if cmd == "/pending":
        items = pr.list_pending()
        if not items:
            return "No pending requests."
        lines = [f"- {i['chat_id']}: {i.get('name','')} @{i.get('username','')}" for i in items]
        return "Pending requests:\n" + "\n".join(lines)

    if cmd == "/clients":
        items = list_clients()
        if not items:
            return "No clients."
        lines = [f"- {i['chat_id']}: {i.get('name','')} [{i.get('status','')}]" for i in items]
        return "Clients:\n" + "\n".join(lines)

    return ""