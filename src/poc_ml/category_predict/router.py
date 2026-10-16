from datetime import datetime, timezone
from functools import lru_cache
from typing import Annotated

from fastapi import APIRouter
from fastapi.params import Depends

from .classifier import ProductCategoryClassifier
from .schemas import (
    AlternativePrediction,
    ModelMetadata,
    PredictionRequest,
    PredictionResponse,
)

router = APIRouter(prefix="/category-prediction", tags=["Category Prediction"])

@lru_cache
def get_classifier() -> ProductCategoryClassifier:
    return ProductCategoryClassifier()


Classifier = Annotated[ProductCategoryClassifier, Depends(get_classifier)]


@router.get("/health")
def health(model: Classifier) -> dict[str, str]:

    return {
        "status": "ok",
        "model": model.name,
        "version": model.version
    }



@router.post("/v1/category-predictions", response_model=PredictionResponse)
def predict_category(request: PredictionRequest) -> PredictionResponse:
    model = get_classifier()
    prediction = model.predict(request.product, request.expected_category)

    return PredictionResponse(
        predicted_category=prediction.category,
        expected_category=request.expected_category,
        matches_expected=prediction.category == request.expected_category,
        confidence=prediction.confidence,
        alternatives=[
            AlternativePrediction(category=category, confidence=confidence)
            for category, confidence in prediction.alternatives
        ],

        model=ModelMetadata(name=model.name, version=model.version),
        used_fields=prediction.used_fields,
        predicted_at=datetime.now(timezone.utc),
    )
