from fastapi import APIRouter
from app.api.endpoints import stocks
from app.api.endpoints.accounting import accounting_router

api_router = APIRouter()
api_router.include_router(stocks.router, prefix="/stocks", tags=["stocks"])
api_router.include_router(accounting_router, prefix="/accounting")
