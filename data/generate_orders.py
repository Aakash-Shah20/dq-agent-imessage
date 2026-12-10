"""Generate data/sample_orders.csv: 1,000 order rows with seeded, planted defects.

Planted issues (ground truth for grading DQ Agent):
  - 20 null `amount`, 15 null `customer_id`, 10 null `status`
  - 15 rows that reuse an existing `order_id` (duplicate IDs, different contents)
  - 8 negative `amount` values and 5 extreme ones (> 50,000) — valid range is 0–5,000
"""
from pathlib import Path

import numpy as np
import pandas as pd

rng = np.random.default_rng(7)
N_BASE, N_DUP_IDS = 985, 15

df = pd.DataFrame({
    "order_id": np.arange(100001, 100001 + N_BASE),
    "customer_id": rng.integers(1, 300, N_BASE).astype(float),
    "order_date": pd.date_range("2026-01-01", periods=N_BASE, freq="7h").strftime("%Y-%m-%d"),
    "amount": np.round(rng.gamma(2.0, 60.0, N_BASE) + 5, 2),
    "quantity": rng.integers(1, 6, N_BASE),
    "status": rng.choice(["placed", "shipped", "delivered", "returned"], N_BASE, p=[.2, .3, .45, .05]),
    "country": rng.choice(["US", "CA", "GB", "DE", "IN"], N_BASE, p=[.5, .15, .15, .1, .1]),
})

def pick(k):
    return rng.choice(N_BASE, k, replace=False)

df.loc[pick(20), "amount"] = np.nan
df.loc[pick(15), "customer_id"] = np.nan
df.loc[pick(10), "status"] = np.nan

valid = df.index[df["amount"].notna()].to_numpy()
neg = rng.choice(valid, 8, replace=False)
df.loc[neg, "amount"] = -df.loc[neg, "amount"]
big = rng.choice(np.setdiff1d(valid, neg), 5, replace=False)
df.loc[big, "amount"] = np.round(rng.uniform(50_000, 99_999, 5), 2)

# Duplicate IDs: new rows that reuse existing order_ids with different contents.
dups = df.sample(N_DUP_IDS, random_state=3).copy()
dups["amount"] = np.round(rng.uniform(10, 400, N_DUP_IDS), 2)
dups["status"] = "placed"
df = pd.concat([df, dups]).sample(frac=1, random_state=11).reset_index(drop=True)

df["customer_id"] = df["customer_id"].astype("Int64")
out = Path(__file__).with_name("sample_orders.csv")
df.to_csv(out, index=False)
print(f"Wrote {len(df)} rows to {out}")
