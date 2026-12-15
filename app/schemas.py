"""Pydantic schemas and strict input validation for expenses and budgets."""

from __future__ import annotations

import math
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, field_validator

ALLOWED_CATEGORIES = (
    "Food",
    "Travel",
    "Shopping",
    "Bills",
    "Entertainment",
    "Others",
)

CategoryType = Literal[
    "Food",
    "Travel",
    "Shopping",
    "Bills",
    "Entertainment",
    "Others",
]

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def parse_amount_to_paise(value: Union[Decimal, int, float, str]) -> int:
    """Validate a positive monetary amount (<= 2 decimal places) into integer paise."""
    if isinstance(value, bool):
        raise ValueError("Amount must be a valid number.")

    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Amount must be a finite number.")
        raw_str = str(value)
    elif isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Amount must be a finite number.")
        raw_str = format(value, "f")
    elif isinstance(value, int):
        raw_str = str(value)
    elif isinstance(value, str):
        raw_str = value.strip()
        if not raw_str:
            raise ValueError("Amount is required.")
    else:
        raise ValueError("Amount must be a valid number.")

    try:
        dec = Decimal(raw_str)
    except InvalidOperation as exc:
        raise ValueError("Amount must be a valid decimal number.") from exc

    if not dec.is_finite():
        raise ValueError("Amount must be a finite number.")

    if dec <= 0:
        raise ValueError("Amount must be greater than 0.")

    normalized = dec.normalize()
    exponent = normalized.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("Amount can have at most 2 decimal places.")

    paise_dec = dec * Decimal("100")
    return int(paise_dec.to_integral_exact())


def paise_to_rupees_float(paise: int) -> float:
    """Convert integer paise to exact 2-decimal float for JSON serialization."""
    return float(Decimal(paise) / Decimal("100"))


def paise_to_rupees_str(paise: int) -> str:
    """Convert integer paise to exact 2-decimal string without float drift."""
    return f"{Decimal(paise) / Decimal('100'):.2f}"


class ExpenseBase(BaseModel):
    """Shared validation fields for creating and updating an expense."""

    model_config = ConfigDict(str_strip_whitespace=False)

    title: str = Field(..., max_length=120)
    amount: Decimal = Field(...)
    category: CategoryType
    expense_date: str
    description: str = Field(default="", max_length=500)

    @field_validator("title", mode="before")
    @classmethod
    def validate_title(cls, value: object) -> str:
        if not isinstance(value, str):
            raise ValueError("Title must be a string.")
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("Title cannot be empty or whitespace only.")
        return trimmed

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, value: object) -> Decimal:
        paise = parse_amount_to_paise(value)  # type: ignore[arg-type]
        return Decimal(paise) / Decimal("100")

    @field_validator("expense_date", mode="before")
    @classmethod
    def validate_expense_date(cls, value: object) -> str:
        if isinstance(value, date):
            return value.isoformat()
        if not isinstance(value, str):
            raise ValueError("Expense date must be a valid YYYY-MM-DD string.")
        cleaned = value.strip()
        if not _ISO_DATE_RE.match(cleaned):
            raise ValueError("Expense date must use YYYY-MM-DD format.")
        try:
            date.fromisoformat(cleaned)
        except ValueError as exc:
            raise ValueError("Expense date is not a valid calendar date.") from exc
        return cleaned

    @field_validator("description", mode="before")
    @classmethod
    def validate_description(cls, value: object) -> str:
        if value is None:
            return ""
        if not isinstance(value, str):
            raise ValueError("Description must be a string.")
        return value.strip()

    @property
    def amount_paise(self) -> int:
        return int((self.amount * Decimal("100")).to_integral_exact())


class ExpenseCreate(ExpenseBase):
    """Schema for creating an expense."""


class ExpenseUpdate(ExpenseBase):
    """Schema for updating an expense."""


class ExpenseResponse(BaseModel):
    """Serialized expense returned by the API."""

    id: int
    title: str
    amount: float
    amount_paise: int
    amount_formatted: str
    category: CategoryType
    expense_date: str
    description: str
    created_at: str


class BudgetUpdate(BaseModel):
    """Schema for updating the monthly budget."""

    monthly_budget: Decimal

    @field_validator("monthly_budget", mode="before")
    @classmethod
    def validate_monthly_budget(cls, value: object) -> Decimal:
        paise = parse_amount_to_paise(value)  # type: ignore[arg-type]
        return Decimal(paise) / Decimal("100")

    @property
    def monthly_budget_paise(self) -> int:
        return int((self.monthly_budget * Decimal("100")).to_integral_exact())


class CategoryBreakdown(BaseModel):
    """Aggregated spend and count for a single category."""

    category: str
    total_paise: int
    total_amount: float
    total_formatted: str
    count: int
    percentage: float


class SummaryResponse(BaseModel):
    """Aggregated spending and budget summary."""

    total_spent_paise: int
    total_spent: float
    total_spent_formatted: str
    total_count: int
    monthly_budget_paise: int
    monthly_budget: float
    monthly_budget_formatted: str
    remaining_budget_paise: int
    remaining_budget: float
    remaining_budget_formatted: str
    is_over_budget: bool
    over_budget_paise: int
    over_budget_amount: float
    over_budget_formatted: str
    top_category: Optional[str]
    top_category_paise: int
    top_category_amount: float
    category_totals: Dict[str, int]
    category_breakdown: List[CategoryBreakdown]


class BudgetResponse(BaseModel):
    """Serialized budget settings."""

    monthly_budget_paise: int
    monthly_budget: float
    monthly_budget_formatted: str
