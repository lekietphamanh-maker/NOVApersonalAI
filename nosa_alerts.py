"""NOSA's alerts: every alert goes into <vault>/auto/alerts.md (nosa_auto.note_alert); this sends it to the owner's
phone too, through the owner's own Telegram bot, when this PC has the bot's token and a paired owner. Sending only:
it never reads the chat, so it doesn't get in the way of a Nova that is answering on the same bot."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

PREFIX = "NOSA: "


def owner_chat(data_dir: Path) -> int | None:
    try:
        settings = json.loads((data_dir / "alfred_settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    owner = (settings.get("telegram") or {}).get("owner") if isinstance(settings, dict) else None
    chat = owner.get("chat_id") if isinstance(owner, dict) else None
    return chat if isinstance(chat, int) else None


def phone_alert(data_dir: Path, token: Callable[[], str | None] | None = None,
                bot: Callable[[str], object] | None = None) -> Callable[[str], None]:
    """alert(text) for nosa_auto.watch and the auto run; prints when the phone can't be reached."""
    import telegram_remote

    def alert(text: str) -> None:
        print(text)
        key, chat = (token or telegram_remote.stored_token)(), owner_chat(data_dir)
        if not key or chat is None:
            return
        try:
            (bot or telegram_remote.Bot)(key).call("sendMessage", {"chat_id": chat, "text": (PREFIX + text)[:4000]})
        except Exception as exc:  # the alert is already in alerts.md
            print(f"(phone alert not sent: {exc})")
    return alert
