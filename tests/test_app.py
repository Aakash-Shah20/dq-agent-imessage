import json

import pandas as pd
from fastapi.testclient import TestClient

from app import main
from dq_agent.chat import DEFAULT_CSV, build_summary, headline, run_checks, score, verdict


def test_summary_contains_no_raw_rows():
    payload = json.dumps(build_summary(str(DEFAULT_CSV)))
    df = pd.read_csv(DEFAULT_CSV)
    # No order ID (the row key) and no full row may appear in what Claude sees.
    leaked_ids = [i for i in df["order_id"].astype(str) if f'"{i}"' in payload or f" {i}," in payload]
    assert not leaked_ids
    for row in df.head(50).astype(str).itertuples(index=False):
        assert ",".join(row) not in payload
    assert len(payload) < 8000  # aggregates only


def test_checks_find_exactly_the_planted_issues():
    s = build_summary(str(DEFAULT_CSV))
    assert s["row_count"] == 1000
    found = {(f["check"], f["column"]): (f["count"], f["severity"]) for f in s["issues"]}
    assert found == {
        ("missing", "customer_id"): (30, "warning"),
        ("duplicate_ids", "order_id"): (4, "warning"),
        ("out_of_range", "amount"): (5, "warning"),
    }
    assert s["info_notes"] == []
    assert s["health_score"] == 95 and s["verdict"] == "Mostly healthy"
    assert s["headline"] == ("Mostly healthy (95/100). 3 issues, top 2: "
                             "30 missing customer_ids, 4 duplicate order_ids. Want details?")


def test_normal_variation_is_not_flagged():
    df = pd.read_csv(DEFAULT_CSV)
    clean = df[df["customer_id"].notna() & df["amount"].between(0, 10_000)]
    clean = clean.drop_duplicates("order_id")
    assert run_checks(clean) == []
    assert score([]) == 100 and headline([], 100) == "Healthy (100/100). No issues found."


def test_one_flag_per_root_cause_and_severity():
    df = pd.read_csv(DEFAULT_CSV).drop_duplicates("order_id")
    df = pd.concat([df, df.head(3)])  # exact copies: same root cause as duplicate IDs
    flags = run_checks(df)
    assert sum(f["check"].startswith("duplicate") for f in flags) == 1
    # A few gaps in an optional column are info only and don't cost points.
    df2 = pd.read_csv(DEFAULT_CSV)
    df2.loc[:2, "country"] = None
    info = [f for f in run_checks(df2) if f["column"] == "country"]
    assert info and info[0]["severity"] == "info"
    assert score(run_checks(df2)) == score(run_checks(pd.read_csv(DEFAULT_CSV)))
    # Past the threshold, missing required values become critical.
    df3 = pd.read_csv(DEFAULT_CSV)
    df3.loc[:99, "amount"] = None
    crit = [f for f in run_checks(df3) if f["severity"] == "critical"]
    assert crit and crit[0]["column"] == "amount"
    assert verdict(run_checks(df3), score(run_checks(df3))) == "Needs attention"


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
