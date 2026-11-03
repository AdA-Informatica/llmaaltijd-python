from datetime import datetime

from pydantic import BaseModel, Field


class ProductInput(BaseModel):
    """Product information used by classifier."""

    barcode: str
    product_name: str = ""
    product_name_nl: str = ""
    brands: str = ""
    categories: list[str] = Field(default_factory=list)
    ingredients_text: str = ""


class PredictionRequest(BaseModel):
    """Request sent to the category prediction endpoint."""

    product: ProductInput
    expected_category: str


class AlternativePrediction(BaseModel):
    """Alternative category returned by the classifier."""

    category: str
    confidence: float


class ModelMetadata(BaseModel):
    """Information about the classifier used for the predictions."""

    name: str
    version: str


class PredictionResponse(BaseModel):
    """Response returned by the category prediction endpoint."""

    predicted_category: str
    expected_category: str
    matches_expected: bool
    confidence: float
    alternatives: list[AlternativePrediction]
    model: ModelMetadata
    used_fields: list[str]
    estimated: bool = True
    predicted_at: datetime


class NovaProductInput(BaseModel):
    """Product information used by nova classifier."""

    barcode: str
    product_name: str = ""
    product_name_nl: str = ""
    brands: str = ""
    categories: str = ""
    ingredients_text: str = ""
    nova_groups: int | None = None


class NovaPredictionRequest(BaseModel):
    """Request sent to the nova score prediction endpoint."""

    products: list[NovaProductInput]


class NovaProductPrediction(BaseModel):
    """Response returned by the nova score prediction endpoint."""

    product: NovaProductInput
    confidence: float = 0
    used_fields: list[str] = []
    estimated: bool = False
    predicted_at: datetime | None = None


class NovaPredictionResponse(BaseModel):
    """Response returned by the nova prediction endpoint."""

    product_predictions: list[NovaProductPrediction]
