# Data Quality Audit Report

**Dataset:** `transactions.csv`  
**Generated:** 2026-07-14 11:45  
**Health Score:** 38/100  
**Findings:** 9

## Findings

| Severity | Column | Issue | Evidence |
|---|---|---|---|
| 🔴 CRITICAL | `transaction_id` | transaction_id is not unique — 510 rows but only 500 unique values, consistent with the 10 duplicate rows | unique_count = 500 vs row_count = 510; transaction_id should be a primary key |
| 🔴 CRITICAL | `transaction_date` | Non-date string values present in a date column — column stored as object (string) instead of a proper date type | dtype = 'object'; top_values includes 'not_a_date': 5 occurrences |
| 🟠 HIGH | `table` | Duplicate rows detected in the dataset | duplicate_row_count = 10 out of 510 rows (≈1.96% duplicates) |
| 🟠 HIGH | `amount` | Significant null rate in a critical financial column | null_count = 24, null_pct = 4.71% |
| 🟠 HIGH | `amount` | Negative transaction amounts present, likely indicating data entry errors or unhandled refunds | negative_count = 7, min = -278.04 |
| 🟠 HIGH | `amount` | Extreme outlier value suggesting a data entry error or test record contamination | max = 99999.0 while mean = 1377.19 and std = 11038.01; max is ~9x the mean and suspiciously round |
| 🟠 HIGH | `category` | Dirty category value 'GROCERY ' (uppercase with trailing space) is a duplicate of 'grocery' — case and whitespace inconsistency | top_values shows both 'grocery': 144 and 'GROCERY ': 13 as separate categories |
| 🟡 MEDIUM | `amount` | Extremely high standard deviation relative to mean suggests heavy skew or outliers corrupting the distribution | mean = 1377.19, std = 11038.01 — std is ~8x the mean |
| 🟡 MEDIUM | `transaction_date` | Duplicate date-time values suggest potential duplicate transactions beyond what is captured in duplicate_row_count | unique_count = 496 out of 510 rows; multiple timestamps appear 2 times each in top_values |

## Suggested dbt Tests

**transaction_id — transaction_id is not unique — 510 rows but only 500 unique values, consistent with the 10 duplicate rows**
```yaml
columns:
  - name: transaction_id
    tests:
      - unique
      - not_null
```

**transaction_date — Non-date string values present in a date column — column stored as object (string) instead of a proper date type**
```yaml
- name: transaction_date_valid_format
  tests:
    - dbt_utils.expression_is_true:
        expression: "TRY_CAST(transaction_date AS TIMESTAMP) IS NOT NULL"
```

**table — Duplicate rows detected in the dataset**
```yaml
tests:
  - dbt_utils.unique_combination_of_columns:
      combination_of_columns:
        - transaction_id
        - customer_id
        - amount
        - transaction_date
```

**amount — Significant null rate in a critical financial column**
```yaml
columns:
  - name: amount
    tests:
      - not_null
```

**amount — Negative transaction amounts present, likely indicating data entry errors or unhandled refunds**
```yaml
- name: amount_non_negative
  tests:
    - dbt_utils.expression_is_true:
        expression: "amount >= 0"
```

**amount — Extreme outlier value suggesting a data entry error or test record contamination**
```yaml
- name: amount_reasonable_max
  tests:
    - dbt_utils.expression_is_true:
        expression: "amount < 50000"
```

**category — Dirty category value 'GROCERY ' (uppercase with trailing space) is a duplicate of 'grocery' — case and whitespace inconsistency**
```yaml
- name: category_valid_values
  tests:
    - accepted_values:
        values: ['grocery', 'dining', 'travel', 'gas']
        quote: true
```

**amount — Extremely high standard deviation relative to mean suggests heavy skew or outliers corrupting the distribution**
```yaml
-- SQL test to flag statistical outliers
SELECT COUNT(*)
FROM {{ ref('transactions') }}
WHERE amount > (SELECT AVG(amount) + 3 * STDDEV(amount) FROM {{ ref('transactions') }})
   OR amount < (SELECT AVG(amount) - 3 * STDDEV(amount) FROM {{ ref('transactions') }})
```

**transaction_date — Duplicate date-time values suggest potential duplicate transactions beyond what is captured in duplicate_row_count**
```yaml
- name: transaction_date_transaction_id_unique
  tests:
    - dbt_utils.unique_combination_of_columns:
        combination_of_columns:
          - customer_id
          - transaction_date
          - amount
```
