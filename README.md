# DQ Agent over iMessage

Text a question to your Linq number; DQ Agent runs data-quality checks on
`data/sample_orders.csv` and texts back in 1–3 sentences.

```
iMessage ──> Linq ──message.received──> POST /webhook (FastAPI)
                                          │ pandas: checks + profile (local)
                                          │ Claude: aggregates only, never raw rows
iMessage <── Linq <──chats.messages.send──┘
```

## Setup

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cp .env.example .env   # fill in LINQ_API_KEY, LINQ_PHONE_NUMBER, ANTHROPIC_API_KEY
.venv/bin/python scripts/send_test_text.py +1XXXXXXXXXX   # confirms Linq works
.venv/bin/python -m pytest -q tests
```

Regenerate the dataset with `python data/generate_orders.py` (seeded; planted:
20/15/10 nulls in amount/customer_id/status, 15 duplicate order_ids, 8 negative and
5 > 50,000 amounts).

## Deploy to Vercel

```bash
npx vercel deploy --prod
npx vercel env add LINQ_API_KEY        # repeat for LINQ_PHONE_NUMBER, ANTHROPIC_API_KEY
python scripts/register_webhook.py https://<your-app>.vercel.app/webhook
npx vercel env add LINQ_WEBHOOK_SECRET # value printed by the script, then redeploy
```

After the first deploy the project is connected to this GitHub repo, so every push
to `main` deploys to production and other branches get preview deployments.
`GET /health` reports which env vars are set (true/false only, never values).

The webhook verifies Linq's signature when `LINQ_WEBHOOK_SECRET` is set, ignores
outbound/duplicate events, and always returns 200 after replying so Linq doesn't
retry and double-send.

## Privacy

`dq_agent/chat.py` sends Claude only counts, percentages and min/max from
`run_checks()` and the profiler. It drops category lists for any column with more
than 20 distinct values, so IDs never leave the process. `tests/test_app.py`
asserts that no order ID or row appears in the payload.
