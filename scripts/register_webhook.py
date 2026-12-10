"""Subscribe a deployed URL to Linq's message.received events.

Usage: python scripts/register_webhook.py https://your-app.vercel.app/webhook
Prints the signing secret once — put it in LINQ_WEBHOOK_SECRET (locally and on Vercel).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(override=True)

import os  # noqa: E402

from app.linq_client import client  # noqa: E402

url = sys.argv[1]
if "version=" not in url:
    url += ("&" if "?" in url else "?") + "version=2026-02-03"
sub = client().webhook_subscriptions.create(
    target_url=url,
    subscribed_events=["message.received"],
    phone_numbers=[os.environ["LINQ_PHONE_NUMBER"]],
)
print("Subscribed:", url)
print("LINQ_WEBHOOK_SECRET =", getattr(sub, "signing_secret", None))
