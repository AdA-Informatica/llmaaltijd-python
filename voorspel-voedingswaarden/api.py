from fastapi import FastAPI, HTTPException, Query
from pydantic import ValidationError
import requests

from ml_predict import predict_missing_values
from Models.request_class import PredictionRequest
from search_food_api import search_off
from search_food_api import get_product_by_barcode

app = FastAPI()

#example: /barcode?barcode=1234567890123
@app.get("/barcode")
def barcode(barcode: str = Query(min_length=1)):
    try: 
        product = PredictionRequest.model_validate(get_product_by_barcode(barcode))
        return product
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not retrieve product from Open Food Facts: {error}",
        ) from error


# example: /search?search_terms=chocolate
@app.get("/search")
def predict(search_terms: str = Query(min_length=1)):
    """Search Open Food Facts and estimate missing nutrients in the results."""
    try:
        search_result = PredictionRequest.model_validate(search_off(search_terms))
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not retrieve products from Open Food Facts: {error}",
        ) from error

    return search_result.model_dump()