"""Typed data models of the nutrition service.

`Product` is a cleaned Open Food Facts product: only the fields the service
uses, with values checked (see cleaning.py). The Prep-score structures are
TypedDicts because they are built field by field and returned as JSON.
The response models describe the API; field names follow Open Food Facts so
clients can look them up in its documentation.
"""

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field, field_validator

from nutrition_service.config import NUTRIENT_KEYS

FactorKind = Literal["limit", "bonus"]
NovaReasonKind = Literal["name", "category", "ingredient", "additives", "similar_products"]
InteractionKind = Literal[
    "product_viewed",
    "product_scanned",
    "product_saved",
    "meal_planned",
    "alternative_shown",
    "alternative_opened",
    "alternative_saved",
]
RecommendationStrategy = Literal["personal", "popular", "starter"]


class NovaReason(BaseModel):
    """One product property that weighed most in an estimated NOVA group."""

    kind: NovaReasonKind
    value: str
    label: str


class Product(BaseModel):
    """A cleaned product; nutriments are per 100 g (or 100 ml for drinks)."""

    code: str = ""
    product_name: str = ""
    product_name_nl: str = ""
    brands: list[str] = Field(default_factory=list)
    categories_tags: list[str] = Field(default_factory=list)
    ingredients_tags: list[str] = Field(default_factory=list)
    additives_n: int | None = None
    nutriments: dict[str, float | None] = Field(default_factory=dict)
    nova_group: int | None = None
    nutriscore_grade: str | None = None
    serving_size: str = ""
    serving_quantity: float | None = None
    # Nutrient keys (and "nova_group") whose value was predicted by a model.
    estimated_fields: list[str] = Field(default_factory=list)
    # Nutrient keys whose Open Food Facts value was implausible and dropped.
    rejected_fields: list[str] = Field(default_factory=list)
    nova_confidence: float | None = None
    nova_reasons: list[NovaReason] = Field(default_factory=list)
    # Dutch names of the categories that have one, keyed by tag (search results only).
    category_names: dict[str, str] = Field(default_factory=dict)

    @field_validator("brands", mode="before")
    @classmethod
    def split_brands(cls, value: Any) -> list[str]:
        """The search index sends a list, the product API a comma-separated string."""
        if isinstance(value, str):
            return [brand.strip() for brand in value.split(",") if brand.strip()]
        if isinstance(value, list):
            return [str(brand).strip() for brand in value if str(brand).strip()]
        return []

    @field_validator("serving_quantity", mode="before")
    @classmethod
    def ignore_invalid_serving(cls, value: Any) -> float | None:
        """Crowdsourced serving sizes can be empty or text; those count as unknown."""
        try:
            quantity = float(value)
        except (TypeError, ValueError):
            return None
        return quantity if quantity > 0 else None

    @field_validator("nova_group", mode="before")
    @classmethod
    def known_nova_group(cls, value: Any) -> int | None:
        try:
            group = int(value)
        except (TypeError, ValueError):
            return None
        return group if 1 <= group <= 4 else None

    @field_validator("additives_n", mode="before")
    @classmethod
    def count_or_unknown(cls, value: Any) -> int | None:
        try:
            count = int(value)
        except (TypeError, ValueError):
            return None
        return count if count >= 0 else None

    @field_validator("nutriscore_grade", mode="before")
    @classmethod
    def known_grade(cls, value: Any) -> str | None:
        grade = str(value).lower() if value is not None else ""
        return grade if grade in {"a", "b", "c", "d", "e"} else None

    def model_post_init(self, context: Any, /) -> None:
        """Every nutrient the service uses is present, unknown ones as None."""
        for key in NUTRIENT_KEYS:
            self.nutriments.setdefault(key, None)

    @property
    def display_name(self) -> str:
        return (self.product_name_nl or self.product_name).strip()


class Factor(TypedDict):
    """One part of the health score and the points it adds or costs."""

    key: str
    kind: FactorKind
    value: float
    score: float
    weight: int
    points: float
    estimated: bool
    note: str | None


class HealthScore(TypedDict):
    status: str
    score: int | None
    factors: list[Factor]


class PriceScore(TypedDict):
    status: str
    score: int | None


class PrepScore(TypedDict):
    version: str
    status: str
    total: int | None
    based_on_estimates: bool
    health: HealthScore
    price: PriceScore


class ScoredProduct(Product):
    """A product with its Prep-score, as returned by the API."""

    prep_score: PrepScore


class Reason(TypedDict):
    """A factor on which an alternative gains points."""

    key: str
    original_value: float
    alternative_value: float
    points_difference: int
    estimated: bool
    note: str | None


class Comparison(BaseModel):
    """Why an alternative is comparable and better."""

    category: str
    category_name: str | None = None
    score_difference: int
    similarity: float
    profile_similarity: float
    name_similarity: float
    reasons: list[Reason]


class Alternative(ScoredProduct):
    comparison: Comparison


class CategoryName(BaseModel):
    tag: str
    name: str | None


AlternativesStatus = Literal["ok", "no_category", "no_score", "none_found"]


class AlternativesResponse(BaseModel):
    status: AlternativesStatus
    categories: list[CategoryName]
    alternatives: list[Alternative]
    product: ScoredProduct


class Interaction(BaseModel):
    """One piece of implicit feedback, as recorded by the app."""

    user_id: str = Field(min_length=1)
    barcode: str = Field(pattern=r"^\d{8,14}$")
    kind: InteractionKind


class RecommendationRequest(BaseModel):
    """The user to recommend for and every interaction the app recorded."""

    user_id: str = Field(min_length=1)
    interactions: list[Interaction] = Field(default_factory=list)
    limit: int = Field(default=5, ge=1, le=20)


class Recommendation(ScoredProduct):
    strategy: RecommendationStrategy
    relevance: float


class RecommendationsResponse(BaseModel):
    recommendations: list[Recommendation]


class NutrientEvaluation(BaseModel):
    """Cross-validated error of the estimate of one nutrient."""

    nutrient: str
    samples: int
    mean_absolute_error: float
    baseline_mean_absolute_error: float


class NovaEvaluation(BaseModel):
    """Cross-validated accuracy of the NOVA estimate."""

    samples: int
    accuracy: float
    baseline_accuracy: float


class EvaluationResponse(BaseModel):
    query: str
    products: int
    nutrients: list[NutrientEvaluation]
    nova: NovaEvaluation | None
