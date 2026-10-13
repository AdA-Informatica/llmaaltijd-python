from fastapi import FastAPI, HTTPException

from llmaaltijd_python.classifier import predict_products
from llmaaltijd_python.schemas import PredictionRequest, PredictionResponse


app = FastAPI(title="LLMaaltijd API", version="0.1.0")


@app.post("/v1/nova-predictions", response_model=PredictionResponse)
def predict_nova(request: PredictionRequest) -> PredictionResponse:
    try:
        predictions = predict_products(request.products)
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error)) from error

    return PredictionResponse(product_predictions=predictions)
