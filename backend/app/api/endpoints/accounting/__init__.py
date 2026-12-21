from fastapi import APIRouter

from app.api.endpoints.accounting import (
    accounts,
    analytics,
    categories,
    projections,
    recurring,
    transactions,
)

accounting_router = APIRouter()
accounting_router.include_router(
    accounts.router, prefix="/accounts", tags=["accounting-accounts"]
)
accounting_router.include_router(
    categories.router, prefix="/categories", tags=["accounting-categories"]
)
accounting_router.include_router(
    transactions.router, prefix="/transactions", tags=["accounting-transactions"]
)
accounting_router.include_router(
    analytics.router, prefix="/analytics", tags=["accounting-analytics"]
)
accounting_router.include_router(
    recurring.router, prefix="/recurring", tags=["accounting-recurring"]
)
accounting_router.include_router(
    projections.router, prefix="/projections", tags=["accounting-projections"]
)
