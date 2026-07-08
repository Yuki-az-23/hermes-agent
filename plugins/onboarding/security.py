"""Security helpers for the onboarding plugin (admin authorization). Filled in Task 4."""
from plugins.onboarding.config import admin_chat_id


def is_admin(chat_id) -> bool:
    aid = admin_chat_id()
    return bool(aid) and str(chat_id) == str(aid)