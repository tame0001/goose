from enum import Enum, StrEnum


class Currency(str, Enum):
    USD = "USD"
    THB = "THB"
    EUR = "EUR"


class AccountType(StrEnum):
    CHECKING = "checking"
    SAVINGS = "savings"
    CREDIT_CARD = "credit_card"
    CASH = "cash"
    INVESTMENT_CASH = "investment_cash"
    LOAN = "loan"


class PaymentStrategy(StrEnum):
    FULL_STATEMENT_BALANCE = "full_statement"
    MINIMUM_PAYMENT = "minimum_payment"
    FIXED_AMOUNT = "fixed_amount"


class CategoryType(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"


class TransactionType(StrEnum):
    EXPENSE = "expense"
    INCOME = "income"
    TRANSFER = "transfer"


class TransactionStatus(StrEnum):
    PENDING = "pending"
    CLEARED = "cleared"
    RECONCILED = "reconciled"


class RecurrenceFrequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    BI_WEEKLY = "bi_weekly"
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMI_ANNUALLY = "semi_annually"
    ANNUALLY = "annually"


class InterestPayoutCycle(StrEnum):
    MONTHLY = "monthly"
    QUARTERLY = "quarterly"
    SEMI_ANNUALLY = "semi_annually"
    ANNUALLY = "annually"


class BudgetAlertLevel(StrEnum):
    OK = "ok"
    WARNING = "warning"
    HIGH = "high"
    EXCEEDED = "exceeded"


__all__ = [
    "AccountType",
    "BudgetAlertLevel",
    "CategoryType",
    "Currency",
    "InterestPayoutCycle",
    "PaymentStrategy",
    "RecurrenceFrequency",
    "TransactionStatus",
    "TransactionType",
]
