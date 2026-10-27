from datetime import datetime, timezone
from functools import lru_cache
from typing import Annotated

from fastapi import FastAPI, HTTPException
from fastapi.params import Depends

from nutrition_service.category_classifier import ProductCategoryClassifier
from nutrition_service.nova_classifier import predict_products as nova_predict_products
from nutrition_service.nutrition.router import router as nutrition_router
from nutrition_service.prediction_schemas import (
    AlternativePrediction,
    ModelMetadata,
    NovaPredictionRequest,
    NovaPredictionResponse,
    PredictionRequest,
    PredictionResponse,
)

app = FastAPI(title="Nutrition Service", version="0.1.0")
app.include_router(nutrition_router)


@lru_cache
def get_classifier() -> ProductCategoryClassifier:
    return ProductCategoryClassifier()


Classifier = Annotated[ProductCategoryClassifier, Depends(get_classifier)]


@app.get("/health")
def health(model: Classifier) -> dict[str, str]:

    return {"status": "ok", "model": model.name, "version": model.version}


@app.post("/v1/category-predictions", response_model=PredictionResponse)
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


@app.post("/v1/nova-predictions", response_model=NovaPredictionResponse)
def predict_nova(request: NovaPredictionRequest) -> NovaPredictionResponse:
    try:
        predictions = nova_predict_products(request.products)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return NovaPredictionResponse(product_predictions=predictions)
