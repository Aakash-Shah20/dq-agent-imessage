"""Send one test iMessage via Linq to confirm keys and line work.

Usage: python scripts/send_test_text.py +15551234567
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv  # noqa: E402

load_dotenv(override=True)

from app.linq_client import send_new  # noqa: E402

to = sys.argv[1]
resp = send_new(to, "DQ Agent is connected. Text me a question about sample_orders.csv, e.g. \"how clean is the data?\"")
print("Sent. chat id:", resp.chat.id)
