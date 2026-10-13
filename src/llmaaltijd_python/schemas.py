from datetime import datetime

from pydantic import BaseModel


""" Product information used by classifier. """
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


""" Information about the classifier used for the predictions. """
class ModelMetadata(BaseModel):
    name: str
    version: str


""" Response returned by the nova score prediction endpoint. """
class ProductPrediction(BaseModel):
    product: ProductInput
    confidence: float = 0
    used_fields: list[str] = []
    estimated: bool = False
    predicted_at: datetime = None

""" Response returned by the category prediction endpoint. """
class PredictionResponse(BaseModel):
    product_predictions: list[ProductPrediction]