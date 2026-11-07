"""The product catalog: Open Food Facts data, cleaned, completed and scored.

This is the one place that combines the steps every product goes through:

1. fetch from Open Food Facts (open_food_facts.py);
2. check and normalize the values, drop duplicates (cleaning.py);
3. estimate missing nutrients (nutrients.py) and NOVA groups (nova.py),
   learning from a batch of comparable products;
4. calculate the Prep-score (scoring.py).

The API routes only call this class, so every endpoint returns products that
went through the same steps and get the same score everywhere.
"""

import math

from nutrition_service.alternatives import find_alternatives
from nutrition_service.cleaning import deduplicate, is_same_product, parse_product
from nutrition_service.config import (
    MIN_RECOMMENDATION_SCORE,
    SEARCH_RESULT_LIMIT,
    STARTER_CATEGORIES,
)
from nutrition_service.evaluation import evaluate_nova, evaluate_nutrients
from nutrition_service.models import (
    AlternativesResponse,
    CategoryName,
    EvaluationResponse,
    Product,
    Recommendation,
    RecommendationRequest,
    RecommendationsResponse,
    RecommendationStrategy,
    ScoredProduct,
)
from nutrition_service.nova import estimate_nova_groups
from nutrition_service.nutrients import predict_missing_values
from nutrition_service.open_food_facts import (
    OpenFoodFactsError,
    ProductSource,
    RawProduct,
)
from nutrition_service.recommendations import known_products, rank_candidates
from nutrition_service.scoring import with_prep_score


def score_order(product: ScoredProduct) -> tuple[bool, int]:
    """Products with a score first, highest score on top."""
    total = product.prep_score["total"]
    return total is None, -(total or 0)


class Catalog:
    def __init__(self, source: ProductSource) -> None:
        self._source = source

    def product(self, barcode: str) -> ScoredProduct | None:
        """One product with estimates and Prep-score, or None when it is unknown.

        Comparable products (same name, else same category) are the batch the
        estimators learn from. Without them the product is returned with only
        its own values: estimates are extra, the product itself is not.
        """
        raw = self._source.product(barcode)
        if raw is None:
            return None

        product = parse_product(raw)
        batch = [product, *[item for item in self._comparable(product) if not is_same_product(item, product)]]
        self._complete(batch)
        return with_prep_score(product)

    def search(self, query: str, category: str = "") -> list[ScoredProduct]:
        """Up to SEARCH_RESULT_LIMIT products, best Prep-score first, optionally within one category.

        The shown results are refreshed from the product API, so they score the
        same here as on their own product page; the rest of the results are
        the batch the estimators learn from.
        """
        raws = self._source.search(query, category)
        shown = [str(raw["code"]) for raw in raws[:SEARCH_RESULT_LIMIT]]
        current = self._source.products(shown)
        products = self._complete(self._parse([current.get(str(raw["code"]), raw) for raw in raws]))
        results = sorted((with_prep_score(product) for product in products[:SEARCH_RESULT_LIMIT]), key=score_order)
        self._name_categories(results)
        return results

    def category(self, category: str) -> list[ScoredProduct]:
        """Every product of a category, completed and scored."""
        return [
            with_prep_score(product) for product in self._complete(self._parse(self._source.search_category(category)))
        ]

    def alternatives(self, barcode: str, limit: int) -> AlternativesResponse | None:
        product = self.product(barcode)
        if product is None:
            return None

        names = self._names("categories", product.categories_tags)
        result = find_alternatives(
            product, self.category, limit, known_categories=None if names is None else set(names)
        )
        known_names = names or {}
        for alternative in result.alternatives:
            alternative.comparison.category_name = known_names.get(alternative.comparison.category)

        return AlternativesResponse(
            status=result.status,
            categories=[CategoryName(tag=tag, name=known_names.get(tag)) for tag in result.categories],
            alternatives=result.alternatives,
            product=product,
        )

    def recommendations(self, request: RecommendationRequest) -> RecommendationsResponse:
        """Personal, popular and starter products, healthy ones only."""
        known = known_products(request.user_id, request.interactions)
        recommendations: list[Recommendation] = []

        def add(product: ScoredProduct, strategy: RecommendationStrategy, relevance: float) -> None:
            total = product.prep_score["total"]
            if (
                product.code in known
                or total is None
                or total < MIN_RECOMMENDATION_SCORE
                or any(is_same_product(product, item) for item in recommendations)
            ):
                return
            recommendations.append(Recommendation(**product.model_dump(), strategy=strategy, relevance=relevance))

        for candidate in rank_candidates(request.user_id, request.interactions)[: request.limit * 2]:
            if len(recommendations) >= request.limit:
                break
            product = self.product(candidate.barcode)
            if product is not None:
                add(product, candidate.strategy, candidate.relevance)

        # Spread the starter products over the staples: a fair share per
        # category first, then fill up from whichever staples have more.
        if len(recommendations) < request.limit:
            staples = [sorted(self.category(category), key=score_order) for category in STARTER_CATEGORIES]
            share = math.ceil((request.limit - len(recommendations)) / len(staples))
            for maximum in (share, request.limit):
                for products in staples:
                    added = 0
                    for product in products:
                        if len(recommendations) >= request.limit or added >= maximum:
                            break
                        before = len(recommendations)
                        add(product, "starter", round((product.prep_score["total"] or 0) / 100, 3))
                        added += len(recommendations) - before

        return RecommendationsResponse(recommendations=recommendations[: request.limit])

    def evaluate(self, query: str) -> EvaluationResponse:
        """Cross-validate both estimators on the search results for `query`."""
        products = self._parse(self._source.search(query))
        return EvaluationResponse(
            query=query,
            products=len(products),
            nutrients=evaluate_nutrients(products),
            nova=evaluate_nova(products),
        )

    def _comparable(self, product: Product) -> list[Product]:
        try:
            if product.display_name:
                return self._parse(self._source.search(product.display_name))
            if product.categories_tags:
                return self._parse(self._source.search_category(product.categories_tags[-1]))
        except OpenFoodFactsError as error:
            print(f"Could not retrieve comparable products for {product.code}: {error}")
        return []

    @staticmethod
    def _parse(raws: list[RawProduct]) -> list[Product]:
        return deduplicate([parse_product(raw) for raw in raws])

    def _complete(self, products: list[Product]) -> list[Product]:
        """Estimate missing nutrients first, then NOVA groups, then name the reasons."""
        predict_missing_values(products)
        estimate_nova_groups(products)
        self._name_nova_reasons(products)
        return products

    def _name_nova_reasons(self, products: list[Product]) -> None:
        reasons = [reason for product in products for reason in product.nova_reasons]
        for kind, tag_type in (("category", "categories"), ("ingredient", "ingredients")):
            tags = sorted({reason.value for reason in reasons if reason.kind == kind})
            names = self._names(tag_type, tags) or {}
            for reason in reasons:
                if reason.kind == kind and reason.value in names:
                    reason.label = names[reason.value].lower()

    def _name_categories(self, products: list[ScoredProduct]) -> None:
        """Give each product the Dutch names of its categories, in one taxonomy call."""
        tags = sorted({tag for product in products for tag in product.categories_tags})
        names = self._names("categories", tags) or {}
        for product in products:
            product.category_names = {tag: names[tag] for tag in product.categories_tags if tag in names}

    def _names(self, tag_type: str, tags: list[str]) -> dict[str, str] | None:
        """Dutch names of tags; None when the taxonomy can't be reached."""
        if not tags:
            return {}
        try:
            return self._source.taxonomy_names(tag_type, tags)
        except OpenFoodFactsError as error:
            print(f"Could not retrieve {tag_type} names: {error}")
            return None
