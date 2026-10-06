from typing import Any
from pydantic import BaseModel

class Product(BaseModel):
    id: str
    product_name: str
    categories_tags_en: list[str]
    nutriments: dict[str, Any]