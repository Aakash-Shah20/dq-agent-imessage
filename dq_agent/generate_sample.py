import pandas as pd
import numpy as np

np.random.seed(42)
n = 500

df = pd.DataFrame({
    "transaction_id": range(1000, 1000 + n),
    "customer_id": np.random.randint(1, 80, n),
    "amount": np.round(np.random.uniform(5, 300, n), 2),
    "category": np.random.choice(["grocery", "dining", "travel", "gas"], n),
    "transaction_date": pd.date_range("2026-01-01", periods=n, freq="4h").astype(str),
})

# --- Plant value-level issues FIRST (while index labels are unique) ---
null_idx = np.random.choice(n, 25, replace=False)
df.loc[null_idx, "amount"] = np.nan                                   # 1. nulls

neg_idx = np.random.choice(n, 8, replace=False)
df.loc[neg_idx, "amount"] = -df.loc[neg_idx, "amount"]                # 2. negative amounts

out_idx = np.random.choice(n, 6, replace=False)
df.loc[out_idx, "amount"] = 99999.0                                   # 3. outliers

cat_idx = np.random.choice(n, 12, replace=False)
df.loc[cat_idx, "category"] = "GROCERY "                              # 4. dirty categories

date_idx = np.random.choice(n, 5, replace=False)
df.loc[date_idx, "transaction_date"] = "not_a_date"                   # 5. bad dates

# --- Append duplicate rows LAST (no more .loc writes after this) ---
dupes = df.sample(10, random_state=1)
df = pd.concat([df, dupes])                                           # 6. duplicates

df.to_csv("transactions.csv", index=False)
print("Planted: 25 nulls, 8 negatives, 6 outliers, 12 dirty categories, 5 bad dates, 10 duplicate rows")
print(f"Total rows: {len(df)}")
