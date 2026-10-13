from fastapi import APIRouter, HTTPException, Path, Query
import requests

from ml_predict import predict_missing_values
from Models.product_class import Product
from prep_score import calculate_prep_score
from prep_score_config import BARCODE_PATTERN, MIN_SEARCH_LENGTH, SEARCH_RESULT_LIMIT
from search_food_api import get_by_barcode
from search_food_api import search as search_food

router = APIRouter(prefix="/products")


def has_missing_values(product: Product) -> bool:
    return any(value is None for value in product.nutriments.values())


def with_prep_score(product: Product) -> dict:
    return {**product.model_dump(), "prep_score": calculate_prep_score(product)}


def sort_key(result: dict) -> tuple[bool, int]:
    """Products with a score first, highest score on top."""
    total = result["prep_score"]["total"]
    return total is None, -(total or 0)


# example: /products/search?q=chocolate
@router.get("/search")
def search_products(q: str = Query(min_length=MIN_SEARCH_LENGTH)):
    """Search products and return at most SEARCH_RESULT_LIMIT results, sorted by Prep-score.

    Missing values are estimated once for the whole batch (same as /search),
    only the first SEARCH_RESULT_LIMIT products get a Prep-score.
    """
    try:
        products = [Product.model_validate(hit) for hit in search_food(q)["hits"]]
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not retrieve products from Open Food Facts: {error}",
        ) from error

    if any(has_missing_values(product) for product in products):
        products = predict_missing_values(products)

    results = [with_prep_score(product) for product in products[:SEARCH_RESULT_LIMIT]]
    return sorted(results, key=sort_key)


# example: /products/3017624010701
@router.get("/{barcode}")
def product_by_barcode(barcode: str = Path(pattern=BARCODE_PATTERN)):
    """Return one product with its Prep-score. Missing values are estimated like /barcode."""
    try:
        hits = get_by_barcode(barcode)["hits"]
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not retrieve product from Open Food Facts: {error}",
        ) from error

    if not hits:
        raise HTTPException(status_code=404, detail=f"Product {barcode} not found")

    product = Product.model_validate(hits[0])

    if has_missing_values(product):
        nutriments_str = " ".join(f"nutriments.{nutriment}:*" for nutriment in product.nutriments.keys())

        try:
            training_data = search_food(search_term=product.product_name, nutriments=nutriments_str)["hits"]
        except requests.RequestException as error:
            raise HTTPException(
                status_code=502,
                detail=f"Could not retrieve training data from Open Food Facts: {error}",
            ) from error

        product = predict_missing_values([product] + [Product.model_validate(hit) for hit in training_data])[0]

    return with_prep_score(product)
