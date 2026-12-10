# DQ Agent

An AI data-quality auditor with a privacy-by-design architecture:
**the LLM never sees raw data — only a statistical profile.**

## How it works- **Pandas does the math** — null counts, duplicates, distributions. Deterministic questions go to code.
- **Claude does the judgment** — reads the profile, diagnoses issues, assigns severity, writes the dbt test that catches each one. Every finding must cite its statistical evidence.
- **No raw rows ever reach the API** — no PII exposure, tiny token cost, scales to tables of any size.

## Usage

```bash
export ANTHROPIC_API_KEY='your-key'
pip install pandas anthropic
python generate_sample.py          # create demo dataset with 6 planted issue types
python report.py transactions.csv  # run audit, writes dq_report.md
```

## Evaluation

The demo dataset is generated with **seeded, planted defects** (nulls, duplicates,
sign errors, outliers, dirty categoricals, type violations) so agent output can be
graded against known ground truth. Current results on the demo set: 6/6 planted
issues detected, with redundant root-cause reporting identified as the main
precision gap. An automated eval harness (golden dataset corpus, executable dbt
test verification, N-run consistency measurement, drift monitoring) is in progress.

## Roadmap

- [ ] Eval harness: precision/recall scoring against manifest ground truth
- [ ] Executable verification: run generated dbt tests in DuckDB against the data
- [ ] N=5 consistency runs — measure finding-level agreement and score variance
- [ ] Production drift monitoring against a live Postgres database
