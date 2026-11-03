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
   so "halfvolle yoghurt" and "yoghurt halfvol" match); practically equally
   alike products are ordered by Prep-score.

Every alternative comes with the factors that make the biggest difference,
taken straight from both Prep-scores, so the reason is the score itself.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.impute import SimpleImputer
from sklearn.metrics.pairwise import cosine_similarity
from sklearn.neighbors import NearestNeighbors
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from nutrition_service.cleaning import is_same_product
from nutrition_service.config import (
    ALTERNATIVE_CATEGORY_LEVELS,
    KIND_LIMIT,
    MAX_ALTERNATIVE_REASONS,
    MIN_SCORE_IMPROVEMENT,
    NAME_SIMILARITY_WEIGHT,
    PROFILE_NUTRIENTS,
    PROFILE_SIMILARITY_WEIGHT,
    SIMILARITY_DECIMALS,
)
from nutrition_service.models import (
    Alternative,
    AlternativesStatus,
    Comparison,
    Factor,
    PrepScore,
    Reason,
    ScoredProduct,
)
from nutrition_service.nutrients import nutrient_value

CandidatesIn = Callable[[str], list[ScoredProduct]]


@dataclass(frozen=True)
class AlternativesResult:
    status: AlternativesStatus
    categories: list[str]
    alternatives: list[Alternative]


def comparable_categories(product: ScoredProduct, known_categories: set[str] | None = None) -> list[str]:
    """The product's categories to compare within, most specific first.

    known_categories are the tags found in the taxonomy; None when unknown.
    """
    categories = [
        category
        for category in dict.fromkeys(product.categories_tags)
        if known_categories is None or category in known_categories
    ]
    return list(reversed(categories))[:ALTERNATIVE_CATEGORY_LEVELS]


def name_similarities(product: ScoredProduct, candidates: list[ScoredProduct]) -> list[float]:
    """Similarity (0-1) between the product's name and every candidate's name."""
    if not candidates:
        return []

    names = [product.display_name.lower()] + [item.display_name.lower() for item in candidates]
    if not any(names):
        return [0.0] * len(candidates)

    vectors = TfidfVectorizer(analyzer="char_wb", ngram_range=(2, 4)).fit_transform(names)
    return [float(value) for value in cosine_similarity(vectors[0], vectors[1:])[0]]


def nutrient_profile(product: ScoredProduct) -> list[float]:
    return [math.nan if (value := nutrient_value(product, key)) is None else value for key in PROFILE_NUTRIENTS]


def profile_similarities(
    product: ScoredProduct, candidates: list[ScoredProduct], category_products: list[ScoredProduct]
) -> list[float]:
    """Similarity (0-1) between the product's nutrient profile and every candidate's.

    The values are standardized over the whole category, so a gram of salt
    weighs as much as its spread among comparable products. The distance to
    each candidate comes from a k-nearest-neighbours search and is turned into
    a similarity with 1 / (1 + distance).
    """
    if not candidates:
        return []

    scaler = make_pipeline(SimpleImputer(strategy="median", keep_empty_features=True), StandardScaler()).fit(
        [nutrient_profile(item) for item in [product, *category_products]]
    )
    neighbours = NearestNeighbors(n_neighbors=len(candidates)).fit(
        scaler.transform([nutrient_profile(item) for item in candidates])
    )
    distances, indexes = neighbours.kneighbors(scaler.transform([nutrient_profile(product)]))

    similarities = [0.0] * len(candidates)
    for distance, index in zip(distances[0], indexes[0], strict=True):
        similarities[int(index)] = 1 / (1 + float(distance))
    return similarities


def factors_by_key(prep_score: PrepScore) -> dict[str, Factor]:
    return {factor["key"]: factor for factor in prep_score["health"]["factors"]}


def known_points_difference(original_score: PrepScore, alternative_score: PrepScore) -> float:
    """Points gained over the factors that are known (not estimated) for both products.

    A factor only one product has counts as 0 points for the other.
    """
    original = factors_by_key(original_score)
    alternative = factors_by_key(alternative_score)
    difference = 0.0

    for key in original.keys() | alternative.keys():
        present = [factor for factor in (original.get(key), alternative.get(key)) if factor is not None]
        if any(factor["estimated"] for factor in present):
            continue
        alternative_points = alternative[key]["points"] if key in alternative else 0
        original_points = original[key]["points"] if key in original else 0
        difference += alternative_points - original_points

    return difference


def limit_factor_keys(prep_score: PrepScore) -> set[str]:
    return {factor["key"] for factor in prep_score["health"]["factors"] if factor["kind"] == KIND_LIMIT}


def factor_reasons(original_score: PrepScore, alternative_score: PrepScore) -> list[Reason]:
    """The factors on which the alternative gains the most points."""
    original_factors = factors_by_key(original_score)
    reasons: list[Reason] = []

    for factor in alternative_score["health"]["factors"]:
        original = original_factors.get(factor["key"])
        if original is None:
            continue

        difference = round(factor["points"] - original["points"])
        if difference <= 0:
            continue

        reasons.append(
            Reason(
                key=factor["key"],
                original_value=original["value"],
                alternative_value=factor["value"],
                points_difference=difference,
                estimated=original["estimated"] or factor["estimated"],
                # E.g. natural_sugars: more sugar can still cost fewer points.
                note=factor["note"],
            )
        )

    reasons.sort(key=lambda reason: reason["points_difference"], reverse=True)
    return reasons[:MAX_ALTERNATIVE_REASONS]


def is_clearly_better(original: ScoredProduct, candidate: ScoredProduct) -> bool:
    original_total = original.prep_score["total"]
    total = candidate.prep_score["total"]
    if original_total is None or total is None:
        return False
    return (
        total - original_total >= MIN_SCORE_IMPROVEMENT
        and limit_factor_keys(original.prep_score) <= limit_factor_keys(candidate.prep_score)
        and known_points_difference(original.prep_score, candidate.prep_score) >= MIN_SCORE_IMPROVEMENT
    )


def better_candidates(product: ScoredProduct, candidates: list[ScoredProduct], category: str) -> list[Alternative]:
    """The clearly better candidates, ranked by likeness, with their reasons."""
    seen = [product]
    better: list[ScoredProduct] = []

    for candidate in candidates:
        if any(is_same_product(candidate, other) for other in seen) or not is_clearly_better(product, candidate):
            continue
        seen.append(candidate)
        better.append(candidate)

    names = name_similarities(product, better)
    profiles = profile_similarities(product, better, candidates)
    original_total = product.prep_score["total"] or 0
    alternatives = [
        Alternative(
            **candidate.model_dump(),
            comparison=Comparison(
                category=category,
                score_difference=(candidate.prep_score["total"] or 0) - original_total,
                similarity=round(PROFILE_SIMILARITY_WEIGHT * profile + NAME_SIMILARITY_WEIGHT * name, 2),
                profile_similarity=round(profile, 2),
                name_similarity=round(name, 2),
                reasons=factor_reasons(product.prep_score, candidate.prep_score),
            ),
        )
        for candidate, profile, name in zip(better, profiles, names, strict=True)
    ]
    alternatives.sort(
        key=lambda item: (round(item.comparison.similarity, SIMILARITY_DECIMALS), item.prep_score["total"] or 0),
        reverse=True,
    )
    return alternatives


def find_alternatives(
    product: ScoredProduct,
    candidates_in: CandidatesIn,
    limit: int,
    known_categories: set[str] | None = None,
) -> AlternativesResult:
    """Up to `limit` smarter alternatives for a scored product.

    candidates_in(category) returns the scored products of one category; it
    is passed in so this logic does not depend on Open Food Facts.
    """
    categories = comparable_categories(product, known_categories)

    if product.prep_score["total"] is None:
        return AlternativesResult("no_score", categories, [])
    if not categories:
        return AlternativesResult("no_category", categories, [])

    alternatives: list[Alternative] = []
    for category in categories:
        candidates = [
            candidate
            for candidate in candidates_in(category)
            if not any(is_same_product(candidate, found) for found in alternatives)
        ]
        alternatives.extend(better_candidates(product, candidates, category))
        if len(alternatives) >= limit:
            break

    if not alternatives:
        return AlternativesResult("none_found", categories, [])
    return AlternativesResult("ok", categories, alternatives[:limit])
