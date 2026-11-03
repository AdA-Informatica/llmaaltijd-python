from nutrition_service.nutrition.config import (
    BEVERAGE_CATEGORY,
    BEVERAGE_THRESHOLDS,
    BONUS_FACTORS,
    ENERGY_NUTRIMENT,
    KCAL_PER_GRAM_PROTEIN,
    KIND_BONUS,
    KIND_LIMIT,
    LIMIT_FACTORS,
    MAX_HEALTH_SCORE,
    MIN_KNOWN_LIMIT_FACTORS,
    NATURAL_SUGARS_NOTE,
    NOVA_FACTOR,
    NOVA_GROUP_SCORES,
    NOVA_POINTS,
    STATUS_INSUFFICIENT_DATA,
    STATUS_OK,
    UNPROCESSED_NOVA_GROUP,
)
from nutrition_service.nutrition.nova_estimator import NOVA_GROUP_FIELD
from nutrition_service.nutrition.nutrient_estimator import nutrient_value


def linear_score(value: float, best: float, worst: float) -> float:
    """Return 100 at the best value, 0 at the worst value and linear in between."""
    fraction = (value - worst) / (best - worst)
    return max(0.0, min(fraction, 1.0)) * 100


def is_beverage(product) -> bool:
    return BEVERAGE_CATEGORY in product.categories_tags


def factor_value(product, factor_key: str, factor: dict) -> float | None:
    """Return the value used for a factor, or None when it is unknown."""
    value = nutrient_value(product, (factor["nutriment"],))

    if factor_key != "protein_energy_ratio" or value is None:
        return value

    energy = nutrient_value(product, (ENERGY_NUTRIMENT,))
    if not energy:
        return None

    return value * KCAL_PER_GRAM_PROTEIN / energy * 100


def is_estimated(product, factor_key: str, factor: dict) -> bool:
    """Tell whether a factor depends on a value that was estimated by the ML model."""
    nutriments = [factor["nutriment"]]
    if factor_key == "protein_energy_ratio":
        nutriments.append(ENERGY_NUTRIMENT)

    return any(nutriment in product.estimated_fields for nutriment in nutriments)


def make_factor(
    key: str, kind: str, value: float, score: float, max_points: int, estimated: bool
) -> dict:
    """A limit factor costs points below 100, a bonus factor adds points above 0."""
    if kind == KIND_LIMIT:
        points = -(MAX_HEALTH_SCORE - score) / MAX_HEALTH_SCORE * max_points
    else:
        points = score / MAX_HEALTH_SCORE * max_points

    return {
        "key": key,
        "kind": kind,
        "value": round(value, 2),
        "score": score,
        "weight": max_points,
        "points": points,
        "estimated": estimated,
        "note": None,
    }


def nutrient_factors(product, factors: dict, kind: str) -> list[dict]:
    beverage = is_beverage(product)
    result = []

    for factor_key, factor in factors.items():
        value = factor_value(product, factor_key, factor)
        if value is None:
            continue

        thresholds = factor
        if beverage:
            thresholds = {**factor, **BEVERAGE_THRESHOLDS.get(factor_key, {})}
        score = linear_score(value, thresholds["best"], thresholds["worst"])

        result.append(
            make_factor(
                factor_key,
                kind,
                value,
                score,
                factor["points"],
                is_estimated(product, factor_key, factor),
            )
        )

    return result


def nova_factor(product) -> dict | None:
    group = product.nova_group
    if group not in NOVA_GROUP_SCORES:
        return None

    return make_factor(
        NOVA_FACTOR,
        KIND_LIMIT,
        group,
        NOVA_GROUP_SCORES[group],
        NOVA_POINTS,
        NOVA_GROUP_FIELD in product.estimated_fields,
    )


def without_natural_sugars(product, factors: list[dict]) -> None:
    """Sugars in unprocessed products (fruit, vegetables, milk) cost no points."""
    if product.nova_group != UNPROCESSED_NOVA_GROUP:
        return

    for factor in factors:
        if factor["key"] == "sugars":
            factor["points"] = 0
            factor["note"] = NATURAL_SUGARS_NOTE


def calculate_health_score(product) -> dict:
    """Calculate the health score (0-100) and how every factor counts.

    A product starts at 100, loses points on sugars, saturated fat, salt,
    energy and processing, and gains points on protein, fiber and fruit,
    vegetables and legumes. Unknown factors are left out. When fewer than
    MIN_KNOWN_LIMIT_FACTORS limit factors are known, no score is given.
    """
    limits = nutrient_factors(product, LIMIT_FACTORS, KIND_LIMIT)
    known_limits = len(limits)
    without_natural_sugars(product, limits)

    nova = nova_factor(product)
    if nova is not None:
        limits.append(nova)

    factors = limits + nutrient_factors(product, BONUS_FACTORS, KIND_BONUS)

    if known_limits < MIN_KNOWN_LIMIT_FACTORS:
        score = None
        status = STATUS_INSUFFICIENT_DATA
    else:
        total = MAX_HEALTH_SCORE + sum(factor["points"] for factor in factors)
        score = round(max(0, min(total, MAX_HEALTH_SCORE)))
        status = STATUS_OK

    for factor in factors:
        factor["score"] = round(factor["score"])
        factor["points"] = round(factor["points"])

    return {"status": status, "score": score, "factors": factors}
