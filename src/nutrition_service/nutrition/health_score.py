from nutrition_service.nutrition.config import (
    ENERGY_NUTRIMENT,
    HEALTH_FACTORS,
    KCAL_PER_GRAM_PROTEIN,
    MIN_KNOWN_FACTORS,
    STATUS_INSUFFICIENT_DATA,
    STATUS_OK,
)
from nutrition_service.nutrition.nutrient_estimator import nutrient_value


def linear_score(value: float, best: float, worst: float) -> float:
    """Return 100 at the best value, 0 at the worst value and linear in between."""
    fraction = (value - worst) / (best - worst)
    return max(0.0, min(fraction, 1.0)) * 100


def factor_value(product, factor_key: str) -> float | None:
    """Return the value used for a health factor, or None when it is unknown."""
    nutriment = HEALTH_FACTORS[factor_key]["nutriment"]
    value = nutrient_value(product, (nutriment,))

    if factor_key != "protein_energy_ratio" or value is None:
        return value

    energy = nutrient_value(product, (ENERGY_NUTRIMENT,))
    if not energy:
        return None

    return value * KCAL_PER_GRAM_PROTEIN / energy * 100


def is_estimated(product, factor_key: str) -> bool:
    """Tell whether a factor depends on a value that was estimated by the ML model."""
    nutriments = [HEALTH_FACTORS[factor_key]["nutriment"]]
    if factor_key == "protein_energy_ratio":
        nutriments.append(ENERGY_NUTRIMENT)

    return any(nutriment in product.estimated_fields for nutriment in nutriments)


def calculate_health_score(product) -> dict:
    """Calculate the health score (0-100) and the score per factor.

    Unknown factors are left out and the remaining weights are used. When fewer
    than MIN_KNOWN_FACTORS are known, no score is given.
    """
    factors = []

    for factor_key, factor in HEALTH_FACTORS.items():
        value = factor_value(product, factor_key)
        if value is None:
            continue

        factors.append(
            {
                "key": factor_key,
                "value": round(value, 2),
                "score": linear_score(value, factor["best"], factor["worst"]),
                "weight": factor["weight"],
                "estimated": is_estimated(product, factor_key),
            }
        )

    if len(factors) < MIN_KNOWN_FACTORS:
        score = None
        status = STATUS_INSUFFICIENT_DATA
    else:
        total_weight = sum(factor["weight"] for factor in factors)
        score = round(
            sum(factor["score"] * factor["weight"] for factor in factors) / total_weight
        )
        status = STATUS_OK

    for factor in factors:
        factor["score"] = round(factor["score"])

    return {"status": status, "score": score, "factors": factors}
