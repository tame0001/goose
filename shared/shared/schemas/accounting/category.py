from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from shared.enums import CategoryType


class CategoryBaseSchema(BaseModel):
    name: str
    parent_id: int | None = None
    category_type: CategoryType = CategoryType.EXPENSE
    icon: str | None = None
    monthly_budget: Decimal | None = None


class CategoryCreateRequest(CategoryBaseSchema):
    name: str = Field(min_length=1, max_length=100)
    icon: str | None = Field(default=None, max_length=50)
    monthly_budget: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )

    @field_validator("name", mode="before")
    @classmethod
    def _strip_required_str(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("icon", mode="before")
    @classmethod
    def _strip_optional_str(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CategoryUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    parent_id: int | None = None
    icon: str | None = Field(default=None, max_length=50)
    monthly_budget: Decimal | None = Field(
        default=None,
        ge=Decimal("0.00"),
        max_digits=12,
        decimal_places=2,
    )

    @field_validator("name", mode="before")
    @classmethod
    def _strip_name(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value

    @field_validator("icon", mode="before")
    @classmethod
    def _strip_optional_str(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value


class CategoryResponse(CategoryBaseSchema):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_system: bool
    children: list["CategoryResponse"] = Field(default_factory=list)


CategoryResponse.model_rebuild()
