from nutrition_service.nutrition.config import (
    HEALTH_WEIGHT_IN_TOTAL,
    PREP_SCORE_VERSION,
    PRICE_WEIGHT_IN_TOTAL,
)
from nutrition_service.nutrition.health_score import calculate_health_score
from nutrition_service.nutrition.price_score import calculate_price_score


def combine_scores(health_score: int | None, price_score: int | None) -> int | None:
    """Combine the component scores with the weights from the configuration.

    A component without a score is left out of the total.
    """
    if health_score is None:
        return None

    components = [(health_score, HEALTH_WEIGHT_IN_TOTAL)]
    if price_score is not None and PRICE_WEIGHT_IN_TOTAL > 0:
        components.append((price_score, PRICE_WEIGHT_IN_TOTAL))

    total_weight = sum(weight for _, weight in components)
    return round(sum(score * weight for score, weight in components) / total_weight)


def calculate_prep_score(product) -> dict:
    """Calculate the Prep-score of a product, including how it was built up."""
    health = calculate_health_score(product)
    price = calculate_price_score(product)

    return {
        "version": PREP_SCORE_VERSION,
        "status": health["status"],
        "total": combine_scores(health["score"], price["score"]),
        "based_on_estimates": any(factor["estimated"] for factor in health["factors"]),
        "health": {"score": health["score"], "factors": health["factors"]},
        "price": price,
    }
