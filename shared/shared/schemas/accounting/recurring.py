import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from shared.enums import (
    Currency,
    RecurrenceFrequency,
    TransactionStatus,
    TransactionType,
)


class RecurringBaseSchema(BaseModel):
    account_id: int
    destination_account_id: int | None = None
    category_id: int | None = None
    name: str
    expected_amount: Decimal
    transaction_type: TransactionType = TransactionType.EXPENSE
    frequency: RecurrenceFrequency = RecurrenceFrequency.MONTHLY
    start_date: datetime.date
    end_date: datetime.date | None = None
    day_of_month: int | None = None
    day_of_week: int | None = None
    is_subscription: bool = False
    auto_post: bool = False


class RecurringCreateRequest(RecurringBaseSchema):
    name: str = Field(min_length=1, max_length=150)
    expected_amount: Decimal = Field(
        ge=Decimal("0.01"), max_digits=12, decimal_places=2
    )
    next_due_date: datetime.date | None = None
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    day_of_week: int | None = Field(default=None, ge=0, le=6)

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @model_validator(mode="after")
    def _validate_rule(self) -> "RecurringCreateRequest":
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be before start_date")
        if self.transaction_type == TransactionType.TRANSFER:
            if self.destination_account_id is None:
                raise ValueError(
                    "destination_account_id is required for transfer recurring rules"
                )
            if self.destination_account_id == self.account_id:
                raise ValueError(
                    "destination_account_id must differ from account_id for transfers"
                )
            if self.category_id is not None:
                raise ValueError("category_id must be null for transfer rules")
        elif self.destination_account_id is not None:
            raise ValueError(
                "destination_account_id is only allowed for transfer rules"
            )
        return self


class RecurringUpdateRequest(BaseModel):
    account_id: int | None = None
    destination_account_id: int | None = None
    category_id: int | None = None
    name: str | None = Field(default=None, min_length=1, max_length=150)
    expected_amount: Decimal | None = Field(
        default=None, ge=Decimal("0.01"), max_digits=12, decimal_places=2
    )
    transaction_type: TransactionType | None = None
    frequency: RecurrenceFrequency | None = None
    start_date: datetime.date | None = None
    end_date: datetime.date | None = None
    next_due_date: datetime.date | None = None
    day_of_month: int | None = Field(default=None, ge=1, le=31)
    day_of_week: int | None = Field(default=None, ge=0, le=6)
    is_subscription: bool | None = None
    auto_post: bool | None = None
    is_active: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class RecurringResponse(RecurringBaseSchema):
    model_config = ConfigDict(from_attributes=True)

    id: int
    next_due_date: datetime.date
    is_active: bool
    currency: Currency
    monthly_equivalent_cost: Decimal
    annual_cost: Decimal


class RecurringPostNowRequest(BaseModel):
    amount_override: Decimal | None = Field(
        default=None, ge=Decimal("0.01"), max_digits=12, decimal_places=2
    )
    transaction_date: datetime.date | None = None
    scheduled_date: datetime.date | None = None
    status: TransactionStatus = TransactionStatus.CLEARED
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("notes", mode="before")
    @classmethod
    def _strip_notes(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class RecurringSyncSummary(BaseModel):
    as_of_date: datetime.date
    posted_count: int
    skipped_count: int
    created_transaction_ids: list[uuid.UUID]


class UpcomingOccurrence(BaseModel):
    recurring_rule_id: int
    name: str
    account_id: int
    account_name: str
    currency: Currency
    category_id: int | None
    transaction_type: TransactionType
    frequency: RecurrenceFrequency
    expected_amount: Decimal
    scheduled_date: datetime.date
    days_until_due: int
    is_subscription: bool
    auto_post: bool
    is_renewal_alert: bool
