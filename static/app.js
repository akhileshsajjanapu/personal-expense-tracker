"use strict";

const ALLOWED_CATEGORIES = [
  "Food",
  "Travel",
  "Shopping",
  "Bills",
  "Entertainment",
  "Others",
];

const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const state = {
  expenses: [],
  summary: null,
  editingId: null,
  pendingDeleteExpense: null,
  filters: {
    search: "",
    category: "All",
    start_date: "",
    end_date: "",
  },
};

const els = {
  budgetForm: document.getElementById("budget-form"),
  budgetInput: document.getElementById("budget-input"),
  budgetError: document.getElementById("budget-error"),
  exportCsvBtn: document.getElementById("export-csv-btn"),

  overBudgetBanner: document.getElementById("over-budget-banner"),
  overBudgetMessage: document.getElementById("over-budget-message"),
  toastBanner: document.getElementById("toast-banner"),

  summaryTotalSpent: document.getElementById("summary-total-spent"),
  summaryBudgetRatio: document.getElementById("summary-budget-ratio"),
  budgetProgressBar: document.getElementById("budget-progress-bar"),
  remainingCard: document.getElementById("remaining-card"),
  summaryRemaining: document.getElementById("summary-remaining"),
  summaryRemainingMeta: document.getElementById("summary-remaining-meta"),
  summaryCount: document.getElementById("summary-count"),
  summaryTopCategory: document.getElementById("summary-top-category"),
  summaryTopCategoryMeta: document.getElementById("summary-top-category-meta"),

  categoryBreakdownList: document.getElementById("category-breakdown-list"),

  expenseForm: document.getElementById("expense-form"),
  formHeading: document.getElementById("form-heading"),
  editBadge: document.getElementById("edit-badge"),
  expenseIdInput: document.getElementById("expense-id"),
  titleInput: document.getElementById("title-input"),
  amountInput: document.getElementById("amount-input"),
  categoryInput: document.getElementById("category-input"),
  dateInput: document.getElementById("date-input"),
  descriptionInput: document.getElementById("description-input"),
  submitBtn: document.getElementById("submit-btn"),
  cancelEditBtn: document.getElementById("cancel-edit-btn"),

  titleError: document.getElementById("title-error"),
  amountError: document.getElementById("amount-error"),
  categoryError: document.getElementById("category-error"),
  dateError: document.getElementById("date-error"),
  descriptionError: document.getElementById("description-error"),
  formGeneralError: document.getElementById("form-general-error"),

  filterSearch: document.getElementById("filter-search"),
  filterCategory: document.getElementById("filter-category"),
  filterStartDate: document.getElementById("filter-start-date"),
  filterEndDate: document.getElementById("filter-end-date"),
  resetFiltersBtn: document.getElementById("reset-filters-btn"),

  filteredMeta: document.getElementById("filtered-meta"),
  emptyState: document.getElementById("empty-state"),
  emptyStateTitle: document.getElementById("empty-state-title"),
  emptyStateMessage: document.getElementById("empty-state-message"),
  emptyResetBtn: document.getElementById("empty-reset-btn"),
  tableWrapper: document.getElementById("expenses-table-wrapper"),
  expensesTbody: document.getElementById("expenses-tbody"),

  deleteModal: document.getElementById("delete-modal"),
  deleteModalMessage: document.getElementById("delete-modal-message"),
  cancelDeleteBtn: document.getElementById("cancel-delete-btn"),
  confirmDeleteBtn: document.getElementById("confirm-delete-btn"),
};

let toastTimer = null;
let searchTimer = null;

function todayISO() {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function formatINRFromPaise(paise) {
  const numeric = Number(paise) / 100;
  return inrFormatter.format(numeric);
}

function showToast(message) {
  els.toastBanner.textContent = message;
  els.toastBanner.classList.remove("hidden");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => {
    els.toastBanner.classList.add("hidden");
  }, 3000);
}

function clearFormErrors() {
  const fields = [
    [els.titleInput, els.titleError],
    [els.amountInput, els.amountError],
    [els.categoryInput, els.categoryError],
    [els.dateInput, els.dateError],
    [els.descriptionInput, els.descriptionError],
  ];
  for (const [input, err] of fields) {
    input.classList.remove("input-invalid");
    err.textContent = "";
  }
  els.formGeneralError.textContent = "";
}

function setFieldError(inputEl, errorEl, message) {
  inputEl.classList.add("input-invalid");
  errorEl.textContent = message;
}

function isValidISODate(dateStr) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dateStr)) {
    return false;
  }
  const [y, m, d] = dateStr.split("-").map(Number);
  const parsed = new Date(Date.UTC(y, m - 1, d));
  return (
    parsed.getUTCFullYear() === y &&
    parsed.getUTCMonth() + 1 === m &&
    parsed.getUTCDate() === d
  );
}

function validateAmountString(rawValue) {
  const trimmed = String(rawValue ?? "").trim();
  if (!trimmed) {
    return "Amount is required.";
  }
  if (!/^-?(?:\d+(?:\.\d+)?|\.\d+)$/.test(trimmed)) {
    return "Enter a valid numeric amount.";
  }
  const num = Number(trimmed);
  if (!Number.isFinite(num) || num <= 0) {
    return "Amount must be greater than ₹0.00.";
  }
  const parts = trimmed.split(".");
  if (parts[1] && parts[1].length > 2) {
    return "Amount can have at most 2 decimal places.";
  }
  return null;
}

function validateExpenseForm() {
  clearFormErrors();
  let isValid = true;

  const title = els.titleInput.value.trim();
  if (!title) {
    setFieldError(els.titleInput, els.titleError, "Title is required and cannot be blank.");
    isValid = false;
  }

  const amountErr = validateAmountString(els.amountInput.value);
  if (amountErr) {
    setFieldError(els.amountInput, els.amountError, amountErr);
    isValid = false;
  }

  const category = els.categoryInput.value;
  if (!ALLOWED_CATEGORIES.includes(category)) {
    setFieldError(els.categoryInput, els.categoryError, "Please select a valid category.");
    isValid = false;
  }

  const expenseDate = els.dateInput.value.trim();
  if (!expenseDate || !isValidISODate(expenseDate)) {
    setFieldError(els.dateInput, els.dateError, "Please choose a valid date (YYYY-MM-DD).");
    isValid = false;
  }

  return isValid;
}

async function apiRequest(url, options = {}) {
  const response = await fetch(url, {
    headers: {
      "Content-Type": "application/json",
      ...(options.headers || {}),
    },
    ...options,
  });

  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    const error = new Error("API request failed");
    error.status = response.status;
    error.payload = data;
    throw error;
  }
  return data;
}

function extractApiErrorMessage(err) {
  const detail = err?.payload?.detail;
  if (typeof detail === "string") {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    return detail.map((item) => item.msg || "Invalid input").join(" ");
  }
  return "Something went wrong. Please try again.";
}

function applyServerFieldErrors(err) {
  const detail = err?.payload?.detail;
  if (!Array.isArray(detail)) {
    els.formGeneralError.textContent = extractApiErrorMessage(err);
    return;
  }

  let mapped = false;
  for (const item of detail) {
    const loc = Array.isArray(item.loc) ? item.loc[item.loc.length - 1] : "";
    const msg = String(item.msg || "Invalid value").replace(/^Value error,\s*/i, "");
    if (loc === "title") {
      setFieldError(els.titleInput, els.titleError, msg);
      mapped = true;
    } else if (loc === "amount") {
      setFieldError(els.amountInput, els.amountError, msg);
      mapped = true;
    } else if (loc === "category") {
      setFieldError(els.categoryInput, els.categoryError, msg);
      mapped = true;
    } else if (loc === "expense_date") {
      setFieldError(els.dateInput, els.dateError, msg);
      mapped = true;
    } else if (loc === "description") {
      setFieldError(els.descriptionInput, els.descriptionError, msg);
      mapped = true;
    }
  }
  if (!mapped) {
    els.formGeneralError.textContent = extractApiErrorMessage(err);
  }
}

function buildExpensesQueryUrl() {
  const params = new URLSearchParams();
  if (state.filters.category && state.filters.category !== "All") {
    params.set("category", state.filters.category);
  }
  if (state.filters.search.trim()) {
    params.set("search", state.filters.search.trim());
  }
  if (state.filters.start_date) {
    params.set("start_date", state.filters.start_date);
  }
  if (state.filters.end_date) {
    params.set("end_date", state.filters.end_date);
  }
  const qs = params.toString();
  return qs ? `/api/expenses?${qs}` : "/api/expenses";
}

async function refreshData() {
  const [expenses, summary] = await Promise.all([
    apiRequest(buildExpensesQueryUrl()),
    apiRequest("/api/summary"),
  ]);
  state.expenses = expenses;
  state.summary = summary;
  renderSummary(summary);
  renderBreakdown(summary);
  renderExpenses(expenses, summary);
}

function renderSummary(summary) {
  if (!summary) return;

  els.budgetInput.value = summary.monthly_budget_formatted;
  els.summaryTotalSpent.textContent = formatINRFromPaise(summary.total_spent_paise);
  els.summaryCount.textContent = String(summary.total_count);

  const budgetPaise = summary.monthly_budget_paise;
  const spentPaise = summary.total_spent_paise;
  const rawPct = budgetPaise > 0 ? Math.round((spentPaise / budgetPaise) * 100) : 0;
  const barWidth = Math.min(100, Math.max(0, rawPct));

  els.budgetProgressBar.style.width = `${barWidth}%`;
  els.budgetProgressBar.classList.remove("is-warning", "is-danger");
  if (summary.is_over_budget) {
    els.budgetProgressBar.classList.add("is-danger");
  } else if (rawPct >= 80) {
    els.budgetProgressBar.classList.add("is-warning");
  }

  els.summaryBudgetRatio.textContent = `${rawPct}% of ${formatINRFromPaise(budgetPaise)} budget`;

  if (summary.is_over_budget) {
    els.remainingCard.classList.add("over-budget");
    els.summaryRemaining.textContent = `-${formatINRFromPaise(summary.over_budget_paise)}`;
    els.summaryRemainingMeta.textContent = `Over budget by ${formatINRFromPaise(summary.over_budget_paise)}`;

    els.overBudgetBanner.classList.remove("hidden");
    els.overBudgetMessage.textContent =
      `You have spent ${formatINRFromPaise(spentPaise)}, which exceeds your ${formatINRFromPaise(budgetPaise)} monthly budget by ${formatINRFromPaise(summary.over_budget_paise)}.`;
  } else {
    els.remainingCard.classList.remove("over-budget");
    els.summaryRemaining.textContent = formatINRFromPaise(summary.remaining_budget_paise);
    els.summaryRemainingMeta.textContent = "Available to spend";
    els.overBudgetBanner.classList.add("hidden");
  }

  if (summary.top_category) {
    els.summaryTopCategory.textContent = summary.top_category;
    els.summaryTopCategoryMeta.textContent = `${formatINRFromPaise(summary.top_category_paise)} spent`;
  } else {
    els.summaryTopCategory.textContent = "—";
    els.summaryTopCategoryMeta.textContent = "No spending yet";
  }
}

function renderBreakdown(summary) {
  els.categoryBreakdownList.innerHTML = "";
  if (!summary || !Array.isArray(summary.category_breakdown)) return;

  for (const item of summary.category_breakdown) {
    const li = document.createElement("li");
    li.className = "breakdown-item";

    const row = document.createElement("div");
    row.className = "breakdown-row";

    const badge = document.createElement("span");
    badge.className = `category-badge cat-${item.category}`;
    badge.textContent = item.category;

    const meta = document.createElement("span");
    meta.className = "breakdown-meta";
    meta.textContent = `${formatINRFromPaise(item.total_paise)} (${item.count}) · ${item.percentage.toFixed(1)}%`;

    row.appendChild(badge);
    row.appendChild(meta);

    const track = document.createElement("div");
    track.className = "breakdown-bar-track";

    const fill = document.createElement("div");
    fill.className = `breakdown-bar-fill fill-${item.category}`;
    fill.style.width = `${Math.min(100, Math.max(0, item.percentage))}%`;

    track.appendChild(fill);
    li.appendChild(row);
    li.appendChild(track);
    els.categoryBreakdownList.appendChild(li);
  }
}

function hasActiveFilters() {
  return Boolean(
    state.filters.search.trim() ||
    (state.filters.category && state.filters.category !== "All") ||
    state.filters.start_date ||
    state.filters.end_date
  );
}

function renderExpenses(expenses, summary) {
  const totalCount = summary ? summary.total_count : expenses.length;
  const shownCount = expenses.length;
  const filteredTotalPaise = expenses.reduce((acc, item) => acc + item.amount_paise, 0);

  if (hasActiveFilters()) {
    els.filteredMeta.textContent = `Showing ${shownCount} of ${totalCount} expenses · Filtered total: ${formatINRFromPaise(filteredTotalPaise)}`;
  } else {
    els.filteredMeta.textContent = `Showing ${shownCount} ${shownCount === 1 ? "expense" : "expenses"}`;
  }

  els.expensesTbody.innerHTML = "";

  if (expenses.length === 0) {
    els.tableWrapper.classList.add("hidden");
    els.emptyState.classList.remove("hidden");

    if (hasActiveFilters() && totalCount > 0) {
      els.emptyStateTitle.textContent = "No matching expenses found";
      els.emptyStateMessage.textContent = "Try adjusting your title search, category, or date range filters.";
      els.emptyResetBtn.classList.remove("hidden");
    } else if (hasActiveFilters()) {
      els.emptyStateTitle.textContent = "No matching expenses found";
      els.emptyStateMessage.textContent = "No expenses match these filters yet.";
      els.emptyResetBtn.classList.remove("hidden");
    } else {
      els.emptyStateTitle.textContent = "No expenses recorded yet";
      els.emptyStateMessage.textContent = "Add your first expense using the form to start tracking your budget.";
      els.emptyResetBtn.classList.add("hidden");
    }
    return;
  }

  els.emptyState.classList.add("hidden");
  els.tableWrapper.classList.remove("hidden");

  for (const expense of expenses) {
    const tr = document.createElement("tr");
    tr.dataset.expenseId = String(expense.id);
    if (state.editingId === expense.id) {
      tr.classList.add("is-editing");
    }

    const dateTd = document.createElement("td");
    dateTd.className = "expense-date";
    dateTd.textContent = expense.expense_date;

    const infoTd = document.createElement("td");
    const titleDiv = document.createElement("div");
    titleDiv.className = "expense-title";
    titleDiv.textContent = expense.title;
    infoTd.appendChild(titleDiv);
    if (expense.description) {
      const descDiv = document.createElement("div");
      descDiv.className = "expense-desc";
      descDiv.textContent = expense.description;
      infoTd.appendChild(descDiv);
    }

    const catTd = document.createElement("td");
    const catBadge = document.createElement("span");
    catBadge.className = `category-badge cat-${expense.category}`;
    catBadge.textContent = expense.category;
    catTd.appendChild(catBadge);

    const amtTd = document.createElement("td");
    amtTd.className = "col-amount";
    amtTd.textContent = formatINRFromPaise(expense.amount_paise);

    const actionsTd = document.createElement("td");
    actionsTd.className = "col-actions";

    const editBtn = document.createElement("button");
    editBtn.type = "button";
    editBtn.className = "btn-link edit";
    editBtn.textContent = "Edit";
    editBtn.addEventListener("click", () => startEditExpense(expense));

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "btn-link delete";
    deleteBtn.textContent = "Delete";
    deleteBtn.addEventListener("click", () => openDeleteModal(expense));

    actionsTd.appendChild(editBtn);
    actionsTd.appendChild(deleteBtn);

    tr.appendChild(dateTd);
    tr.appendChild(infoTd);
    tr.appendChild(catTd);
    tr.appendChild(amtTd);
    tr.appendChild(actionsTd);

    els.expensesTbody.appendChild(tr);
  }
}

function startEditExpense(expense) {
  clearFormErrors();
  state.editingId = expense.id;
  els.expenseIdInput.value = String(expense.id);
  els.titleInput.value = expense.title;
  els.amountInput.value = expense.amount_formatted;
  els.categoryInput.value = expense.category;
  els.dateInput.value = expense.expense_date;
  els.descriptionInput.value = expense.description || "";

  els.formHeading.textContent = "Edit Expense";
  els.editBadge.classList.remove("hidden");
  els.submitBtn.textContent = "Save Changes";
  els.cancelEditBtn.classList.remove("hidden");

  renderExpenses(state.expenses, state.summary);
  els.titleInput.focus();
  els.expenseForm.scrollIntoView({ behavior: "smooth", block: "nearest" });
}

function resetExpenseForm() {
  clearFormErrors();
  state.editingId = null;
  els.expenseIdInput.value = "";
  els.titleInput.value = "";
  els.amountInput.value = "";
  els.categoryInput.value = "Food";
  els.dateInput.value = todayISO();
  els.descriptionInput.value = "";

  els.formHeading.textContent = "Add Expense";
  els.editBadge.classList.add("hidden");
  els.submitBtn.textContent = "Add Expense";
  els.cancelEditBtn.classList.add("hidden");

  renderExpenses(state.expenses, state.summary);
}

function openDeleteModal(expense) {
  state.pendingDeleteExpense = expense;
  els.deleteModalMessage.textContent =
    `Are you sure you want to delete "${expense.title}" (${formatINRFromPaise(expense.amount_paise)}) on ${expense.expense_date}?`;
  els.deleteModal.classList.remove("hidden");
  els.confirmDeleteBtn.focus();
}

function closeDeleteModal() {
  state.pendingDeleteExpense = null;
  els.deleteModal.classList.add("hidden");
}

function escapeCsvCell(value) {
  const str = String(value ?? "");
  if (/[",\n\r]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`;
  }
  return str;
}

function exportVisibleExpensesCsv() {
  if (!state.expenses.length) {
    showToast("No expenses to export.");
    return;
  }

  const headers = ["ID", "Date", "Title", "Category", "Amount (INR)", "Description"];
  const rows = state.expenses.map((exp) => [
    exp.id,
    exp.expense_date,
    exp.title,
    exp.category,
    exp.amount_formatted,
    exp.description || "",
  ]);

  const csvLines = [headers, ...rows]
    .map((row) => row.map(escapeCsvCell).join(","))
    .join("\r\n");

  const blob = new Blob([csvLines], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `expenses-${todayISO()}.csv`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
  showToast(`Exported ${state.expenses.length} expenses to CSV.`);
}

async function handleExpenseSubmit(event) {
  event.preventDefault();
  if (!validateExpenseForm()) return;

  const payload = {
    title: els.titleInput.value.trim(),
    amount: els.amountInput.value.trim(),
    category: els.categoryInput.value,
    expense_date: els.dateInput.value.trim(),
    description: els.descriptionInput.value.trim(),
  };

  els.submitBtn.disabled = true;
  try {
    if (state.editingId !== null) {
      await apiRequest(`/api/expenses/${state.editingId}`, {
        method: "PUT",
        body: JSON.stringify(payload),
      });
      showToast("Expense updated.");
    } else {
      await apiRequest("/api/expenses", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      showToast("Expense added.");
    }
    resetExpenseForm();
    await refreshData();
  } catch (err) {
    applyServerFieldErrors(err);
  } finally {
    els.submitBtn.disabled = false;
  }
}

async function handleBudgetSubmit(event) {
  event.preventDefault();
  els.budgetError.textContent = "";
  els.budgetInput.classList.remove("input-invalid");

  const raw = els.budgetInput.value.trim();
  const amountErr = validateAmountString(raw);
  if (amountErr) {
    els.budgetInput.classList.add("input-invalid");
    els.budgetError.textContent = amountErr;
    return;
  }

  try {
    await apiRequest("/api/budget", {
      method: "PUT",
      body: JSON.stringify({ monthly_budget: raw }),
    });
    await refreshData();
    showToast("Monthly budget updated.");
  } catch (err) {
    els.budgetInput.classList.add("input-invalid");
    els.budgetError.textContent = extractApiErrorMessage(err);
  }
}

async function handleConfirmDelete() {
  if (!state.pendingDeleteExpense) return;
  const targetId = state.pendingDeleteExpense.id;
  els.confirmDeleteBtn.disabled = true;
  try {
    await apiRequest(`/api/expenses/${targetId}`, { method: "DELETE" });
    if (state.editingId === targetId) {
      resetExpenseForm();
    }
    closeDeleteModal();
    await refreshData();
    showToast("Expense deleted.");
  } catch (err) {
    closeDeleteModal();
    showToast(extractApiErrorMessage(err));
  } finally {
    els.confirmDeleteBtn.disabled = false;
  }
}

function resetFilters() {
  state.filters = {
    search: "",
    category: "All",
    start_date: "",
    end_date: "",
  };
  els.filterSearch.value = "";
  els.filterCategory.value = "All";
  els.filterStartDate.value = "";
  els.filterEndDate.value = "";
  refreshData().catch((err) => showToast(extractApiErrorMessage(err)));
}

function bindEvents() {
  els.expenseForm.addEventListener("submit", handleExpenseSubmit);
  els.cancelEditBtn.addEventListener("click", resetExpenseForm);
  els.budgetForm.addEventListener("submit", handleBudgetSubmit);
  els.exportCsvBtn.addEventListener("click", exportVisibleExpensesCsv);

  els.filterSearch.addEventListener("input", () => {
    state.filters.search = els.filterSearch.value;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(() => {
      refreshData().catch((err) => showToast(extractApiErrorMessage(err)));
    }, 180);
  });

  els.filterCategory.addEventListener("change", () => {
    state.filters.category = els.filterCategory.value;
    refreshData().catch((err) => showToast(extractApiErrorMessage(err)));
  });

  els.filterStartDate.addEventListener("change", () => {
    state.filters.start_date = els.filterStartDate.value;
    refreshData().catch((err) => showToast(extractApiErrorMessage(err)));
  });

  els.filterEndDate.addEventListener("change", () => {
    state.filters.end_date = els.filterEndDate.value;
    refreshData().catch((err) => showToast(extractApiErrorMessage(err)));
  });

  els.resetFiltersBtn.addEventListener("click", resetFilters);
  els.emptyResetBtn.addEventListener("click", resetFilters);

  els.cancelDeleteBtn.addEventListener("click", closeDeleteModal);
  els.confirmDeleteBtn.addEventListener("click", handleConfirmDelete);
  els.deleteModal.addEventListener("click", (event) => {
    if (event.target === els.deleteModal) {
      closeDeleteModal();
    }
  });
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !els.deleteModal.classList.contains("hidden")) {
      closeDeleteModal();
    }
  });
}

document.addEventListener("DOMContentLoaded", () => {
  els.dateInput.value = todayISO();
  bindEvents();
  refreshData().catch((err) => {
    showToast(extractApiErrorMessage(err));
  });
});
