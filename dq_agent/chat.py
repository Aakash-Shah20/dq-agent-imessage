"""Conversational DQ Agent: answers a text message about a dataset in 1–3 sentences.

Privacy by design: pandas computes deterministic checks and a statistical profile
locally; only those aggregates (counts, percentages, min/max) are sent to Claude.
No raw rows, and no top-value lists for high-cardinality columns, ever leave here.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

import anthropic
import pandas as pd

from .profiler import profile_dataframe

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CSV = ROOT / "data" / "sample_orders.csv"
MODEL = os.environ.get("DQ_MODEL", "claude-opus-5-5")

# Business rules for range checks. Values outside these bounds are counted, never sent.
RULES = {
    "amount": (0, 5_000),
    "quantity": (1, 100),
}
ID_COLUMN = "order_id"
# Columns whose distinct values can be shown as category counts (low cardinality only).
MAX_CATEGORIES = 20

SYSTEM = """You are DQ Agent, a data-quality auditor replying over iMessage.
You receive only aggregate statistics about a table (counts, percentages, min/max) — never raw rows.
Answer the user's text in 1–3 short sentences of plain text: no markdown, bullets, or emoji headers.
Lead with the most important finding, cite the exact numbers, and say how serious it is.
If the user just says hi or asks what you do, briefly say you audit data/sample_orders.csv and offer a summary.
Never invent numbers that are not in the statistics."""


def run_checks(df: pd.DataFrame) -> dict:
    """Deterministic checks. Returns counts only."""
    checks: dict = {
        "row_count": int(len(df)),
        "null_counts": {c: int(n) for c, n in df.isna().sum().items() if n},
        "exact_duplicate_rows": int(df.duplicated().sum()),
    }
    if ID_COLUMN in df:
        dup_mask = df[ID_COLUMN].duplicated(keep=False)
        checks["duplicate_ids"] = {
            "column": ID_COLUMN,
            "ids_appearing_more_than_once": int(df.loc[dup_mask, ID_COLUMN].nunique()),
            "rows_involved": int(dup_mask.sum()),
        }
    out_of_range = {}
    for col, (lo, hi) in RULES.items():
        if col in df:
            s = pd.to_numeric(df[col], errors="coerce")
            out_of_range[col] = {
                "valid_range": [lo, hi],
                "below_min": int((s < lo).sum()),
                "above_max": int((s > hi).sum()),
            }
    checks["out_of_range"] = out_of_range
    if "order_date" in df:
        checks["unparseable_dates"] = int(pd.to_datetime(df["order_date"], errors="coerce").isna().sum())
    return checks


def safe_profile(df: pd.DataFrame) -> dict:
    """Profile with top-value lists dropped for high-cardinality columns (IDs, free text)."""
    profile = profile_dataframe(df)
    for col in profile["columns"].values():
        if col.get("unique_count", 0) > MAX_CATEGORIES:
            col.pop("top_values", None)
    return profile


@lru_cache(maxsize=4)
def build_summary(csv_path: str = str(DEFAULT_CSV)) -> dict:
    """Everything Claude is allowed to see about the dataset."""
    df = pd.read_csv(csv_path)
    return {
        "dataset": Path(csv_path).name,
        "checks": run_checks(df),
        "profile": safe_profile(df),
    }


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
    response = _client().beta.messages.create(
        model=MODEL,
        max_tokens=2000,
        system=SYSTEM,
        output_config={"effort": "low"},
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=[{"role": "user", "content": user}],
    )
    if response.stop_reason == "refusal":
        return "Sorry, I can't help with that one. Ask me about the data quality of sample_orders.csv."
    text = " ".join(b.text for b in response.content if b.type == "text").strip()
    return text or "I ran the checks but couldn't put together a reply. Try asking again."
