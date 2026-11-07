"""The Prep-score: one explainable score (0-100) per product.

Version 1.1 is the health score, following the idea of Nutri-Score: a product
starts at 100 points, loses points on what you should limit (sugars,
saturated fat, salt, energy, processing) and gains points on what is good for
you (protein, fibre, fruit, vegetables and legumes). Every factor reports its
value, its 0-100 score, the points it adds or costs and whether it rests on
an estimate, so the score is never an opaque number. Price is prepared as a
second component but does not count yet (PRICE_WEIGHT_IN_TOTAL = 0).
"""

from nutrition_service.config import (
    BEVERAGE_CATEGORY,
    BEVERAGE_THRESHOLDS,
    BONUS_FACTORS,
    ENERGY_NUTRIMENT,
    HEALTH_WEIGHT_IN_TOTAL,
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
    PREP_SCORE_VERSION,
    PRICE_STATUS_NOT_USED,
    PRICE_WEIGHT_IN_TOTAL,
    STATUS_INSUFFICIENT_DATA,
    STATUS_OK,
    UNPROCESSED_NOVA_GROUP,
)
from nutrition_service.models import (
    Factor,
    FactorKind,
    HealthScore,
    PrepScore,
    PriceScore,
    Product,
    ScoredProduct,
)
from nutrition_service.nova import NOVA_GROUP_FIELD
from nutrition_service.nutrients import nutrient_value

FactorSettings = dict[str, float | int | str]


def linear_score(value: float, best: float, worst: float) -> float:
    """Return 100 at the best value, 0 at the worst value and linear in between."""
    fraction = (value - worst) / (best - worst)
    return max(0.0, min(fraction, 1.0)) * 100


def is_beverage(product: Product) -> bool:
    return BEVERAGE_CATEGORY in product.categories_tags


def factor_value(product: Product, factor_key: str, factor: FactorSettings) -> float | None:
    """The value a factor is judged on, or None when it is unknown.

    Protein is judged as its share of the energy, so a light product is not
    rewarded for having little of everything.
    """
    value = nutrient_value(product, str(factor["nutriment"]))
    if factor_key != "protein_energy_ratio" or value is None:
        return value

    energy = nutrient_value(product, ENERGY_NUTRIMENT)
    if not energy:
        return None
    return value * KCAL_PER_GRAM_PROTEIN / energy * 100


def is_estimated(product: Product, factor_key: str, factor: FactorSettings) -> bool:
    """Whether a factor depends on a value that was estimated by a model."""
    nutriments = [str(factor["nutriment"])]
    if factor_key == "protein_energy_ratio":
        nutriments.append(ENERGY_NUTRIMENT)
    return any(nutriment in product.estimated_fields for nutriment in nutriments)


def make_factor(key: str, kind: FactorKind, value: float, score: float, max_points: int, estimated: bool) -> Factor:
    """A limit factor costs points below 100, a bonus factor adds points above 0."""
    if kind == KIND_LIMIT:
        points = -(MAX_HEALTH_SCORE - score) / MAX_HEALTH_SCORE * max_points
    else:
        points = score / MAX_HEALTH_SCORE * max_points

    return Factor(
        key=key,
        kind=kind,
        value=round(value, 2),
        score=score,
        weight=max_points,
        points=points,
        estimated=estimated,
        note=None,
    )


def nutrient_factors(product: Product, factors: dict[str, FactorSettings], kind: FactorKind) -> list[Factor]:
    beverage = is_beverage(product)
    result: list[Factor] = []

    for factor_key, factor in factors.items():
        value = factor_value(product, factor_key, factor)
        if value is None:
            continue

        thresholds = {**factor, **BEVERAGE_THRESHOLDS.get(factor_key, {})} if beverage else factor
        score = linear_score(value, float(thresholds["best"]), float(thresholds["worst"]))
        result.append(
            make_factor(
                factor_key, kind, value, score, int(factor["points"]), is_estimated(product, factor_key, factor)
            )
        )

    return result


def nova_factor(product: Product) -> Factor | None:
    group = product.nova_group
    if group is None or group not in NOVA_GROUP_SCORES:
        return None

    return make_factor(
        NOVA_FACTOR,
        KIND_LIMIT,
        group,
        NOVA_GROUP_SCORES[group],
        NOVA_POINTS,
        NOVA_GROUP_FIELD in product.estimated_fields,
    )


def without_natural_sugars(product: Product, factors: list[Factor]) -> None:
    """Sugars in unprocessed products (fruit, vegetables, milk) cost no points.

    WHO: sugars in fresh fruit, vegetables and milk are not "free sugars".
    """
    if product.nova_group != UNPROCESSED_NOVA_GROUP:
        return

    for factor in factors:
        if factor["key"] == "sugars":
            factor["points"] = 0
            factor["note"] = NATURAL_SUGARS_NOTE


def calculate_health_score(product: Product) -> HealthScore:
    """Calculate the health score (0-100) and how every factor counts.

    Unknown factors are left out. When fewer than MIN_KNOWN_LIMIT_FACTORS
    limit factors are known, no score is given.
    """
    limits = nutrient_factors(product, LIMIT_FACTORS, KIND_LIMIT)
    known_limits = len(limits)
    without_natural_sugars(product, limits)

    nova = nova_factor(product)
    if nova is not None:
        limits.append(nova)

    factors = limits + nutrient_factors(product, BONUS_FACTORS, KIND_BONUS)

    score: int | None = None
    status = STATUS_INSUFFICIENT_DATA
    if known_limits >= MIN_KNOWN_LIMIT_FACTORS:
        total = MAX_HEALTH_SCORE + sum(factor["points"] for factor in factors)
        score = round(max(0, min(total, MAX_HEALTH_SCORE)))
        status = STATUS_OK

    for factor in factors:
        factor["score"] = round(factor["score"])
        factor["points"] = round(factor["points"])

    return HealthScore(status=status, score=score, factors=factors)


def calculate_price_score(product: Product) -> PriceScore:
    """Version 1 has no reliable price source, so the price is not used yet."""
    return PriceScore(status=PRICE_STATUS_NOT_USED, score=None)


def combine_scores(health_score: int | None, price_score: int | None) -> int | None:
    """Combine the component scores with their weights; a missing one is left out."""
    if health_score is None:
        return None

    components = [(health_score, HEALTH_WEIGHT_IN_TOTAL)]
    if price_score is not None and PRICE_WEIGHT_IN_TOTAL > 0:
        components.append((price_score, PRICE_WEIGHT_IN_TOTAL))

    total_weight = sum(weight for _, weight in components)
    return round(sum(score * weight for score, weight in components) / total_weight)


def calculate_prep_score(product: Product) -> PrepScore:
    """The Prep-score of a product, including how it was built up."""
    health = calculate_health_score(product)
    price = calculate_price_score(product)

    return PrepScore(
        version=PREP_SCORE_VERSION,
        status=health["status"],
        total=combine_scores(health["score"], price["score"]),
        based_on_estimates=any(factor["estimated"] for factor in health["factors"]),
        health=health,
        price=price,
    )


def with_prep_score(product: Product) -> ScoredProduct:
    return ScoredProduct(**product.model_dump(), prep_score=calculate_prep_score(product))
