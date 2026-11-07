"""HTTP API of the nutrition service, the app's only source of product data.

The app never talks to Open Food Facts or a model directly; it calls these
endpoints, which return cleaned products with estimates (marked in
`estimated_fields`), explained NOVA estimates and the Prep-score.
"""

from functools import lru_cache
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from nutrition_service.catalog import Catalog
from nutrition_service.config import (
    BARCODE_PATTERN,
    DEFAULT_ALTERNATIVES,
    MAX_ALTERNATIVES,
    MIN_SEARCH_LENGTH,
)
from nutrition_service.models import (
    AlternativesResponse,
    EvaluationResponse,
    RecommendationRequest,
    RecommendationsResponse,
    ScoredProduct,
)
from nutrition_service.open_food_facts import OpenFoodFacts, OpenFoodFactsError

app = FastAPI(
    title="LLMaaltijd nutrition service",
    description="Dutch Open Food Facts products, cleaned, completed with machine learning and scored.",
)

Barcode = Annotated[str, Query(pattern=BARCODE_PATTERN, description="EAN-8 up to GTIN-14")]


@lru_cache
def get_catalog() -> Catalog:
    return Catalog(OpenFoodFacts())


CatalogDependency = Annotated[Catalog, Depends(get_catalog)]


@app.exception_handler(OpenFoodFactsError)
def open_food_facts_unavailable(request: Request, error: OpenFoodFactsError) -> JSONResponse:
    return JSONResponse(status_code=502, content={"detail": str(error)})


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/barcode", response_model=ScoredProduct)
def barcode(barcode: Barcode, catalog: CatalogDependency) -> ScoredProduct:
    """One product with estimated values, NOVA group (with reasons), serving size and Prep-score."""
    product = catalog.product(barcode)
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product {barcode} not found")
    return product


@app.get("/products/search", response_model=list[ScoredProduct])
def search_products(
    catalog: CatalogDependency,
    q: Annotated[str, Query(min_length=MIN_SEARCH_LENGTH, max_length=100)],
    category: Annotated[
        str, Query(max_length=100, pattern=r"^([a-z]{2}:)?[a-z0-9-]*$", description="Category tag, e.g. plain-yogurts")
    ] = "",
) -> list[ScoredProduct]:
    """Dutch products matching the search, best Prep-score first, optionally within one category."""
    return catalog.search(q, category)


@app.get("/products/alternatives", response_model=AlternativesResponse)
def alternatives(
    barcode: Barcode,
    catalog: CatalogDependency,
    limit: Annotated[int, Query(ge=1, le=MAX_ALTERNATIVES)] = DEFAULT_ALTERNATIVES,
) -> AlternativesResponse:
    """Comparable products from the same category with a clearly better Prep-score."""
    result = catalog.alternatives(barcode, limit)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Product {barcode} not found")
    return result


@app.post("/recommendations", response_model=RecommendationsResponse)
def recommendations(request: RecommendationRequest, catalog: CatalogDependency) -> RecommendationsResponse:
    """Products for one user from everyone's interactions, with a cold-start fallback."""
    return catalog.recommendations(request)


@app.get("/evaluation", response_model=EvaluationResponse)
def evaluation(
    catalog: CatalogDependency,
    q: Annotated[str, Query(min_length=MIN_SEARCH_LENGTH, max_length=100)] = "yoghurt",
) -> EvaluationResponse:
    """Cross-validated quality of the nutrient and NOVA estimates for a search."""
    return catalog.evaluate(q)
