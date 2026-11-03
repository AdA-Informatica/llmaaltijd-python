from typing import Any

from pydantic import BaseModel, Field, field_validator

NUTRIENT_DEFAULTS = {
    "carbohydrates_100g": None,
    "energy-kcal_100g": None,
    "fat_100g": None,
    "fiber_100g": None,
    "proteins_100g": None,
    "salt_100g": None,
    "saturated-fat_100g": None,
    "sodium_100g": None,
    "sugars_100g": None,
}


class Product(BaseModel):
    code: str = Field(default="")
    product_name: str = Field(default="")
    product_name_nl: str = Field(default="")
    brands: list[str] = Field(default_factory=list)
    categories_tags: list[str] = Field(default_factory=list)
    nutriments: dict[str, Any] = Field(default_factory=dict)
    nova_group: int | None = Field(default=None)
    estimated_fields: list[str] = Field(default_factory=list)
    serving_size: str = Field(default="")
    serving_quantity: float | None = Field(default=None)

    @field_validator("brands", mode="before")
    @classmethod
    def split_brands(cls, value: Any) -> list[str]:
        """The search index sends a list, the product API a comma-separated string."""
        if isinstance(value, str):
            return [brand.strip() for brand in value.split(",") if brand.strip()]
        return value or []

    @field_validator("serving_quantity", mode="before")
    @classmethod
    def ignore_invalid_serving(cls, value: Any) -> float | None:
        """Crowdsourced serving sizes can be empty or text; those count as unknown."""
        try:
            quantity = float(value)
        except (TypeError, ValueError):
            return None
        return quantity if quantity > 0 else None

    def __init__(self, **data: Any):
        super().__init__(**data)
        # Ensure all expected nutriments are present in the dictionary
        for key in NUTRIENT_DEFAULTS:
            if key not in self.nutriments:
                self.nutriments.setdefault(key, None)
