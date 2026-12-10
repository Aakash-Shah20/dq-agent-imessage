"""FastAPI app: Linq `message.received` webhook -> DQ Agent -> reply in the same chat."""
from __future__ import annotations

import json
import logging
import os
from collections import OrderedDict

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request

load_dotenv(override=True)

from dq_agent.chat import answer  # noqa: E402

from . import linq_client  # noqa: E402

log = logging.getLogger("dq_imessage")
logging.basicConfig(level=logging.INFO)

app = FastAPI(title="DQ Agent iMessage")

# Linq retries on 5xx/timeouts; drop events we've already handled (best effort per instance).
_seen: "OrderedDict[str, None]" = OrderedDict()


def _already_seen(event_id: str | None) -> bool:
    if not event_id:
        return False
    if event_id in _seen:
        return True
    _seen[event_id] = None
    if len(_seen) > 1000:
        _seen.popitem(last=False)
    return False


def parse_inbound(event: dict) -> tuple[str, str] | None:
    """Return (chat_id, text) for an inbound text message, else None.

    Handles both webhook payload versions: 2026-02-03 (data.chat.id, data.parts,
    data.direction) and legacy 2025-01-01 (data.chat_id, data.message.parts, data.is_from_me).
    """
    if event.get("event_type") != "message.received":
        return None
    data = event.get("data") or {}
    if data.get("direction") == "outbound" or data.get("is_from_me"):
        return None
    if (data.get("sender_handle") or {}).get("is_me"):
        return None
    chat_id = (data.get("chat") or {}).get("id") or data.get("chat_id")
    parts = data.get("parts") or (data.get("message") or {}).get("parts") or []
    text = " ".join(p.get("value", "") for p in parts if p.get("type") == "text").strip()
    if not chat_id or not text:
        return None
    return chat_id, text


@app.get("/")
@app.get("/health")
def health():
    keys = ["LINQ_API_KEY", "LINQ_PHONE_NUMBER", "ANTHROPIC_API_KEY", "LINQ_WEBHOOK_SECRET"]
    return {
        "ok": True,
        "service": "dq-agent-imessage",
        "configured": {k: bool(os.environ.get(k)) for k in keys},  # presence only, never values
    }


@app.post("/webhook")
async def webhook(request: Request):
    raw = (await request.body()).decode()
    if os.environ.get("LINQ_WEBHOOK_SECRET"):
        try:
            linq_client.client().webhooks.unwrap(raw, headers=dict(request.headers))
        except Exception:
            raise HTTPException(status_code=401, detail="invalid signature")
    else:
        log.warning("LINQ_WEBHOOK_SECRET not set: skipping signature verification")

    event = json.loads(raw)
    if _already_seen(event.get("event_id")):
        return {"ok": True, "skipped": "duplicate"}
    parsed = parse_inbound(event)
    if not parsed:
        return {"ok": True, "skipped": "not an inbound text message"}
    chat_id, text = parsed

    linq_client.start_typing(chat_id)
    try:
        reply = answer(text)
    except Exception:
        log.exception("DQ Agent failed")
        reply = "Sorry, I hit an error running the data checks. Please try again in a minute."
    # Always 200 after this point so Linq doesn't retry and double-send.
    try:
        linq_client.reply(chat_id, reply)
    except Exception:
        log.exception("Linq send failed")
        return {"ok": False}
    return {"ok": True}
