"""Smarter alternatives: comparable products with a clearly better Prep-score.

How an alternative is chosen, so it can be explained to the user:

1. Comparable: the alternative shares an Open Food Facts category with the
   product. The most specific category is tried first; only when it gives too
   few alternatives the next broader one is used (ALTERNATIVE_CATEGORY_LEVELS).
   Tags that are not in the Open Food Facts taxonomy (crowdsourced typos) are
   skipped when the taxonomy is known.
2. Better: its Prep-score is at least MIN_SCORE_IMPROVEMENT points higher,
   and it is also that much better on the factors known for both products, so
   an estimated value is never the only reason. Products without a score are
   never suggested, and neither are products that miss a limit factor the
   original is judged on (such as an unknown NOVA group), because a missing
   penalty would make them look better.
3. Most alike: of the better products, the one most like the original comes
   first. Likeness combines the nutrient profile (k-nearest neighbours on the
   standardized values per 100 g) and the name (TF-IDF on character n-grams,
   so "halfvolle yoghurt" and "yoghurt halfvol" match); about equally alike
   products are ordered by Prep-score.

Every alternative comes with the factors that make the biggest difference,
taken straight from both Prep-scores, so the reason is the score itself.
"""

import math

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from nutrition_service.nutrition.config import (
    ALTERNATIVE_CATEGORY_LEVELS,
    ALTERNATIVES_STATUS_NO_CATEGORY,
    ALTERNATIVES_STATUS_NO_SCORE,
    ALTERNATIVES_STATUS_NONE_FOUND,
    ALTERNATIVES_STATUS_OK,
    KIND_LIMIT,
    MAX_ALTERNATIVE_REASONS,
    MIN_SCORE_IMPROVEMENT,
    NAME_SIMILARITY_WEIGHT,
    PROFILE_NUTRIENTS,
    PROFILE_SIMILARITY_WEIGHT,
    SIMILARITY_DECIMALS,
)
from nutrition_service.nutrition.nutrient_estimator import nutrient_value
from nutrition_service.nutrition.schemas import Product


def display_name(product: Product) -> str:
    return (product.product_name_nl or product.product_name).strip()


def brand(product: Product) -> str:
    return product.brands[0].strip().lower() if product.brands else ""


def is_same_product(product: Product, other: Product) -> bool:
    """Open Food Facts has duplicates: the same barcode, or the same name with
    the same brand or without a brand on one side, counts as one product."""
    if product.code == other.code:
        return True
    if display_name(product).lower() != display_name(other).lower():
        return False
    return brand(product) == brand(other) or not brand(product) or not brand(other)


def comparable_categories(
    product: Product, known_categories: set[str] | None = None
) -> list[str]:
    """The product's categories to compare within, most specific first.

    known_categories are the tags found in the taxonomy; None when unknown.
    """
    categories = [
        category
        for category in dict.fromkeys(product.categories_tags)
        if known_categories is None or category in known_categories
    ]
    return list(reversed(categories))[:ALTERNATIVE_CATEGORY_LEVELS]


def name_similarities(product: Product, candidates: list[Product]) -> list[float]:
    """Similarity (0-1) between the product's name and every candidate's name."""
    if not candidates:
        return []

    names = [display_name(product)] + [display_name(item) for item in candidates]
    if not any(name.strip() for name in names):
        return [0.0] * len(candidates)

    vectors = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4)).fit_transform(
        [name.lower() for name in names]
    )
    return [float(value) for value in cosine_similarity(vectors[0], vectors[1:])[0]]


def nutrient_profile(product: Product) -> list[float]:
    values = [nutrient_value(product, (key,)) for key in PROFILE_NUTRIENTS]
    return [math.nan if value is None else value for value in values]


def profile_similarities(
    product: Product, candidates: list[Product], category_products: list[Product]
) -> list[float]:
    """Similarity (0-1) between the product's nutrient profile and every candidate's.

    The values are standardized over the whole category, so a gram of salt
    weighs as much as its spread among comparable products. The distance to
    each candidate comes from a k-nearest-neighbours search and is turned into
    a similarity with 1 / (1 + distance).
    """
    if not candidates:
        return []

    scaler = make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler()
    ).fit([nutrient_profile(item) for item in [product, *category_products]])

    neighbours = NearestNeighbors(n_neighbors=len(candidates)).fit(
        scaler.transform([nutrient_profile(item) for item in candidates])
    )
    distances, indexes = neighbours.kneighbors(
        scaler.transform([nutrient_profile(product)])
    )

    similarities = [0.0] * len(candidates)
    for distance, index in zip(distances[0], indexes[0], strict=True):
        similarities[index] = 1 / (1 + float(distance))
    return similarities


def known_points_difference(original_score: dict, alternative_score: dict) -> float:
    """Points gained over the factors that are known (not estimated) for both products.

    A factor only one product has counts as 0 points for the other.
    """
    original = {factor["key"]: factor for factor in original_score["health"]["factors"]}
    alternative = {
        factor["key"]: factor for factor in alternative_score["health"]["factors"]
    }
    difference = 0.0

    for key in original.keys() | alternative.keys():
        factors = [factor for factor in (original.get(key), alternative.get(key)) if factor]
        if any(factor["estimated"] for factor in factors):
            continue

        difference += alternative.get(key, {}).get("points", 0) - original.get(
            key, {}
        ).get("points", 0)

    return difference


def limit_factor_keys(prep_score: dict) -> set[str]:
    return {
        factor["key"]
        for factor in prep_score["health"]["factors"]
        if factor["kind"] == KIND_LIMIT
    }


def factor_reasons(original_score: dict, alternative_score: dict) -> list[dict]:
    """The factors on which the alternative gains the most points."""
    original_factors = {
        factor["key"]: factor for factor in original_score["health"]["factors"]
    }
    reasons = []

    for factor in alternative_score["health"]["factors"]:
        original = original_factors.get(factor["key"])
        if original is None:
            continue

        difference = round(factor["points"] - original["points"])
        if difference <= 0:
            continue

        reasons.append(
            {
                "key": factor["key"],
                "original_value": original["value"],
                "alternative_value": factor["value"],
                "points_difference": difference,
                "estimated": original["estimated"] or factor["estimated"],
                # E.g. natural_sugars: more sugar can still cost fewer points.
                "note": factor["note"],
            }
        )

    reasons.sort(key=lambda reason: reason["points_difference"], reverse=True)
    return reasons[:MAX_ALTERNATIVE_REASONS]


def better_candidates(
    product: Product,
    original_score: dict,
    scored_candidates: list[tuple[Product, dict]],
    category: str,
) -> list[dict]:
    """Keep the clearly better candidates, ranked by likeness, with their reasons."""
    seen = [product]
    required_limits = limit_factor_keys(original_score)
    better = []

    for candidate, score in scored_candidates:
        if any(is_same_product(candidate, other) for other in seen):
            continue
        if score["total"] is None:
            continue
        if score["total"] - original_score["total"] < MIN_SCORE_IMPROVEMENT:
            continue
        if not required_limits <= limit_factor_keys(score):
            continue
        if known_points_difference(original_score, score) < MIN_SCORE_IMPROVEMENT:
            continue

        seen.append(candidate)
        better.append((candidate, score))

    better_products = [candidate for candidate, _ in better]
    names = name_similarities(product, better_products)
    profiles = profile_similarities(
        product, better_products, [candidate for candidate, _ in scored_candidates]
    )
    likeness = [
        {
            "similarity": PROFILE_SIMILARITY_WEIGHT * profile + NAME_SIMILARITY_WEIGHT * name,
            "profile_similarity": profile,
            "name_similarity": name,
        }
        for profile, name in zip(profiles, names, strict=True)
    ]
    ranked = sorted(
        zip(better, likeness, strict=True),
        key=lambda item: (
            round(item[1]["similarity"], SIMILARITY_DECIMALS),
            item[0][1]["total"],
        ),
        reverse=True,
    )

    return [
        {
            **candidate.model_dump(),
            "prep_score": score,
            "comparison": {
                "category": category,
                "score_difference": score["total"] - original_score["total"],
                **{key: round(value, 2) for key, value in similarity.items()},
                "reasons": factor_reasons(original_score, score),
            },
        }
        for (candidate, score), similarity in ranked
    ]


def find_alternatives(
    product: Product,
    original_score: dict,
    candidates_in,
    score,
    limit: int,
    known_categories: set[str] | None = None,
) -> dict:
    """Find up to `limit` smarter alternatives for a scored product.

    candidates_in(category) returns the products of one category and
    score(products) returns them with their Prep-scores; both are passed in so
    this logic does not depend on Open Food Facts.
    """
    categories = comparable_categories(product, known_categories)
    result = {"status": ALTERNATIVES_STATUS_OK, "categories": categories, "alternatives": []}

    if original_score["total"] is None:
        return {**result, "status": ALTERNATIVES_STATUS_NO_SCORE}
    if not categories:
        return {**result, "status": ALTERNATIVES_STATUS_NO_CATEGORY}

    alternatives: list[dict] = []

    for category in categories:
        found = [Product.model_validate(item) for item in alternatives]
        scored = [
            (candidate, candidate_score)
            for candidate, candidate_score in score(candidates_in(category))
            if not any(is_same_product(candidate, other) for other in found)
        ]
        alternatives.extend(better_candidates(product, original_score, scored, category))

        if len(alternatives) >= limit:
            break

    if not alternatives:
        return {**result, "status": ALTERNATIVES_STATUS_NONE_FOUND}

    return {**result, "alternatives": alternatives[:limit]}
