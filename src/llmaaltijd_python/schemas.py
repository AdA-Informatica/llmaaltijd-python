from datetime import datetime

from pydantic import BaseModel, Field


""" Product information used by classifier. """
class ProductInput(BaseModel):
    barcode: str
    product_name: str = ""
    brands: str = ""
    categories: list[str] = Field(default_factory=list)
    ingredients_text: str = ""
    nova_groups: int | None = None


""" Test input used by classifier. """
class TestInput(BaseModel):
    product_name: str = ""
    brands: str = ""
    categories: list[str] = Field(default_factory=list)
    ingredients_text: str = ""
    nova_groups: int


""" Request sent to the nova score prediction endpoint. """
class PredictionRequest(BaseModel):
    products: list[ProductInput]
    test_data: list[TestInput]


""" Information about the classifier used for the predictions. """
class ModelMetadata(BaseModel):
    name: str
    version: str


""" Response returned by the nova score prediction endpoint. """
class ProductPrediction(BaseModel):
    product: ProductInput
    confidence: float
    used_fields: list[str]
    estimated: bool = False
    predicted_at: datetime

""" Response returned by the category prediction endpoint. """
class PredictionResponse(BaseModel):
    product_predictions: list[ProductPrediction]