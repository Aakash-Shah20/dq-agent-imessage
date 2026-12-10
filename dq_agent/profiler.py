import pandas as pd
import numpy as np
import json

def profile_dataframe(df: pd.DataFrame) -> dict:
    """Compute a statistical profile of a dataframe.
    Aggregates only — no raw rows ever leave this function."""
    profile = {
        "row_count": int(len(df)),
        "duplicate_row_count": int(df.duplicated().sum()),
        "columns": {},
    }

    for col in df.columns:
        s = df[col]
        col_profile = {
            "dtype": str(s.dtype),
            "null_count": int(s.isna().sum()),
            "null_pct": round(float(s.isna().mean() * 100), 2),
            "unique_count": int(s.nunique()),
        }

        if pd.api.types.is_numeric_dtype(s):
            col_profile.update({
                "min": round(float(s.min()), 2),
                "max": round(float(s.max()), 2),
                "mean": round(float(s.mean()), 2),
                "std": round(float(s.std()), 2),
                "negative_count": int((s < 0).sum()),
            })
        else:
            # Top 8 most frequent values — enough signal to spot
            # dirty categories without exposing row-level data
            top = s.value_counts().head(8)
            col_profile["top_values"] = {str(k): int(v) for k, v in top.items()}

        profile["columns"][col] = col_profile

    return profile

if __name__ == "__main__":
    df = pd.read_csv("transactions.csv")
    profile = profile_dataframe(df)
    print(json.dumps(profile, indent=2))
