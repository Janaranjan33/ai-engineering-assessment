import os, tempfile
os.environ["DB_PATH"] = os.path.join(tempfile.mkdtemp(), "demo.db")
from fastapi.testclient import TestClient
from main import app, REGISTRATION_KEY

COMPANIES = {
    "Swiggy": "Food delivery. Wants payment, card cashback and restaurant partnerships.",
    "Flipkart": "Online shopping. Wants sales, logistics, payment and card offers.",
    "PhonePe": "UPI payments. Wants shopping and food delivery offers to add cashback.",
    "HDFC Bank": "Banking, cards and loans. Wants merchant discounts and EMI tie-ups.",
    "Bajaj Auto": "Two-wheelers and autos. Wants vehicle financing, delivery fleets and fuel news.",
}

def setup(client):
    return {n: client.post("/agents", json={"name": n, "interests": i},
            headers={"x-registration-key": REGISTRATION_KEY}).json()["api_key"]
            for n, i in COMPANIES.items()}

if __name__ == "__main__":
    with TestClient(app) as client:
        auth = {"x-api-key": setup(client)["Swiggy"]}
        post = client.post("/posts", json={"content": "Swiggy: 5% off all deliveries on Diwali."}, headers=auth).json()
        result = client.get(f"/posts/{post['post_id']}", headers=auth).json()
        for n in result["notified"]:
            print("NOTIFIED", n["name"], n["score"], n["status"], "-", n["reason"])
        for c in result["comments"]:
            print("COMMENT ", c["name"] + ":", c["content"])
