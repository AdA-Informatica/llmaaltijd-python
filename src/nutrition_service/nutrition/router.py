import requests
from fastapi import APIRouter, HTTPException, Query

from nutrition_service.nutrition.alternatives import find_alternatives
from nutrition_service.nutrition.config import (
    BARCODE_PATTERN,
    DEFAULT_ALTERNATIVES,
    MAX_ALTERNATIVES,
)
from nutrition_service.nutrition.nova_estimator import (
    NOVA_GROUP_FILTER,
    estimate_nova_group,
    estimate_nova_groups,
)
from nutrition_service.nutrition.nutrient_estimator import predict_missing_values
from nutrition_service.nutrition.open_food_facts import (
    get_by_barcode,
    get_category_names,
    get_serving,
    search_by_category,
)
from nutrition_service.nutrition.prep_score import calculate_prep_score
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
            search_term=product.product_name, nutriments=NOVA_GROUP_FILTER
        )["hits"]
    except requests.RequestException as error:
        print(f"Could not retrieve NOVA training data for {product.code}: {error}")
        return product

    return estimate_nova_group(product, [Product.model_validate(hit) for hit in hits])


def with_serving(product: Product) -> Product:
    """Add the serving size, which only the product API has.

    The serving size is extra information, so when Open Food Facts can't be
    reached the product is returned without it instead of failing.
    """
    try:
        serving = get_serving(product.code)
    except requests.RequestException as error:
        print(f"Could not retrieve the serving size of {product.code}: {error}")
        return product

    return product.model_copy(
        update=Product.model_validate({**serving, "code": product.code}).model_dump(
            include={"serving_size", "serving_quantity"}
        )
    )


def lookup_product(barcode: str) -> Product:
    """Find one product and estimate its missing nutrients and NOVA group.

    Raises a 404 for an unknown barcode and a 502 when Open Food Facts fails.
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
                search_term=product.product_name, nutriments=nutriments_str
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
    return with_nova_group(product)


# example: /barcode?barcode=1234567890123
@router.get("/barcode")
def barcode(barcode: str = Query(pattern=BARCODE_PATTERN)):
    """Return one product with its Prep-score, NOVA group and serving size.

    Missing nutrients and a missing NOVA group are estimated first.

    This is the only barcode lookup in the API; /products only offers search.
    """
    return with_prep_score(with_serving(lookup_product(barcode)))


def products_in_category(category: str) -> list[Product]:
    try:
        hits = search_by_category(category)["hits"]
    except requests.RequestException as error:
        raise HTTPException(
            status_code=502,
            detail=f"Could not retrieve alternatives from Open Food Facts: {error}",
        ) from error

    return [Product.model_validate(hit) for hit in hits if hit.get("code")]


def scored_products(products: list[Product]) -> list[tuple[Product, dict]]:
    """Estimate missing values once for the batch, then score every product."""
    if any(value is None for product in products for value in product.nutriments.values()):
        products = predict_missing_values(products)

    # After the nutrients: predict_missing_values resets estimated_fields.
    products = estimate_nova_groups(products)

    return [(product, calculate_prep_score(product)) for product in products]


def category_names(categories: list[str]) -> dict[str, str] | None:
    """Dutch names of the categories that exist in the taxonomy.

    None when the taxonomy can't be reached; the tags are then used as they are.
    """
    if not categories:
        return {}

    try:
        return get_category_names(categories)
    except requests.RequestException as error:
        print(f"Could not retrieve category names: {error}")
        return None


# example: /products/alternatives?barcode=8711399022680
@router.get("/products/alternatives")
def alternatives(
    barcode: str = Query(pattern=BARCODE_PATTERN),
    limit: int = Query(default=DEFAULT_ALTERNATIVES, ge=1, le=MAX_ALTERNATIVES),
):
    """Return comparable products from the same category with a clearly better Prep-score.

    See nutrition.alternatives for how "comparable" and "better" are decided.
    """
    product = lookup_product(barcode)
    original_score = calculate_prep_score(product)
    known_names = category_names(product.categories_tags)
    result = find_alternatives(
        product,
        original_score,
        products_in_category,
        scored_products,
        limit,
        known_categories=None if known_names is None else set(known_names),
    )
    names = known_names or {}

    for alternative in result["alternatives"]:
        category = alternative["comparison"]["category"]
        alternative["comparison"]["category_name"] = names.get(category)

    return {
        **result,
        "categories": [
            {"tag": category, "name": names.get(category)}
            for category in result["categories"]
        ],
        "product": {**product.model_dump(), "prep_score": original_score},
    }


# example: /search?search_terms=chocolate
@router.get("/search")
def search(search_terms: str = Query(min_length=1)):
    """Search Open Food Facts and estimate missing nutrients in the results."""
    try:
        search_results = [
            Product.model_validate(hit) for hit in search_food(search_terms)["hits"]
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
