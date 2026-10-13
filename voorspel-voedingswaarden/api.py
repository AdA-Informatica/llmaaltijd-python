from fastapi import FastAPI, HTTPException, Query
from pydantic import ValidationError
import requests

from ml_predict import predict_missing_values
from Models.product_class import Product
from prep_score_api import router as prep_score_router
from search_food_api import search as search_food
from search_food_api import get_by_barcode

app = FastAPI()
app.include_router(prep_score_router)

#example: /barcode?barcode=1234567890123
@app.get("/barcode")
def barcode(barcode: str = Query(min_length=1)):
    try: 
        product = Product.model_validate(get_by_barcode(barcode)["hits"][0])
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not retrieve product from Open Food Facts: {error}",
        ) from error

    if any(value is None for value in product.nutriments.values()):
        print(f"Estimating missing values for product: {product.product_name} (barcode: {product.code})")

        nutriments_str = (' '.join(f'nutriments.{nutriments}:*' for nutriments in product.nutriments.keys()))

        try:
            training_data = search_food(search_term=product.product_name, nutriments=nutriments_str)["hits"]
        except requests.RequestException as error:
            raise HTTPException(
                status_code=502,
                detail=f"Could not retrieve training data from Open Food Facts: {error}",
            ) from error

        product = predict_missing_values([product] + [Product.model_validate(hit) for hit in training_data])[0]

    return product.model_dump()


# example: /search?search_terms=chocolate
@app.get("/search")
def search(search_terms: str = Query(min_length=1)):
    """Search Open Food Facts and estimate missing nutrients in the results."""
    try:
        search_results = [Product.model_validate(hit) for hit in search_food(search_terms)["hits"]]
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not retrieve products from Open Food Facts: {error}",
        ) from error

    for product in search_results:
        if any(value is None for value in product.nutriments.values()):
            search_results = predict_missing_values(search_results)
            break  # Only need to predict once for the entire list of products

    return [result.model_dump() for result in search_results]