"""The Prep-score (health score version 1.1)."""

from nutrition_service.models import HealthScore, Product
from nutrition_service.scoring import (
    calculate_health_score,
    calculate_prep_score,
    combine_scores,
    linear_score,
)


def product(
    values: dict[str, float],
    nova_group: int | None = None,
    estimated: list[str] | None = None,
    categories: list[str] | None = None,
) -> Product:
    return Product(
        code="1",
        nutriments={key.replace("__", "-"): value for key, value in values.items()},
        nova_group=nova_group,
        estimated_fields=estimated or [],
        categories_tags=categories or [],
    )


NUTELLA = {
    "carbohydrates_100g": 57.5,
    "energy__kcal_100g": 539,
    "fat_100g": 30.9,
    "fiber_100g": 0.01,
    "proteins_100g": 6.3,
    "salt_100g": 0.1075,
    "saturated__fat_100g": 10.6,
    "sugars_100g": 56.3,
}
APPLE = {
    "energy__kcal_100g": 52,
    "fiber_100g": 2.4,
    "proteins_100g": 0.3,
    "salt_100g": 0,
    "saturated__fat_100g": 0.03,
    "sugars_100g": 10.4,
}


def points(score: HealthScore) -> dict[str, float]:
    return {factor["key"]: factor["points"] for factor in score["factors"]}


def test_linear_score_runs_from_worst_to_best_and_is_clamped() -> None:
    assert linear_score(5, best=5, worst=22.5) == 100
    assert linear_score(22.5, best=5, worst=22.5) == 0
    assert linear_score(13.75, best=5, worst=22.5) == 50
    assert linear_score(50, best=5, worst=22.5) == 0


def test_nutella_scores_lowest_and_an_apple_highest() -> None:
    assert calculate_health_score(product(NUTELLA, nova_group=4))["score"] == 0
    assert calculate_health_score(product(APPLE, nova_group=1))["score"] == 100


def test_sugars_of_unprocessed_products_cost_no_points() -> None:
    score = calculate_health_score(product(NUTELLA, nova_group=1))

    sugars = next(factor for factor in score["factors"] if factor["key"] == "sugars")
    assert sugars["points"] == 0
    assert sugars["note"] == "natural_sugars"


def test_processing_costs_more_points_per_nova_group() -> None:
    nova_points = [points(calculate_health_score(product(APPLE, nova_group=group)))["nova"] for group in (1, 2, 3, 4)]

    assert nova_points == sorted(nova_points, reverse=True)
    assert nova_points[-1] == -30


def test_drinks_are_judged_stricter_than_food() -> None:
    cola = {"energy__kcal_100g": 42, "salt_100g": 0, "saturated__fat_100g": 0, "sugars_100g": 10.6}

    food = calculate_health_score(product(cola))["score"]
    drink = calculate_health_score(product(cola, categories=["en:beverages"]))["score"]

    assert drink is not None and food is not None and drink < food


def test_too_few_known_limit_factors_give_no_score() -> None:
    score = calculate_prep_score(product({"sugars_100g": 5, "fiber_100g": 3}))

    assert score["total"] is None
    assert score["status"] == "insufficient_data"


def test_estimated_values_are_marked_on_their_factor_and_the_score() -> None:
    score = calculate_prep_score(product(APPLE, estimated=["sugars_100g"]))

    estimated = {factor["key"]: factor["estimated"] for factor in score["health"]["factors"]}
    assert estimated["sugars"] is True and estimated["salt"] is False
    assert score["based_on_estimates"] is True


def test_price_does_not_count_yet() -> None:
    assert combine_scores(80, None) == 80
    assert combine_scores(80, 20) == 80
    assert combine_scores(None, 50) is None
    assert calculate_prep_score(product(APPLE))["price"]["status"] == "not_used"
