import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from shared.enums import AccountType, Currency, InterestPayoutCycle, PaymentStrategy


class AccountBaseSchema(BaseModel):
    name: str
    account_type: AccountType
    institution_name: str | None = None
    account_number_last4: str | None = None
    currency: Currency = Currency.USD
    safety_buffer: Decimal = Decimal("0.00")
    target_balance: Decimal | None = None
    warning_threshold: Decimal | None = None
    notes: str | None = None
    interest_payout_cycle: InterestPayoutCycle | None = None
    interest_payout_day: int | None = None


class AccountCreateRequest(AccountBaseSchema):
    name: str = Field(min_length=1, max_length=100)
    institution_name: str | None = Field(default=None, max_length=100)
    account_number_last4: str | None = Field(default=None, pattern=r"^\d{4}$")
    initial_balance: Decimal = Field(
        default=Decimal("0.00"), max_digits=12, decimal_places=2
    )
    safety_buffer: Decimal = Field(
        default=Decimal("0.00"),
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    target_balance: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    warning_threshold: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    notes: str | None = Field(default=None, max_length=500)
    interest_payout_day: int | None = Field(default=None, ge=1, le=31)
    initial_interest_rate_pct: Decimal | None = Field(
        default=None,
        ge=Decimal("0.000"),
        max_digits=6,
        decimal_places=3,
    )

    @field_validator("name", mode="before")
    @classmethod
    def _strip_required_str(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("institution_name", "account_number_last4", "notes", mode="before")
    @classmethod
    def _strip_optional_str(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class AccountUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    institution_name: str | None = Field(default=None, max_length=100)
    account_number_last4: str | None = Field(default=None, pattern=r"^\d{4}$")
    initial_balance: Decimal | None = Field(
        default=None, max_digits=12, decimal_places=2
    )
    safety_buffer: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    target_balance: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    warning_threshold: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )
    notes: str | None = Field(default=None, max_length=500)
    interest_payout_cycle: InterestPayoutCycle | None = None
    interest_payout_day: int | None = Field(default=None, ge=1, le=31)
    is_active: bool | None = None

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("institution_name", "account_number_last4", "notes", mode="before")
    @classmethod
    def _strip_optional_str(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CreditCardProfileUpsertRequest(BaseModel):
    payment_account_id: int | None = None
    statement_close_day: int = Field(ge=1, le=31)
    payment_due_day: int = Field(ge=1, le=31)
    credit_limit: Decimal | None = Field(
        default=None, ge=Decimal("0.00"), max_digits=12, decimal_places=2
    )
    apr_percentage: Decimal | None = Field(
        default=None, ge=Decimal("0.00"), max_digits=5, decimal_places=2
    )
    payment_strategy: PaymentStrategy = PaymentStrategy.FULL_STATEMENT_BALANCE
    fixed_payment_amount: Decimal | None = Field(
        default=None, ge=Decimal("0.01"), max_digits=12, decimal_places=2
    )
    min_payment_pct: Decimal = Field(
        default=Decimal("2.00"),
        ge=Decimal("0.00"),
        max_digits=5,
        decimal_places=2,
    )
    min_payment_floor: Decimal = Field(
        default=Decimal("25.00"),
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )

    @model_validator(mode="after")
    def _validate_strategy(self) -> "CreditCardProfileUpsertRequest":
        if (
            self.payment_strategy == PaymentStrategy.FIXED_AMOUNT
            and self.fixed_payment_amount is None
        ):
            raise ValueError(
                "fixed_payment_amount is required when payment_strategy is 'fixed_amount'"
            )
        return self


class CreditCardProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    payment_account_id: int | None = None
    statement_close_day: int
    payment_due_day: int
    credit_limit: Decimal | None = None
    apr_percentage: Decimal | None = None
    payment_strategy: PaymentStrategy
    fixed_payment_amount: Decimal | None = None
    min_payment_pct: Decimal
    min_payment_floor: Decimal


class AccountInterestRateCreateRequest(BaseModel):
    effective_date: datetime.date
    annual_rate_pct: Decimal = Field(
        ge=Decimal("0.000"), max_digits=6, decimal_places=3
    )
    notes: str | None = Field(default=None, max_length=250)

    @field_validator("notes", mode="before")
    @classmethod
    def _strip_optional_str(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class AccountInterestRateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    account_id: int
    effective_date: datetime.date
    annual_rate_pct: Decimal
    notes: str | None = None
    created_at: datetime.datetime


class AccountResponse(AccountBaseSchema):
    model_config = ConfigDict(from_attributes=True)

    id: int
    initial_balance: Decimal
    current_balance: Decimal
    available_balance: Decimal | None = None
    is_active: bool
    created_at: datetime.datetime
    credit_card_profile: CreditCardProfileResponse | None = None
    current_interest_rate_pct: Decimal | None = None
    next_interest_payout_date: datetime.date | None = None
    interest_due_date: datetime.date | None = None
    projected_next_interest: Decimal | None = None
    projected_annual_interest: Decimal | None = None
