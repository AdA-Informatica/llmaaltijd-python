from fastapi import FastAPI, HTTPException, Query
from pydantic import ValidationError
import requests

from ml_predict import predict_missing_values
from Models.product_class import Product
from search_food_api import search as search_food
from search_food_api import get_by_barcode

app = FastAPI()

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

        # print(nutriments_str)

        training_data = search_food(search_term=product.product_name, nutriments=nutriments_str)["hits"]

        print(training_data)

        # predict_missing_values([product])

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
            predict_missing_values(search_results)

    return [result.model_dump() for result in search_results]