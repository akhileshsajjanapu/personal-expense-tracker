"""Pytest suite for Personal Expense Tracker API, validation, and budget logic."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest
from fastapi.testclient import TestClient

from app.database import init_db
from app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    """Provide a FastAPI TestClient backed by an isolated temporary SQLite DB."""
    db_file = tmp_path / "test_expenses.db"
    monkeypatch.setenv("EXPENSES_DB_PATH", str(db_file))
    init_db(str(db_file))
    with TestClient(app) as test_client:
        yield test_client


def test_default_summary_and_budget_seeded(client: TestClient) -> None:
    resp = client.get("/api/summary")
    assert resp.status_code == 200
    data = resp.json()
    assert data["total_spent_paise"] == 0
    assert data["total_count"] == 0
    assert data["monthly_budget_paise"] == 500000
    assert data["remaining_budget_paise"] == 500000
    assert data["is_over_budget"] is False
    assert data["over_budget_paise"] == 0
    assert data["top_category"] is None


@pytest.mark.parametrize(
    "bad_title",
    ["", "   ", "\t\n  "],
)
def test_validation_rejects_empty_or_whitespace_title(
    client: TestClient, bad_title: str
) -> None:
    resp = client.post(
        "/api/expenses",
        json={
            "title": bad_title,
            "amount": 100,
            "category": "Food",
            "expense_date": "2026-12-15",
        },
    )
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "bad_amount",
    [0, 0.0, "0.00", -1, -50.25, 10.123, "abc", True],
)
def test_validation_rejects_invalid_amounts(
    client: TestClient, bad_amount: object
) -> None:
    resp = client.post(
        "/api/expenses",
        json={
            "title": "Coffee",
            "amount": bad_amount,
            "category": "Food",
            "expense_date": "2026-12-15",
        },
    )
    assert resp.status_code == 422


@pytest.mark.parametrize(
    "bad_date",
    ["2026-02-30", "2026-13-01", "2026-00-10", "15-12-2026", "not-a-date", ""],
)
def test_validation_rejects_invalid_dates(
    client: TestClient, bad_date: str
) -> None:
    resp = client.post(
        "/api/expenses",
        json={
            "title": "Train Ticket",
            "amount": 150,
            "category": "Travel",
            "expense_date": bad_date,
        },
    )
    assert resp.status_code == 422


def test_validation_rejects_invalid_category(client: TestClient) -> None:
    resp = client.post(
        "/api/expenses",
        json={
            "title": "Gadget",
            "amount": 999,
            "category": "Electronics",
            "expense_date": "2026-12-15",
        },
    )
    assert resp.status_code == 422


def test_decimal_precision_zero_point_one_plus_zero_point_two(
    client: TestClient,
) -> None:
    r1 = client.post(
        "/api/expenses",
        json={
            "title": "Item A",
            "amount": 0.10,
            "category": "Others",
            "expense_date": "2026-12-15",
        },
    )
    r2 = client.post(
        "/api/expenses",
        json={
            "title": "Item B",
            "amount": 0.20,
            "category": "Others",
            "expense_date": "2026-12-15",
        },
    )
    assert r1.status_code == 201
    assert r2.status_code == 201

    summary = client.get("/api/summary").json()
    assert summary["total_spent_paise"] == 30
    assert summary["total_spent"] == 0.30
    assert summary["total_spent_formatted"] == "0.30"
    assert summary["remaining_budget_paise"] == 499970
    assert summary["remaining_budget_formatted"] == "4999.70"


def test_five_thousand_budget_challenge_scenario(client: TestClient) -> None:
    # Step 1: Add initial 5 expenses
    items = [
        ("Lunch", 250, "Food", "2026-12-10"),
        ("Bus Pass", 800, "Travel", "2026-12-11"),
        ("Movie", 350, "Entertainment", "2026-12-12"),
        ("Groceries", 1200, "Food", "2026-12-13"),
        ("Internet", 700, "Bills", "2026-12-14"),
    ]
    created_ids = {}
    for title, amount, category, exp_date in items:
        resp = client.post(
            "/api/expenses",
            json={
                "title": title,
                "amount": amount,
                "category": category,
                "expense_date": exp_date,
                "description": f"{title} expense",
            },
        )
        assert resp.status_code == 201
        created_ids[title] = resp.json()["id"]

    summary = client.get("/api/summary").json()
    assert summary["total_count"] == 5
    assert summary["total_spent"] == 3300.0
    assert summary["remaining_budget"] == 1700.0
    assert summary["top_category"] == "Food"
    assert summary["is_over_budget"] is False

    # Step 2: Edit Lunch from ₹250 to ₹300 without duplicating
    edit_resp = client.put(
        f"/api/expenses/{created_ids['Lunch']}",
        json={
            "title": "Lunch",
            "amount": 300,
            "category": "Food",
            "expense_date": "2026-12-10",
            "description": "Updated lunch",
        },
    )
    assert edit_resp.status_code == 200
    assert edit_resp.json()["id"] == created_ids["Lunch"]
    assert edit_resp.json()["amount"] == 300.0

    summary_after_edit = client.get("/api/summary").json()
    assert summary_after_edit["total_count"] == 5
    assert summary_after_edit["total_spent"] == 3350.0
    assert summary_after_edit["remaining_budget"] == 1650.0

    # Step 3: Delete Movie (₹350)
    del_resp = client.delete(f"/api/expenses/{created_ids['Movie']}")
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted"] is True

    summary_after_delete = client.get("/api/summary").json()
    assert summary_after_delete["total_count"] == 4
    assert summary_after_delete["total_spent"] == 3000.0
    assert summary_after_delete["remaining_budget"] == 2000.0
    assert summary_after_delete["is_over_budget"] is False

    # Step 4: Add ₹3,000 expense -> triggers over-budget warning (total ₹6,000 vs ₹5,000)
    over_resp = client.post(
        "/api/expenses",
        json={
            "title": "Winter Jacket",
            "amount": 3000,
            "category": "Shopping",
            "expense_date": "2026-12-15",
        },
    )
    assert over_resp.status_code == 201

    summary_over = client.get("/api/summary").json()
    assert summary_over["total_count"] == 5
    assert summary_over["total_spent"] == 6000.0
    assert summary_over["remaining_budget"] == -1000.0
    assert summary_over["is_over_budget"] is True
    assert summary_over["over_budget_amount"] == 1000.0
    assert summary_over["top_category"] == "Shopping"


def test_filtering_ordering_budget_update_and_not_found(
    client: TestClient,
) -> None:
    client.post(
        "/api/expenses",
        json={
            "title": "Morning Coffee",
            "amount": 120.50,
            "category": "Food",
            "expense_date": "2026-12-01",
        },
    )
    client.post(
        "/api/expenses",
        json={
            "title": "Airport Cab",
            "amount": 650,
            "category": "Travel",
            "expense_date": "2026-12-05",
        },
    )
    client.post(
        "/api/expenses",
        json={
            "title": "Evening Coffee",
            "amount": 180,
            "category": "Food",
            "expense_date": "2026-12-05",
        },
    )

    # Ordering: most recent date first, then highest ID first
    all_items = client.get("/api/expenses").json()
    assert [x["title"] for x in all_items] == [
        "Evening Coffee",
        "Airport Cab",
        "Morning Coffee",
    ]

    # Case-insensitive search
    search_items = client.get("/api/expenses", params={"search": "cOfFeE"}).json()
    assert [x["title"] for x in search_items] == ["Evening Coffee", "Morning Coffee"]

    # Category + date range filter
    filtered = client.get(
        "/api/expenses",
        params={"category": "Food", "start_date": "2026-12-02", "end_date": "2026-12-06"},
    ).json()
    assert [x["title"] for x in filtered] == ["Evening Coffee"]

    # Reducing budget below already-spent triggers over-budget cleanly
    budget_resp = client.put("/api/budget", json={"monthly_budget": 500})
    assert budget_resp.status_code == 200
    assert budget_resp.json()["monthly_budget_paise"] == 50000

    summary = client.get("/api/summary").json()
    assert summary["total_spent_paise"] == 95050
    assert summary["is_over_budget"] is True
    assert summary["over_budget_paise"] == 45050

    # Non-existent IDs return 404
    assert client.put(
        "/api/expenses/9999",
        json={
            "title": "Ghost",
            "amount": 10,
            "category": "Others",
            "expense_date": "2026-12-05",
        },
    ).status_code == 404
    assert client.delete("/api/expenses/9999").status_code == 404
