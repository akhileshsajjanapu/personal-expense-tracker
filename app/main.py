"""FastAPI HTTP layer for the Personal Expense Tracker."""

from __future__ import annotations

from contextlib import asynccontextmanager
from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from fastapi import FastAPI, HTTPException, Query, status
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import service
from app.database import init_db
from app.schemas import (
    ALLOWED_CATEGORIES,
    BudgetResponse,
    BudgetUpdate,
    ExpenseCreate,
    ExpenseResponse,
    ExpenseUpdate,
    SummaryResponse,
)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure SQLite tables and default budget are initialized on startup."""
    init_db()
    yield


app = FastAPI(
    title="Personal Expense Tracker",
    description="Track daily expenses, categorize spending, and monitor your monthly INR budget.",
    version="1.0.0",
    lifespan=lifespan,
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


def _validate_optional_date(value: Optional[str], field_name: str) -> Optional[str]:
    if value is None or not value.strip():
        return None
    cleaned = value.strip()
    try:
        date.fromisoformat(cleaned)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid {field_name}: must be a valid YYYY-MM-DD date.",
        ) from exc
    return cleaned


@app.get("/", include_in_schema=False)
def serve_index() -> FileResponse:
    """Serve the single-page frontend application."""
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/expenses", response_model=List[ExpenseResponse])
def get_expenses(
    category: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
) -> List[ExpenseResponse]:
    """Return expenses ordered by most recent date, optionally filtered."""
    if category and category != "All" and category not in ALLOWED_CATEGORIES:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid category '{category}'.",
        )
    valid_start = _validate_optional_date(start_date, "start_date")
    valid_end = _validate_optional_date(end_date, "end_date")
    if valid_start and valid_end and valid_start > valid_end:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="start_date cannot be after end_date.",
        )

    return service.list_expenses(
        category=category,
        search=search,
        start_date=valid_start,
        end_date=valid_end,
    )


@app.post(
    "/api/expenses",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_expense(payload: ExpenseCreate) -> ExpenseResponse:
    """Create a new expense entry."""
    return service.create_expense(payload)


@app.put("/api/expenses/{expense_id}", response_model=ExpenseResponse)
def edit_expense(expense_id: int, payload: ExpenseUpdate) -> ExpenseResponse:
    """Update an existing expense by ID."""
    updated = service.update_expense(expense_id, payload)
    if updated is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Expense with id {expense_id} not found.",
        )
    return updated


@app.delete("/api/expenses/{expense_id}")
def remove_expense(expense_id: int) -> Dict[str, object]:
    """Delete an existing expense by ID."""
    deleted = service.delete_expense(expense_id)
    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Expense with id {expense_id} not found.",
        )
    return {"deleted": True, "id": expense_id}


@app.get("/api/summary", response_model=SummaryResponse)
def read_summary() -> SummaryResponse:
    """Return aggregated spend, category breakdown, and budget status."""
    return service.get_summary()


@app.put("/api/budget", response_model=BudgetResponse)
def set_budget(payload: BudgetUpdate) -> BudgetResponse:
    """Update the monthly spending budget."""
    return service.update_budget(payload)
