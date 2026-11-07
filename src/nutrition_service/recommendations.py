"""Recommends products from implicit feedback, with a cold-start strategy.

The app records what users do with products (viewed, scanned, saved, planned
in a week menu, alternatives shown/opened/saved). Each kind of interaction
has a weight (INTERACTION_WEIGHTS); together they form a user-product matrix.

Recommendations come from three layers, each filling up what the previous
one could not:

1. personal: matrix factorization (truncated SVD) of the user-product matrix
   predicts how interesting unseen products are for this user, based on users
   with a similar history. Needs MIN_PERSONAL_PRODUCTS products of the user
   and MIN_MATRIX_USERS users.
2. popular: for new users (cold start) the products other users interacted
   with most, weighted by interaction strength.
3. starter: when there is too little interaction data at all, the best
   scoring products from meal-prep staples (STARTER_CATEGORIES). Products
   without any history can also only be found this way.

Products below MIN_RECOMMENDATION_SCORE are never recommended, and products
the user already knows are skipped.
"""

from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from sklearn.decomposition import TruncatedSVD

from nutrition_service.config import (
    INTERACTION_WEIGHTS,
    MAX_MATRIX_COMPONENTS,
    MIN_MATRIX_USERS,
    MIN_PERSONAL_PRODUCTS,
)
from nutrition_service.models import Interaction, RecommendationStrategy


@dataclass(frozen=True)
class Candidate:
    """A barcode to recommend, why, and how relevant it is (0-1)."""

    barcode: str
    strategy: RecommendationStrategy
    relevance: float


def interaction_matrix(interactions: list[Interaction]) -> tuple[list[str], list[str], np.ndarray]:
    """Users, products and the matrix of summed, log-scaled interaction weights."""
    totals: dict[tuple[str, str], float] = defaultdict(float)
    for interaction in interactions:
        totals[(interaction.user_id, interaction.barcode)] += INTERACTION_WEIGHTS[interaction.kind]

    users = sorted({user for user, _ in totals})
    products = sorted({barcode for _, barcode in totals})
    matrix = np.zeros((len(users), len(products)))
    for (user, barcode), weight in totals.items():
        matrix[users.index(user), products.index(barcode)] = np.log1p(weight)
    return users, products, matrix


def normalized(scores: dict[str, float]) -> dict[str, float]:
    highest = max(scores.values(), default=0.0)
    return {barcode: score / highest for barcode, score in scores.items()} if highest > 0 else {}


def personal_scores(user_id: str, users: list[str], products: list[str], matrix: np.ndarray) -> dict[str, float]:
    """Predicted interest in unseen products from a low-rank factorization."""
    if user_id not in users or len(users) < MIN_MATRIX_USERS or len(products) < 2:
        return {}
    row = users.index(user_id)
    if np.count_nonzero(matrix[row]) < MIN_PERSONAL_PRODUCTS:
        return {}

    components = max(1, min(MAX_MATRIX_COMPONENTS, len(users) - 1, len(products) - 1))
    svd = TruncatedSVD(n_components=components, random_state=42)
    reconstructed = svd.inverse_transform(svd.fit_transform(matrix))
    return normalized(
        {
            barcode: float(reconstructed[row, column])
            for column, barcode in enumerate(products)
            if matrix[row, column] == 0 and reconstructed[row, column] > 0
        }
    )


def popular_scores(user_id: str, users: list[str], products: list[str], matrix: np.ndarray) -> dict[str, float]:
    """Interest of all other users, for products this user has not seen."""
    seen = (
        set(products[column] for column in np.flatnonzero(matrix[users.index(user_id)])) if user_id in users else set()
    )
    others = [index for index, user in enumerate(users) if user != user_id]
    if not others:
        return {}
    totals = matrix[others].sum(axis=0)
    return normalized(
        {
            barcode: float(totals[column])
            for column, barcode in enumerate(products)
            if barcode not in seen and totals[column] > 0
        }
    )


def known_products(user_id: str, interactions: list[Interaction]) -> set[str]:
    return {interaction.barcode for interaction in interactions if interaction.user_id == user_id}


def rank_candidates(user_id: str, interactions: list[Interaction]) -> list[Candidate]:
    """Personal candidates first, then popular ones; each barcode once."""
    if not interactions:
        return []
    users, products, matrix = interaction_matrix(interactions)
    candidates: list[Candidate] = []
    seen: set[str] = set()

    layers: list[tuple[RecommendationStrategy, dict[str, float]]] = [
        ("personal", personal_scores(user_id, users, products, matrix)),
        ("popular", popular_scores(user_id, users, products, matrix)),
    ]
    for strategy, scores in layers:
        for barcode, relevance in sorted(scores.items(), key=lambda item: item[1], reverse=True):
            if barcode not in seen:
                seen.add(barcode)
                candidates.append(Candidate(barcode, strategy, round(relevance, 3)))
    return candidates
