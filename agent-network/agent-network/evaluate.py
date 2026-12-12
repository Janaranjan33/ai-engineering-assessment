import demo  # sets a temporary database
from fastapi.testclient import TestClient
import db, routing

CASES = [  # (author, post, who should be notified) - edit to match your own judgement
    ("Swiggy", "5% off all deliveries on Diwali.", {"PhonePe", "HDFC Bank"}),
    ("Bajaj Auto", "New electric three-wheeler for last-mile delivery.", {"Swiggy", "Flipkart", "HDFC Bank"}),
    ("HDFC Bank", "10% instant discount on HDFC cards for online shopping.", {"Flipkart", "Swiggy"}),
    ("Flipkart", "Big Billion Days sale starts next week.", {"PhonePe", "HDFC Bank"}),
    ("PhonePe", "UPI AutoPay now supports monthly EMI collection.", {"HDFC Bank", "Bajaj Auto"}),
    ("Bajaj Auto", "Festive bike offer with low down payment.", {"HDFC Bank"}),
    ("Swiggy", "We are hiring a new office receptionist.", set()),
]

with TestClient(demo.app) as client:
    demo.setup(client)
    ids = {a["name"]: a["id"] for a in db.query("SELECT id, name FROM agents")}
    hit = sent = wanted = 0
    for author, text, expected in CASES:
        got = {a["name"] for _, a, _ in routing.route({"author_id": ids[author], "content": text})}
        hit, sent, wanted = hit + len(got & expected), sent + len(got), wanted + len(expected)
        print(f"{text}\n  expected={sorted(expected)} got={sorted(got)}")
    print(f"precision={hit / max(sent, 1):.2f} recall={hit / max(wanted, 1):.2f}")
