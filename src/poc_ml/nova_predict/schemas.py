from datetime import datetime

from pydantic import BaseModel, Field


""" Product information used by nova classifier. """
class ProductInput(BaseModel):
    barcode: str
    product_name: str = ""
    brands: str = ""
    categories: str = ""
    ingredients_text: str = ""
    nova_groups: int | None = None


""" Request sent to the nova score prediction endpoint. """
class PredictionRequest(BaseModel):
    products: list[ProductInput]


""" Response returned by the nova score prediction endpoint. """
class ProductPrediction(BaseModel):
    product: ProductInput
    confidence: float = 0
    used_fields: list[str] = []
    estimated: bool = False
    predicted_at: datetime | None = None

""" Response returned by the nova prediction endpoint. """
class PredictionResponse(BaseModel):
    product_predictions: list[ProductPrediction]
