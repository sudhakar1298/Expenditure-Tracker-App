from fastapi import APIRouter, Depends
from typing import List
from datetime import datetime, timedelta

from app.core.databricks_store import DatabricksStore, get_store
from app.schemas.analytics import AnalyticsSummary, CategorySummary

router = APIRouter()

@router.get("/summary", response_model=AnalyticsSummary)
def get_analytics_summary(days: int = 30, store: DatabricksStore = Depends(get_store)):
    start_date = datetime.utcnow() - timedelta(days=days)

    total, count, categories = store.analytics(start_date)
    category_breakdown = [CategorySummary(**category) for category in categories]

    return AnalyticsSummary(
        total_spent=float(total),
        transaction_count=int(count),
        category_breakdown=category_breakdown,
        period=f"Last {days} days"
    )
