from fastapi import APIRouter, Depends, HTTPException, status
from typing import List, Optional
from datetime import datetime, timedelta

from app.core.databricks_store import DatabricksStore, get_store
from app.schemas.expense import ExpenseCreate, ExpenseResponse, ExpenseUpdate

router = APIRouter()

@router.post("/", response_model=ExpenseResponse, status_code=status.HTTP_201_CREATED)
def create_expense(expense_in: ExpenseCreate, store: DatabricksStore = Depends(get_store)):
    # Retries from the phone must be safe. The Android client sends a stable
    # transaction_id so a timeout cannot create a second copy.
    if expense_in.transaction_id:
        existing_by_id = store.get_by_transaction_id(expense_in.transaction_id)
        if existing_by_id:
            # A pending SMS can be posted first and finalized later. Refresh
            # the mutable fields while retaining the same server record.
            return store.save_expense({**existing_by_id, **expense_in.model_dump()})

    # Check duplicate
    if not expense_in.transaction_id:
        for existing in store.list_expenses(limit=1000):
            if (existing["amount"] == expense_in.amount and existing["merchant"].lower() == expense_in.merchant.strip().lower()
                    and abs((existing["transaction_date"].replace(tzinfo=None) - expense_in.transaction_date.replace(tzinfo=None)).total_seconds()) <= 300):
                return existing

    return store.save_expense(expense_in.model_dump())

@router.get("/", response_model=List[ExpenseResponse])
def get_expenses(
    skip: int = 0,
    limit: int = 100,
    category: Optional[str] = None,
    source: Optional[str] = None,
    store: DatabricksStore = Depends(get_store)
):
    return store.list_expenses(skip, limit, category, source)

@router.delete("/by-transaction/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense_by_transaction_id(transaction_id: str, store: DatabricksStore = Depends(get_store)):
    """Delete a phone-created expense using its stable client transaction ID."""
    expense = store.get_by_transaction_id(transaction_id)
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    store.delete_expense(expense)
    return None

@router.delete("/pending", status_code=status.HTTP_204_NO_CONTENT)
def delete_pending_expenses(store: DatabricksStore = Depends(get_store)):
    """Remove all unconfirmed drafts without touching confirmed expenses."""
    store.clear_pending()
    return None

@router.get("/{expense_id}", response_model=ExpenseResponse)
def get_expense(expense_id: str, store: DatabricksStore = Depends(get_store)):
    expense = store.get_expense(expense_id)
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    return expense

@router.put("/{expense_id}", response_model=ExpenseResponse)
def update_expense(expense_id: str, expense_in: ExpenseUpdate, store: DatabricksStore = Depends(get_store)):
    expense = store.get_expense(expense_id)
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")

    return store.save_expense({**expense, **expense_in.model_dump(exclude_unset=True)})

@router.delete("/{expense_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_expense(expense_id: str, store: DatabricksStore = Depends(get_store)):
    expense = store.get_expense(expense_id)
    if not expense:
        raise HTTPException(status_code=404, detail="Expense not found")
    store.delete_expense(expense)
    return None
