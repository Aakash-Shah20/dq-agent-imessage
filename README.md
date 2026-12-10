# DQ Agent over iMessage

Text your data quality agent over iMessage, powered by [Linq](https://linqapp.com) and Claude.

## Sample conversation

![iMessage conversation with DQ Agent](docs/screenshot.png)

> **You:** How clean is the orders data?
>
> **DQ Agent:** The biggest issue is duplicate IDs: 15 order_ids appear more than
> once, covering 30 of the 1,000 rows. There are also 13 out-of-range amounts
> (8 negative, 5 above 5,000) and 45 missing values across amount, customer_id
> and status.
>
> **You:** Any duplicate order ids?
>
> **DQ Agent:** Yes, 15 order_ids appear more than once (30 rows), and the
> duplicates carry conflicting data rather than being exact copies.

## How it works

```
Your phone ──iMessage──> Linq ──message.received──> POST /webhook
                                                     (FastAPI on Vercel)
                                                          │
                                                          ▼
                                     DQ Agent: pandas runs checks + profile locally
                                                          │ aggregates only
                                                          ▼
                                                        Claude
                                                          │ 1–3 sentence answer
Your phone <──iMessage── Linq <──chats.messages.send──────┘
```

1. You text a question to your Linq number.
2. Linq sends a signed `message.received` webhook to the FastAPI app on Vercel.
3. DQ Agent loads `data/sample_orders.csv` and runs the checks locally with pandas:
   nulls, duplicate IDs, out-of-range values, unparseable dates and a column profile.
4. Claude gets only those aggregates (counts, percentages, min/max) plus your question,
   and writes a short, plain-text answer.
5. The app replies in the same chat through the Linq API.

**Raw rows never go to Claude.** Category lists are dropped for any column with more
than 20 distinct values, so IDs never leave the process. `tests/test_app.py` checks
that no order ID or row appears in the payload sent to Claude.

## Solution design

```mermaid
flowchart LR
    phone(["📱 Phone<br/>(iMessage)"])
    linq["Linq<br/>number + API"]
    claude["Claude API"]

    subgraph vercel["Vercel"]
        app["FastAPI app<br/>POST /webhook"]
        subgraph dq["DQ Agent"]
            rows[("Raw rows<br/>sample_orders.csv")]
            checks["Checks + profile<br/>(pandas, local)"]
            rows --> checks
        end
        app --> checks
    end

    phone -- "text" --> linq
    linq -- "message.received webhook" --> app
    checks -- "summaries only<br/>(counts, %, min/max)" --> claude
    claude -- "1–3 sentence answer" --> app
    app -- "reply via Linq API" --> linq
    linq -- "iMessage" --> phone
```

Raw rows never leave DQ Agent. Claude only sees summary numbers and the question.

### Design decisions

- **Python + FastAPI, not Linq's TypeScript example.** DQ Agent is already Python and
  pandas, so the webhook imports it directly instead of rewriting it or running a
  second service.
- **Vercel for the webhook.** Linq needs a public HTTPS URL. Vercel gives one with
  no server to manage, and redeploys on every push to `main`.
- **Privacy by design.** The checks run locally and only aggregates go to the LLM,
  so no customer data or IDs reach Claude, and the prompt stays small whatever the
  table size.
- **Short replies.** It's texting, so answers are 1–3 plain sentences with exact
  numbers: no tables, no markdown.

### Trade-offs and next steps

- **Sample CSV, not a live warehouse.** Easy to demo and reproduce. Next: connect
  to Postgres, Snowflake or BigQuery and run the same checks there.
- **Webhook signature verification.** Already on: requests without a valid Linq
  signature get a 401. Next: move duplicate-event tracking to shared storage
  (e.g. Redis) so retries are caught across serverless instances.
- **Docker + GitHub Actions.** Next: a Dockerfile for running anywhere outside
  Vercel, and CI that runs the tests on every push.
- **MCP tools.** Next: expose the checks as MCP tools so Claude can choose which
  check to run for a question, instead of getting one fixed summary.

## Project structure

```
api/index.py              Vercel entrypoint (imports the FastAPI app)
app/main.py               Webhook: signature check, dedupe, reply in the same chat
app/linq_client.py        Thin wrapper around the Linq Python SDK
dq_agent/chat.py          Data quality checks + the Claude call
dq_agent/profiler.py      Column profiling (aggregates only)
data/sample_orders.csv    1,000 sample orders with planted issues
data/generate_orders.py   Regenerates the sample data (seeded)
scripts/register_webhook.py  Subscribes your deployment to message.received
tests/test_app.py         Privacy, checks and webhook tests
```

The sample data has planted issues: 20/15/10 nulls in amount/customer_id/status,
15 duplicate order_ids, 8 negative amounts and 5 amounts above 50,000.

## Setup

You need a [Linq](https://linqapp.com) account with a phone number and API key, an
[Anthropic API key](https://console.anthropic.com), Python 3.9+, and a Vercel account.

### 1. Clone and configure

```bash
git clone https://github.com/Aakash-Shah20/dq-agent-imessage.git
cd dq-agent-imessage
python3 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
cp .env.example .env
```

Fill in `.env`:

| Variable | Value |
| --- | --- |
| `LINQ_API_KEY` | Your Linq API key |
| `LINQ_PHONE_NUMBER` | Your Linq number in E.164 format (not your personal cell) |
| `ANTHROPIC_API_KEY` | Your Anthropic API key |
| `LINQ_WEBHOOK_SECRET` | Filled in after step 4 |

### 2. Run locally

```bash
.venv/bin/python -m pytest -q tests
.venv/bin/uvicorn app.main:app --reload --port 8000
```

`GET http://localhost:8000/health` shows which variables are set (true/false only).
To receive real texts locally, expose port 8000 with a tunnel such as ngrok and
register that URL in step 4.

### 3. Deploy to Vercel

```bash
npx vercel deploy --prod
npx vercel env add LINQ_API_KEY production
npx vercel env add LINQ_PHONE_NUMBER production
npx vercel env add ANTHROPIC_API_KEY production
```

Connect the GitHub repo in the Vercel project settings to deploy on every push to `main`.

### 4. Register the `message.received` webhook

```bash
.venv/bin/python scripts/register_webhook.py https://<your-app>.vercel.app/webhook
```

The script prints a signing secret once. Add it to `.env` and to Vercel, then redeploy:

```bash
npx vercel env add LINQ_WEBHOOK_SECRET production
npx vercel deploy --prod
```

With the secret set, the webhook rejects requests without a valid Linq signature.
It also ignores outbound and duplicate events, and returns 200 after replying so
Linq doesn't retry and double-send.

Now text your Linq number.

## Credits

- Built on [DQ Agent](https://github.com/Aakash-Shah20/dq-agent), a privacy-by-design
  data quality auditor on the Claude API.
- Messaging by [Linq](https://linqapp.com).
