"""Business logic and raw parameterized SQL queries for expenses and budgets."""

from __future__ import annotations

import sqlite3
from decimal import Decimal
from typing import Any, Dict, List, Optional

from app.database import DEFAULT_MONTHLY_BUDGET_PAISE, db_session
from app.schemas import (
    ALLOWED_CATEGORIES,
    BudgetResponse,
    BudgetUpdate,
    CategoryBreakdown,
    ExpenseCreate,
    ExpenseResponse,
    ExpenseUpdate,
    SummaryResponse,
    paise_to_rupees_float,
    paise_to_rupees_str,
)


def _row_to_expense(row: sqlite3.Row) -> ExpenseResponse:
    paise = int(row["amount_paise"])
    return ExpenseResponse(
        id=int(row["id"]),
        title=str(row["title"]),
        amount=paise_to_rupees_float(paise),
        amount_paise=paise,
        amount_formatted=paise_to_rupees_str(paise),
        category=row["category"],
        expense_date=str(row["expense_date"]),
        description=str(row["description"] or ""),
        created_at=str(row["created_at"] or ""),
    )


def _escape_like(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def list_expenses(
    *,
    category: Optional[str] = None,
    search: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[ExpenseResponse]:
    """Fetch expenses ordered by most recent date and ID, with optional filters."""
    clauses: List[str] = []
    params: List[Any] = []

    if category and category != "All":
        clauses.append("category = ?")
        params.append(category)

    if search and search.strip():
        escaped = _escape_like(search.strip())
        clauses.append("LOWER(title) LIKE LOWER(?) ESCAPE '\\'")
        params.append(f"%{escaped}%")

    if start_date:
        clauses.append("expense_date >= ?")
        params.append(start_date)

    if end_date:
        clauses.append("expense_date <= ?")
        params.append(end_date)

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    query = f"""
        SELECT id, title, amount_paise, category, expense_date, description, created_at
        FROM expenses
        {where_sql}
        ORDER BY expense_date DESC, id DESC;
    """

    with db_session(db_path) as conn:
        rows = conn.execute(query, params).fetchall()
    return [_row_to_expense(row) for row in rows]


def get_expense(
    expense_id: int,
    *,
    db_path: Optional[str] = None,
) -> Optional[ExpenseResponse]:
    """Retrieve a single expense by ID, or None if not found."""
    with db_session(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, title, amount_paise, category, expense_date, description, created_at
            FROM expenses
            WHERE id = ?;
            """,
            (expense_id,),
        ).fetchone()
    return _row_to_expense(row) if row is not None else None


def create_expense(
    payload: ExpenseCreate,
    *,
    db_path: Optional[str] = None,
) -> ExpenseResponse:
    """Insert a validated expense record and return the saved row."""
    with db_session(db_path) as conn:
        cursor = conn.execute(
            """
            INSERT INTO expenses (title, amount_paise, category, expense_date, description)
            VALUES (?, ?, ?, ?, ?);
            """,
            (
                payload.title,
                payload.amount_paise,
                payload.category,
                payload.expense_date,
                payload.description,
            ),
        )
        new_id = int(cursor.lastrowid)
        row = conn.execute(
            """
            SELECT id, title, amount_paise, category, expense_date, description, created_at
            FROM expenses
            WHERE id = ?;
            """,
            (new_id,),
        ).fetchone()
    return _row_to_expense(row)


def update_expense(
    expense_id: int,
    payload: ExpenseUpdate,
    *,
    db_path: Optional[str] = None,
) -> Optional[ExpenseResponse]:
    """Update an existing expense in place without duplicating it."""
    with db_session(db_path) as conn:
        cursor = conn.execute(
            """
            UPDATE expenses
            SET title = ?,
                amount_paise = ?,
                category = ?,
                expense_date = ?,
                description = ?
            WHERE id = ?;
            """,
            (
                payload.title,
                payload.amount_paise,
                payload.category,
                payload.expense_date,
                payload.description,
                expense_id,
            ),
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute(
            """
            SELECT id, title, amount_paise, category, expense_date, description, created_at
            FROM expenses
            WHERE id = ?;
            """,
            (expense_id,),
        ).fetchone()
    return _row_to_expense(row) if row is not None else None


def delete_expense(
    expense_id: int,
    *,
    db_path: Optional[str] = None,
) -> bool:
    """Delete an expense by ID. Returns True if a row was removed."""
    with db_session(db_path) as conn:
        cursor = conn.execute(
            "DELETE FROM expenses WHERE id = ?;",
            (expense_id,),
        )
        return cursor.rowcount > 0


def get_budget(*, db_path: Optional[str] = None) -> BudgetResponse:
    """Fetch the configured monthly budget."""
    with db_session(db_path) as conn:
        row = conn.execute(
            "SELECT monthly_budget_paise FROM budget_settings WHERE id = 1;"
        ).fetchone()
    budget_paise = (
        int(row["monthly_budget_paise"])
        if row is not None
        else DEFAULT_MONTHLY_BUDGET_PAISE
    )
    return BudgetResponse(
        monthly_budget_paise=budget_paise,
        monthly_budget=paise_to_rupees_float(budget_paise),
        monthly_budget_formatted=paise_to_rupees_str(budget_paise),
    )


def update_budget(
    payload: BudgetUpdate,
    *,
    db_path: Optional[str] = None,
) -> BudgetResponse:
    """Update the single-row monthly budget setting."""
    with db_session(db_path) as conn:
        conn.execute(
            """
            INSERT INTO budget_settings (id, monthly_budget_paise)
            VALUES (1, ?)
            ON CONFLICT(id) DO UPDATE SET monthly_budget_paise = excluded.monthly_budget_paise;
            """,
            (payload.monthly_budget_paise,),
        )
    return BudgetResponse(
        monthly_budget_paise=payload.monthly_budget_paise,
        monthly_budget=paise_to_rupees_float(payload.monthly_budget_paise),
        monthly_budget_formatted=paise_to_rupees_str(payload.monthly_budget_paise),
    )


def get_summary(*, db_path: Optional[str] = None) -> SummaryResponse:
    """Compute spending totals, per-category aggregates, and budget status using SQL."""
    with db_session(db_path) as conn:
        totals_row = conn.execute(
            """
            SELECT
                COALESCE(SUM(amount_paise), 0) AS total_spent_paise,
                COUNT(*) AS total_count
            FROM expenses;
            """
        ).fetchone()

        category_rows = conn.execute(
            """
            SELECT
                category,
                COALESCE(SUM(amount_paise), 0) AS category_total_paise,
                COUNT(*) AS category_count
            FROM expenses
            GROUP BY category
            ORDER BY category_total_paise DESC, category ASC;
            """
        ).fetchall()

        budget_row = conn.execute(
            "SELECT monthly_budget_paise FROM budget_settings WHERE id = 1;"
        ).fetchone()

    total_spent_paise = int(totals_row["total_spent_paise"])
    total_count = int(totals_row["total_count"])
    monthly_budget_paise = (
        int(budget_row["monthly_budget_paise"])
        if budget_row is not None
        else DEFAULT_MONTHLY_BUDGET_PAISE
    )

    remaining_budget_paise = monthly_budget_paise - total_spent_paise
    is_over_budget = total_spent_paise > monthly_budget_paise
    over_budget_paise = max(0, total_spent_paise - monthly_budget_paise)

    category_totals: Dict[str, int] = {cat: 0 for cat in ALLOWED_CATEGORIES}
    category_counts: Dict[str, int] = {cat: 0 for cat in ALLOWED_CATEGORIES}

    for row in category_rows:
        cat = str(row["category"])
        category_totals[cat] = int(row["category_total_paise"])
        category_counts[cat] = int(row["category_count"])

    top_category: Optional[str] = None
    top_category_paise = 0
    if category_rows:
        top_category = str(category_rows[0]["category"])
        top_category_paise = int(category_rows[0]["category_total_paise"])

    breakdown: List[CategoryBreakdown] = []
    ordered_categories = sorted(
        category_totals.keys(),
        key=lambda cat: (-category_totals[cat], ALLOWED_CATEGORIES.index(cat)),
    )
    for cat in ordered_categories:
        cat_paise = category_totals[cat]
        pct = (
            float(
                (Decimal(cat_paise) * Decimal("100") / Decimal(total_spent_paise)).quantize(
                    Decimal("0.1")
                )
            )
            if total_spent_paise > 0
            else 0.0
        )
        breakdown.append(
            CategoryBreakdown(
                category=cat,
                total_paise=cat_paise,
                total_amount=paise_to_rupees_float(cat_paise),
                total_formatted=paise_to_rupees_str(cat_paise),
                count=category_counts[cat],
                percentage=pct,
            )
        )

    return SummaryResponse(
        total_spent_paise=total_spent_paise,
        total_spent=paise_to_rupees_float(total_spent_paise),
        total_spent_formatted=paise_to_rupees_str(total_spent_paise),
        total_count=total_count,
        monthly_budget_paise=monthly_budget_paise,
        monthly_budget=paise_to_rupees_float(monthly_budget_paise),
        monthly_budget_formatted=paise_to_rupees_str(monthly_budget_paise),
        remaining_budget_paise=remaining_budget_paise,
        remaining_budget=paise_to_rupees_float(remaining_budget_paise),
        remaining_budget_formatted=paise_to_rupees_str(remaining_budget_paise),
        is_over_budget=is_over_budget,
        over_budget_paise=over_budget_paise,
        over_budget_amount=paise_to_rupees_float(over_budget_paise),
        over_budget_formatted=paise_to_rupees_str(over_budget_paise),
        top_category=top_category,
        top_category_paise=top_category_paise,
        top_category_amount=paise_to_rupees_float(top_category_paise),
        category_totals=category_totals,
        category_breakdown=breakdown,
    )
