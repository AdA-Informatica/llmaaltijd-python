from fastapi import APIRouter, HTTPException
from .schemas import PredictionRequest, PredictionResponse
from .classifier import predict_products


router = APIRouter(prefix="/nova-prediction", tags=["Nova Prediction"])


@router.post("/v1/nova-predictions", response_model=PredictionResponse)
def predict_nova(request: PredictionRequest) -> PredictionResponse:
    try:
        predictions = predict_products(request.products)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return PredictionResponse(product_predictions=predictions)