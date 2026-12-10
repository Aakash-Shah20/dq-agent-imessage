import json

import pandas as pd
from fastapi.testclient import TestClient

from app import main
from dq_agent.chat import DEFAULT_CSV, build_summary


def test_summary_contains_no_raw_rows():
    payload = json.dumps(build_summary(str(DEFAULT_CSV)))
    df = pd.read_csv(DEFAULT_CSV)
    # No order ID (the row key) and no full row may appear in what Claude sees.
    leaked_ids = [i for i in df["order_id"].astype(str) if f'"{i}"' in payload or f" {i}," in payload]
    assert not leaked_ids
    for row in df.head(50).astype(str).itertuples(index=False):
        assert ",".join(row) not in payload
    assert len(payload) < 8000  # aggregates only


def test_checks_find_planted_issues():
    c = build_summary(str(DEFAULT_CSV))["checks"]
    assert c["row_count"] == 1000
    assert c["null_counts"] == {"customer_id": 15, "amount": 20, "status": 10}
    assert c["duplicate_ids"]["ids_appearing_more_than_once"] == 15
    assert c["out_of_range"]["amount"]["below_min"] == 8
    assert c["out_of_range"]["amount"]["above_max"] == 5


NEW = {"event_type": "message.received", "event_id": "e1",
       "data": {"chat": {"id": "c1"}, "direction": "inbound",
                "sender_handle": {"handle": "+1555", "is_me": False},
                "parts": [{"type": "text", "value": "how clean is it?"}]}}
LEGACY = {"event_type": "message.received", "event_id": "e2",
          "data": {"chat_id": "c2", "is_from_me": False,
                   "message": {"parts": [{"type": "text", "value": "hi"}]}}}


def test_parse_inbound_versions():
    assert main.parse_inbound(NEW) == ("c1", "how clean is it?")
    assert main.parse_inbound(LEGACY) == ("c2", "hi")
    outbound = json.loads(json.dumps(NEW)); outbound["data"]["direction"] = "outbound"
    assert main.parse_inbound(outbound) is None


def test_webhook_replies_in_same_chat(monkeypatch):
    sent = []
    monkeypatch.delenv("LINQ_WEBHOOK_SECRET", raising=False)
    monkeypatch.setattr(main, "answer", lambda q: f"answer to {q}")
    monkeypatch.setattr(main.linq_client, "start_typing", lambda c: None)
    monkeypatch.setattr(main.linq_client, "reply", lambda c, m: sent.append((c, m)))
    client = TestClient(main.app)
    ev = dict(NEW, event_id="e-test")
    assert client.post("/webhook", content=json.dumps(ev)).json() == {"ok": True}
    assert sent == [("c1", "answer to how clean is it?")]
    # Retry of the same event is ignored.
    client.post("/webhook", content=json.dumps(ev))
    assert len(sent) == 1
