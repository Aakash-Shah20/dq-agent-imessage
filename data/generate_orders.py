"""Generate data/sample_orders.csv: 1,000 order rows, ~97% clean, with 3 planted issues.

Planted issues (ground truth for grading DQ Agent), and nothing else:
  1. Missing customer_id: 30 rows (3%) have no customer_id.
  2. Duplicate order_ids: 4 order_ids appear twice (4 extra rows with different
     contents, 8 rows involved).
  3. Invalid amounts: 5 rows, 3 negative and 2 extreme (> 10,000; the valid range
     is 0–10,000 and normal orders are well under 2,000).

Everything else is realistic, normal variation (skewed amounts, a few returns,
uneven country mix) and should NOT be flagged. Seeded, so reruns are identical.
"""
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(42)
N_BASE, N_DUP_IDS = 996, 4
N_MISSING_CUSTOMER, N_NEGATIVE, N_EXTREME = 30, 3, 2

# Orders over the last 30 days, ending on the latest load date.
dates = pd.date_range(end="2026-12-09", periods=30, freq="D")
df = pd.DataFrame({
    "order_id": np.arange(100001, 100001 + N_BASE),
    "customer_id": rng.integers(1, 400, N_BASE).astype(float),
    "order_date": rng.choice(dates, N_BASE),
    "amount": np.round(rng.gamma(2.0, 55.0, N_BASE) + 5, 2),
    "quantity": rng.integers(1, 6, N_BASE),
    "status": rng.choice(["placed", "shipped", "delivered", "returned"], N_BASE, p=[.15, .25, .55, .05]),
    "country": rng.choice(["US", "CA", "GB", "DE", "IN"], N_BASE, p=[.5, .15, .15, .1, .1]),
})
df["order_date"] = pd.to_datetime(df["order_date"]).dt.strftime("%Y-%m-%d")

# 1. Missing customer_id
df.loc[rng.choice(N_BASE, N_MISSING_CUSTOMER, replace=False), "customer_id"] = np.nan

# 3. Invalid amounts: a few negative, a couple extreme
bad = rng.choice(N_BASE, N_NEGATIVE + N_EXTREME, replace=False)
neg, big = bad[:N_NEGATIVE], bad[N_NEGATIVE:]
df.loc[neg, "amount"] = -df.loc[neg, "amount"]
df.loc[big, "amount"] = np.round(rng.uniform(25_000, 80_000, N_EXTREME), 2)

# 2. Duplicate order_ids: extra rows reusing clean rows' IDs, with different contents
clean = np.setdiff1d(df.index[df["customer_id"].notna()], bad)
dups = df.loc[rng.choice(clean, N_DUP_IDS, replace=False)].copy()
dups["amount"] = np.round(rng.uniform(20, 300, N_DUP_IDS), 2)
dups["status"] = "placed"
df = pd.concat([df, dups]).sample(frac=1, random_state=11).reset_index(drop=True)

df["customer_id"] = df["customer_id"].astype("Int64")
out = Path(__file__).with_name("sample_orders.csv")
df.to_csv(out, index=False)
print(f"Wrote {len(df)} rows to {out}")
