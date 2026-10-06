from typing import Any

from pydantic import BaseModel, Field


class Product(BaseModel):
    code: str
    product_name: str
    categories_tags: list[str] = Field(default_factory=list)
    nutriments: dict[str, Any] = Field(default_factory=dict)
    estimated_fields: list[str] = Field(default_factory=list)
