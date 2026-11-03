import requests
from fastapi import APIRouter, HTTPException, Query

from nutrition_service.nutrition.config import MIN_SEARCH_LENGTH, SEARCH_RESULT_LIMIT
from nutrition_service.nutrition.nova_estimator import estimate_nova_groups
from nutrition_service.nutrition.nutrient_estimator import predict_missing_values
from nutrition_service.nutrition.open_food_facts import search as search_food
from nutrition_service.nutrition.prep_score import calculate_prep_score
from nutrition_service.nutrition.schemas import Product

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

    Missing NOVA groups are estimated too, learning from the products in the
    batch that have one, like /barcode does. Without this a product with an
    unknown NOVA group would skip that penalty and score up to 30 points
    higher here than on its own product page.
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

    # After the nutrients: predict_missing_values resets estimated_fields.
    products = estimate_nova_groups(products)

    results = [with_prep_score(product) for product in products[:SEARCH_RESULT_LIMIT]]
    return sorted(results, key=sort_key)
