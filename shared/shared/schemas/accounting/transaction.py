import datetime
from decimal import Decimal
import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from shared.enums import TransactionStatus, TransactionType


class TransactionBaseSchema(BaseModel):
    account_id: int
    destination_account_id: int | None = None
    category_id: int | None = None
    transaction_date: datetime.date
    amount: Decimal
    transaction_type: TransactionType
    status: TransactionStatus = TransactionStatus.CLEARED
    payee: str
    notes: str | None = None


class TransactionCreateRequest(TransactionBaseSchema):
    amount: Decimal = Field(ge=Decimal("0.01"), max_digits=12, decimal_places=2)
    payee: str = Field(min_length=1, max_length=150)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("payee", mode="before")
    @classmethod
    def _strip_required_str(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _strip_optional_str(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @model_validator(mode="after")
    def _validate_transfer_fields(self) -> "TransactionCreateRequest":
        if self.transaction_type == TransactionType.TRANSFER:
            if self.destination_account_id is None:
                raise ValueError(
                    "destination_account_id is required for transfer transactions"
                )
            if self.destination_account_id == self.account_id:
                raise ValueError(
                    "destination_account_id must differ from account_id for transfers"
                )
            if self.category_id is not None:
                raise ValueError("category_id must be null for transfer transactions")
        elif self.destination_account_id is not None:
            raise ValueError(
                "destination_account_id is only allowed for transfer transactions"
            )
        return self


class TransactionUpdateRequest(BaseModel):
    account_id: int | None = None
    destination_account_id: int | None = None
    category_id: int | None = None
    transaction_date: datetime.date | None = None
    amount: Decimal | None = Field(
        default=None, ge=Decimal("0.01"), max_digits=12, decimal_places=2
    )
    transaction_type: TransactionType | None = None
    status: TransactionStatus | None = None
    payee: str | None = Field(default=None, min_length=1, max_length=150)
    notes: str | None = Field(default=None, max_length=500)

    @field_validator("payee", mode="before")
    @classmethod
    def _strip_payee(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("notes", mode="before")
    @classmethod
    def _strip_optional_str(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class TransactionResponse(TransactionBaseSchema):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    recurring_rule_id: int | None = None
    scheduled_date: datetime.date | None = None
    created_at: datetime.datetime
