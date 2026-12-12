import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from shared.schemas.price import StockChangeResponse, StockEarningResponse


class StockBaseSchema(BaseModel):
    ticker: str
    name: str
    yf_ticker: str
    country: str = "USA"
    exchange: str | None = None
    currency: str = "USD"
    sector: str | None = None
    industry: str | None = None
    is_active: bool = True


class StockCreateRequest(StockBaseSchema):
    ticker: str = Field(min_length=1, max_length=10)
    name: str = Field(min_length=1, max_length=255)
    yf_ticker: str = Field(min_length=1, max_length=20)
    country: str = Field(default="USA", min_length=1, max_length=20)
    exchange: str | None = Field(default=None, max_length=50)
    currency: str = Field(default="USD", min_length=1, max_length=10)
    sector: str | None = Field(default=None, max_length=100)
    industry: str | None = Field(default=None, max_length=100)

    @field_validator(
        "ticker", "name", "yf_ticker", "country", "currency", mode="before"
    )
    @classmethod
    def _strip_required_str(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("exchange", "sector", "industry", mode="before")
    @classmethod
    def _strip_optional_str(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class StockResponse(StockBaseSchema):
    model_config = ConfigDict(from_attributes=True)

    id: int
    latest_price: Decimal | None = None
    latest_price_update_at: datetime.datetime | None = None
    created_at: datetime.datetime | None = None
    change: StockChangeResponse | None = None
    earning: StockEarningResponse | None = None
    sync_warning: str | None = None
