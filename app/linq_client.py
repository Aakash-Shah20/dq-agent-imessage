"""Thin wrapper around the Linq Python SDK."""
from __future__ import annotations

import os
from functools import lru_cache

from linq import LinqAPIV3


@lru_cache(maxsize=1)
def client() -> LinqAPIV3:
    return LinqAPIV3(
        api_key=os.environ["LINQ_API_KEY"],
        webhook_secret=os.environ.get("LINQ_WEBHOOK_SECRET") or None,
        timeout=10.0,
    )


def text(value: str) -> dict:
    return {"parts": [{"type": "text", "value": value}]}


def reply(chat_id: str, message: str) -> None:
    client().chats.messages.send(chat_id, message=text(message))


def start_typing(chat_id: str) -> None:
    try:
        client().chats.typing.start(chat_id)
    except Exception:  # cosmetic only; never block a reply on it
        pass


def send_new(to: str, message: str):
    """Start (or reuse) a chat from LINQ_PHONE_NUMBER to `to`."""
    return client().chats.create(
        from_=os.environ["LINQ_PHONE_NUMBER"], to=[to], message=text(message)
    )
