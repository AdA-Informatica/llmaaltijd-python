from typing import Any

from pydantic import BaseModel, Field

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
    categories_tags: list[str] = Field(default_factory=list)
    nutriments: dict[str, Any] = Field(default_factory=dict)
    nova_group: int | None = Field(default=None)
    estimated_fields: list[str] = Field(default_factory=list)

    def __init__(self, **data: Any):
        super().__init__(**data)
        # Ensure all expected nutriments are present in the dictionary
        for key in NUTRIENT_DEFAULTS:
            if key not in self.nutriments:
                self.nutriments.setdefault(key, None)
