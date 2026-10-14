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


""" Product information used by nova classifier. """
class NovaProductInput(BaseModel):
    barcode: str
    product_name: str = ""
    brands: str = ""
    categories: str = ""
    ingredients_text: str = ""
    nova_groups: int | None = None


""" Request sent to the nova score prediction endpoint. """
class NovaPredictionRequest(BaseModel):
    products: list[NovaProductInput]


""" Response returned by the nova score prediction endpoint. """
class NovaProductPrediction(BaseModel):
    product: NovaProductInput
    confidence: float = 0
    used_fields: list[str] = []
    estimated: bool = False
    predicted_at: datetime | None = None

""" Response returned by the nova prediction endpoint. """
class NovaPredictionResponse(BaseModel):
    product_predictions: list[NovaProductPrediction]
