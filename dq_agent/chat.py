"""Conversational DQ Agent: answers a text message about a dataset in 1–3 sentences.

Privacy by design: pandas computes deterministic checks locally; only aggregates
(counts, percentages, min/max) are sent to Claude. No raw rows, and no top-value
lists for high-cardinality columns, ever leave here.

Each check raises at most one flag per root cause, with a severity:
  critical  - likely to break downstream numbers; fix before using the data
  warning   - real problem, but small enough that the data is still usable
  info      - worth knowing, not a problem (excluded from the score and replies)
"""
from __future__ import annotations

import json
import logging
import os
from functools import lru_cache
from pathlib import Path

import anthropic
import pandas as pd

from .profiler import profile_dataframe

log = logging.getLogger(__name__)

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT / "data" / "sample_orders.csv"
MODEL = os.environ.get("DQ_MODEL", "claude-opus-5-5")

ID_COLUMN = "order_id"
# Columns every order needs. Missing values here are warnings or worse; elsewhere, info.
REQUIRED = ["order_id", "customer_id", "order_date", "amount", "quantity", "status"]
# Valid ranges (business rules, not statistics, so normal skew is never flagged).
RULES = {
    "amount": (0, 10_000),
    "quantity": (1, 100),
}
# A problem affecting at least this share of rows is critical rather than a warning.
CRITICAL_PCT = {"missing": 5.0, "duplicate_ids": 1.0, "out_of_range": 1.0, "bad_dates": 1.0}
# Columns whose distinct values can be shown as category counts (low cardinality only).
MAX_CATEGORIES = 20

SEVERITY_ORDER = {"critical": 0, "warning": 1, "info": 2}


def _flag(check: str, column: str, count: int, rows: int, n: int, label: str,
          required: bool = True, detail: str | None = None) -> dict:
    pct = round(100 * rows / n, 2) if n else 0.0
    if not required:
        severity = "warning" if pct >= CRITICAL_PCT.get(check, 5.0) else "info"
    else:
        severity = "critical" if pct >= CRITICAL_PCT.get(check, 1.0) else "warning"
    flag = {"check": check, "column": column, "severity": severity, "count": count,
            "affected_rows": rows, "affected_pct": pct, "summary": label}
    if detail:
        flag["detail"] = detail
    return flag


def run_checks(df: pd.DataFrame) -> list[dict]:
    """Deterministic checks. One flag per root cause, counts only."""
    n = len(df)
    flags: list[dict] = []

    # Missing values: one flag per column.
    for col, missing in df.isna().sum().items():
        if missing:
            flags.append(_flag("missing", col, int(missing), int(missing), n,
                               f"{int(missing)} missing {col}s", required=col in REQUIRED))

    # Duplicate IDs. Exact duplicate rows are the same root cause, so they're a detail here.
    if ID_COLUMN in df:
        ids = df[ID_COLUMN].dropna()
        dup_rows = ids.duplicated(keep=False)
        n_ids = int(ids[dup_rows].nunique())
        if n_ids:
            exact = int(df.duplicated().sum())
            detail = f"{int(dup_rows.sum())} rows involved" + (f", {exact} exact copies" if exact else ", contents differ")
            flags.append(_flag("duplicate_ids", ID_COLUMN, n_ids, int(dup_rows.sum()), n,
                               f"{n_ids} duplicate {ID_COLUMN}s", detail=detail))
    elif (exact := int(df.duplicated().sum())):
        flags.append(_flag("duplicate_rows", "*", exact, exact, n, f"{exact} duplicate rows"))

    # Out-of-range values: one flag per column, covering both too-low and too-high.
    for col, (lo, hi) in RULES.items():
        if col not in df:
            continue
        s = pd.to_numeric(df[col], errors="coerce")
        low, high = int((s < lo).sum()), int((s > hi).sum())
        if low or high:
            below = "negative" if lo == 0 else f"below {lo:,}"
            parts = [f"{low} {below}" if low else "", f"{high} above {hi:,}" if high else ""]
            detail = ", ".join(p for p in parts if p)
            flags.append(_flag("out_of_range", col, low + high, low + high, n,
                               f"{low + high} invalid {col}s ({detail})", detail=f"valid range {lo:,}–{hi:,}"))

    # Dates that are present but can't be parsed (missing ones are already counted above).
    if "order_date" in df:
        present = df["order_date"].notna()
        bad = int((pd.to_datetime(df["order_date"], errors="coerce").isna() & present).sum())
        if bad:
            flags.append(_flag("bad_dates", "order_date", bad, bad, n, f"{bad} unreadable order_dates"))

    return sorted(flags, key=lambda f: (SEVERITY_ORDER[f["severity"]], -f["affected_pct"]))


def _penalty(flag: dict) -> float:
    if flag["severity"] == "critical":
        return min(40.0, 10 + 2 * flag["affected_pct"])
    if flag["severity"] == "warning":
        return min(10.0, 1 + 0.5 * flag["affected_pct"])
    return 0.0


def score(flags: list[dict]) -> int:
    """0–100 health score. Only critical and warning flags count."""
    return max(0, round(100 - sum(_penalty(f) for f in flags)))


def verdict(flags: list[dict], value: int) -> str:
    issues = [f for f in flags if f["severity"] != "info"]
    if not issues:
        return "Healthy"
    if any(f["severity"] == "critical" for f in issues) or value < 90:
        return "Unhealthy" if value < 60 else "Needs attention"
    return "Mostly healthy"


def headline(flags: list[dict], value: int) -> str:
    """Deterministic one-text summary: verdict, score, top 1–2 issues."""
    issues = sorted((f for f in flags if f["severity"] != "info"),
                    key=lambda f: (SEVERITY_ORDER[f["severity"]], -_penalty(f)))
    head = f"{verdict(flags, value)} ({value}/100)."
    if not issues:
        return f"{head} No issues found."
    top = ", ".join(f["summary"].split(" (")[0] for f in issues[:2])
    noun = "issue" if len(issues) == 1 else "issues"
    lead = f"{len(issues)} {noun}" + (f", top 2" if len(issues) > 2 else "")
    return f"{head} {lead}: {top}. Want details?"


def safe_profile(df: pd.DataFrame) -> dict:
    """Reference stats for follow-up questions. Drops top-value lists for
    high-cardinality columns, and fields the checks already report."""
    profile = profile_dataframe(df)
    profile.pop("duplicate_row_count", None)
    for col in profile["columns"].values():
        col.pop("negative_count", None)
        col.pop("null_count", None)
        col.pop("null_pct", None)
        if col.get("unique_count", 0) > MAX_CATEGORIES:
            col.pop("top_values", None)
    return profile


@lru_cache(maxsize=4)
def build_summary(csv_path: str = str(DEFAULT_CSV)) -> dict:
    """Everything Claude is allowed to see about the dataset."""
    df = pd.read_csv(csv_path)
    flags = run_checks(df)
    value = score(flags)
    summary = {
        "dataset": Path(csv_path).name,
        "row_count": int(len(df)),
        "health_score": value,
        "verdict": verdict(flags, value),
        "headline": headline(flags, value),
        "issues": [f for f in flags if f["severity"] != "info"],
        "info_notes": [f["summary"] for f in flags if f["severity"] == "info"],
        "reference_stats": safe_profile(df),
    }
    if "order_date" in df:
        d = pd.to_datetime(df["order_date"], errors="coerce")
        summary["date_range"] = [str(d.min().date()), str(d.max().date())]
    return summary


SYSTEM = """You are DQ Agent, a data-quality auditor replying over iMessage.
You receive only aggregate statistics about the latest load of a table, never raw rows.
Treat questions about "today's data" or "the data" as questions about this load.

Reply in plain text: no markdown, bullets or emoji. Keep it to 1–3 short sentences.
- Health or summary questions ("is it healthy?", "how's the data?"): reply with the
  "headline" field exactly as given. Don't add other issues.
- "Yes", "details", "more" or similar: list every item in "issues" with its numbers and
  detail, most severe first, in at most 3 sentences.
- Specific questions: answer just that, using the numbers given.
- "info_notes" and "reference_stats" are background: use them only if asked directly.
- Hi or "what do you do": say you check the latest orders load and offer a health summary.
Never invent numbers that are not in the statistics."""


@lru_cache(maxsize=1)
def _client() -> anthropic.Anthropic:
    # Linq expects a webhook response within ~10s; keep the call bounded.
    return anthropic.Anthropic(timeout=20.0, max_retries=1)


def answer(question: str, csv_path: str = str(DEFAULT_CSV)) -> str:
    summary = build_summary(csv_path)
    user = (
        "Aggregate statistics for the dataset (JSON):\n"
        f"{json.dumps(summary, sort_keys=True)}\n\n"
        f"User's text message: {question.strip()[:1000]}"
    )
    try:
        response = _client().beta.messages.create(
            model=MODEL,
            max_tokens=2000,
            system=SYSTEM,
            output_config={"effort": "low"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.APIError:
        log.exception("Claude call failed; sending the deterministic headline")
        return summary["headline"]
    if response.stop_reason == "refusal":
        return "Sorry, I can't help with that one. Ask me about the health of the orders data."
    text = " ".join(b.text for b in response.content if b.type == "text").strip()
    return text or summary["headline"]
