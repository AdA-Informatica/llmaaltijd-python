from datetime import datetime

from pydantic import BaseModel, Field


""" Product information used by classifier. """
class ProductInput(BaseModel):
    barcode: str
    product_name: str = ""
    brands: str = ""
    categories: list[str] = Field(default_factory=list)
    ingredients_text: str = ""


""" Request sent to the category prediction endpoint. """
class PredictionRequest(BaseModel):
    product: ProductInput
    expected_category: str


""" Alternative category returned by the classifier. """
class AlternativePrediction(BaseModel):
    category: str
    confidence: float


""" Information about the classifier used for the predictions. """
class ModelMetadata(BaseModel):
    name: str
    version: str


""" Response returned by the category prediction endpoint. """
class PredictionResponse(BaseModel):
    predicted_category: str
    expected_category: str
    matches_expected: bool
    confidence: float
    alternatives: list[AlternativePrediction]
    model: ModelMetadata
    used_fields: list[str]
    estimated: bool = True
    predicted_at: datetime
