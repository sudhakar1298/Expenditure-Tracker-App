"""REST contract tests using an in-memory stand-in for the Databricks repository."""
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.core.databricks_store import get_store
from app.main import app


class FakeStore:
    def __init__(self):
        self.expenses = {}

    def save_expense(self, data):
        item = {"id": data.get("id") or f"expense-{len(self.expenses) + 1}", "user_id": None,
                "transaction_id": None, "currency": "INR", "category": "Others", "reason": None,
                "bank": None, "source": "SMS", "raw_message": None, "is_pending": False,
                "created_at": datetime.now(timezone.utc), "updated_at": datetime.now(timezone.utc), **data}
        self.expenses[item["id"]] = item
        return item

    def get_expense(self, expense_id): return self.expenses.get(expense_id)
    def get_by_transaction_id(self, transaction_id):
        return next((item for item in self.expenses.values() if item["transaction_id"] == transaction_id), None)
    def list_expenses(self, skip=0, limit=100, category=None, source=None):
        values = list(self.expenses.values())
        if category: values = [value for value in values if value["category"] == category]
        if source: values = [value for value in values if value["source"] == source]
        return sorted(values, key=lambda value: value["transaction_date"], reverse=True)[skip:skip + limit]
    def delete_expense(self, expense): del self.expenses[expense["id"]]
    def clear_pending(self): self.expenses = {key: value for key, value in self.expenses.items() if not value["is_pending"]}
    def analytics(self, start):
        rows = [item for item in self.expenses.values() if not item["is_pending"] and item["transaction_date"] >= start]
        total = sum(item["amount"] for item in rows)
        categories = {}
        for item in rows: categories.setdefault(item["category"], []).append(item["amount"])
        return total, len(rows), [{"category": key, "total_amount": sum(value), "count": len(value)} for key, value in categories.items()]
    def healthcheck(self): pass


def client_with_store():
    store = FakeStore()
    app.dependency_overrides[get_store] = lambda: store
    return TestClient(app), store


def test_expense_crud_and_transaction_idempotency():
    client, _ = client_with_store()
    try:
        payload = {"amount": 42.5, "merchant": "Cafe", "transaction_id": "phone-1", "source": "Manual", "transaction_date": "2026-10-02T12:00:00Z"}
        created = client.post("/api/v1/expenses/", json=payload)
        assert created.status_code == 201
        same = client.post("/api/v1/expenses/", json={**payload, "reason": "Lunch"})
        assert same.status_code == 201
        assert same.json()["id"] == created.json()["id"]
        assert same.json()["reason"] == "Lunch"
        assert client.delete(f"/api/v1/expenses/{created.json()['id']}").status_code == 204
    finally:
        client.close(); app.dependency_overrides.clear()


def test_pending_expense_excluded_from_analytics():
    client, _ = client_with_store()
    try:
        for pending, merchant in ((False, "Test"), (True, "Pending test")):
            response = client.post("/api/v1/expenses/", json={"amount": 10, "merchant": merchant, "is_pending": pending, "transaction_date": "2026-11-28T12:00:00Z"})
            assert response.status_code == 201
        response = client.get("/api/v1/analytics/summary?days=365")
        assert response.status_code == 200
        assert response.json()["transaction_count"] == 1
    finally:
        client.close(); app.dependency_overrides.clear()
