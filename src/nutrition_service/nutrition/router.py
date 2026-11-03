import requests
from fastapi import APIRouter, HTTPException, Query

from nutrition_service.nutrition.config import BARCODE_PATTERN
from nutrition_service.nutrition.nova_estimator import (
    NOVA_GROUP_FILTER,
    estimate_nova_group,
)
from nutrition_service.nutrition.nutrient_estimator import predict_missing_values
from nutrition_service.nutrition.open_food_facts import get_by_barcode
from nutrition_service.nutrition.open_food_facts import search as search_food
from nutrition_service.nutrition.schemas import Product
from nutrition_service.nutrition.search_router import router as prep_score_router
from nutrition_service.nutrition.search_router import with_prep_score

router = APIRouter()
router.include_router(prep_score_router)


def with_nova_group(product: Product) -> Product:
    """Estimate a missing NOVA group from similar products that have one.

    The NOVA group is extra information, so when Open Food Facts can't be
    reached the product is returned without it instead of failing.
    """
    if product.nova_group is not None or not product.product_name:
        return product

    try:
        hits = search_food(
            search_terms=product.product_name, nutriments=NOVA_GROUP_FILTER
        )["hits"]
    except requests.RequestException as error:
        print(f"Could not retrieve NOVA training data for {product.code}: {error}")
        return product

    return estimate_nova_group(product, [Product.model_validate(hit) for hit in hits])


# example: /barcode?barcode=1234567890123
@router.get("/barcode")
def barcode(barcode: str = Query(pattern=BARCODE_PATTERN)):
    """Return one product with its Prep-score and NOVA group.

    Missing nutrients and a missing NOVA group are estimated first.

    This is the only barcode lookup in the API; /products only offers search.
    """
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

    if any(value is None for value in product.nutriments.values()):
        print(
            f"Estimating missing values for product: {product.product_name} (barcode: {product.code})"
        )

        nutriments_str = " ".join(
            f"nutriments.{nutriments}:*" for nutriments in product.nutriments.keys()
        )

        try:
            training_data = search_food(
                search_terms=product.product_name, nutriments=nutriments_str
            )["hits"]
        except requests.RequestException as error:
            raise HTTPException(
                status_code=502,
                detail=f"Could not retrieve training data from Open Food Facts: {error}",
            ) from error

        product = predict_missing_values(
            [product] + [Product.model_validate(hit) for hit in training_data]
        )[0]

    # After the nutrients: predict_missing_values resets estimated_fields.
    product = with_nova_group(product)

    return with_prep_score(product)


# example: /search?search_terms=chocolate
@router.get("/search")
def search(search_terms: str = Query(min_length=1), category: str = Query(default="")):
    """Search Open Food Facts and estimate missing nutrients in the results."""
    try:
        search_results = [
            Product.model_validate(hit) for hit in search_food(search_terms=search_terms, category=category)["hits"]
        ]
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
