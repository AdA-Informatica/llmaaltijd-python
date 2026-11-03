import unittest

from nutrition_service.nutrition.config import (
    BEVERAGE_CATEGORY,
    KIND_BONUS,
    KIND_LIMIT,
    NATURAL_SUGARS_NOTE,
    STATUS_INSUFFICIENT_DATA,
    STATUS_OK,
)
from nutrition_service.nutrition.health_score import (
    calculate_health_score,
    linear_score,
)
from nutrition_service.nutrition.schemas import Product


def make_product(
    nutriments: dict,
    estimated_fields: list[str] | None = None,
    nova_group: int | None = None,
    categories_tags: list[str] | None = None,
) -> Product:
    return Product(
        code="3017624010701",
        product_name="Test product",
        nutriments=nutriments,
        estimated_fields=estimated_fields or [],
        nova_group=nova_group,
        categories_tags=categories_tags or [],
    )


def points_by_key(result: dict) -> dict:
    return {factor["key"]: factor["points"] for factor in result["factors"]}


NUTELLA_NUTRIMENTS = {
    "carbohydrates_100g": 57.5,
    "energy-kcal_100g": 539,
    "fat_100g": 30.9,
    "fiber_100g": 0.01,
    "proteins_100g": 6.3,
    "salt_100g": 0.1075,
    "saturated-fat_100g": 10.6,
    "sodium_100g": 0.043,
    "sugars_100g": 56.3,
}

APPLE_NUTRIMENTS = {
    "energy-kcal_100g": 52,
    "fiber_100g": 2.4,
    "proteins_100g": 0.3,
    "salt_100g": 0,
    "saturated-fat_100g": 0.03,
    "sugars_100g": 10.4,
    "fruits-vegetables-legumes-estimate-from-ingredients_100g": 100,
}

COLA_NUTRIMENTS = {
    "energy-kcal_100g": 42,
    "proteins_100g": 0,
    "salt_100g": 0,
    "saturated-fat_100g": 0,
    "sugars_100g": 10.6,
}


class LinearScoreTest(unittest.TestCase):
    def test_best_value_gives_full_score(self):
        self.assertEqual(linear_score(5.0, best=5.0, worst=22.5), 100)

    def test_worst_value_gives_zero(self):
        self.assertEqual(linear_score(22.5, best=5.0, worst=22.5), 0)

    def test_value_halfway_gives_half_score(self):
        self.assertAlmostEqual(linear_score(13.75, best=5.0, worst=22.5), 50)

    def test_values_outside_the_range_are_clamped(self):
        self.assertEqual(linear_score(80.0, best=5.0, worst=22.5), 0)
        self.assertEqual(linear_score(0.0, best=5.0, worst=22.5), 100)

    def test_higher_is_better_when_best_is_higher_than_worst(self):
        self.assertAlmostEqual(linear_score(3.0, best=6.0, worst=0.0), 50)


class HealthScoreTest(unittest.TestCase):
    def test_nutella_gets_the_lowest_score(self):
        result = calculate_health_score(
            make_product(NUTELLA_NUTRIMENTS, nova_group=4)
        )

        self.assertEqual(result["status"], STATUS_OK)
        self.assertEqual(result["score"], 0)
        points = points_by_key(result)
        self.assertEqual(points["sugars"], -50)
        self.assertEqual(points["salt"], 0)
        self.assertEqual(points["nova"], -30)

    def test_apple_gets_the_full_score(self):
        result = calculate_health_score(make_product(APPLE_NUTRIMENTS, nova_group=1))

        self.assertEqual(result["score"], 100)

    def test_sugars_of_unprocessed_products_cost_no_points(self):
        result = calculate_health_score(make_product(APPLE_NUTRIMENTS, nova_group=1))

        sugars = next(f for f in result["factors"] if f["key"] == "sugars")
        self.assertEqual(sugars["points"], 0)
        self.assertEqual(sugars["note"], NATURAL_SUGARS_NOTE)

    def test_sugars_count_when_the_product_is_processed(self):
        result = calculate_health_score(make_product(APPLE_NUTRIMENTS, nova_group=4))

        sugars = next(f for f in result["factors"] if f["key"] == "sugars")
        self.assertLess(sugars["points"], 0)
        self.assertIsNone(sugars["note"])

    def test_processing_costs_more_points_per_nova_group(self):
        points = [
            points_by_key(
                calculate_health_score(make_product(APPLE_NUTRIMENTS, nova_group=group))
            )["nova"]
            for group in (1, 2, 3, 4)
        ]

        self.assertEqual(points, [0, -10, -20, -30])

    def test_unknown_nova_group_is_left_out(self):
        result = calculate_health_score(make_product(APPLE_NUTRIMENTS))

        self.assertNotIn("nova", points_by_key(result))

    def test_estimated_nova_group_is_marked(self):
        result = calculate_health_score(
            make_product(
                APPLE_NUTRIMENTS, estimated_fields=["nova_group"], nova_group=1
            )
        )

        nova = next(f for f in result["factors"] if f["key"] == "nova")
        self.assertTrue(nova["estimated"])

    def test_sugary_drink_gets_a_low_score(self):
        result = calculate_health_score(
            make_product(
                COLA_NUTRIMENTS, nova_group=4, categories_tags=[BEVERAGE_CATEGORY]
            )
        )

        self.assertLess(result["score"], 40)

    def test_drinks_are_judged_stricter_than_food(self):
        food = calculate_health_score(make_product(COLA_NUTRIMENTS))
        drink = calculate_health_score(
            make_product(COLA_NUTRIMENTS, categories_tags=[BEVERAGE_CATEGORY])
        )

        self.assertLess(drink["score"], food["score"])

    def test_bonus_factors_only_add_points(self):
        result = calculate_health_score(make_product(APPLE_NUTRIMENTS, nova_group=1))

        kinds = {f["key"]: f["kind"] for f in result["factors"]}
        points = points_by_key(result)
        self.assertEqual(kinds["protein_energy_ratio"], KIND_BONUS)
        self.assertEqual(points["protein_energy_ratio"], 0)
        self.assertEqual(points["fruits_vegetables_legumes"], 20)
        self.assertEqual(kinds["sugars"], KIND_LIMIT)

    def test_score_stays_between_0_and_100(self):
        result = calculate_health_score(
            make_product(
                {
                    "energy-kcal_100g": 900,
                    "sugars_100g": 90,
                    "saturated-fat_100g": 50,
                    "salt_100g": 10,
                },
                nova_group=4,
            )
        )

        self.assertEqual(result["score"], 0)

    def test_protein_is_expressed_as_percentage_of_energy(self):
        result = calculate_health_score(make_product(NUTELLA_NUTRIMENTS))

        ratio = next(
            factor
            for factor in result["factors"]
            if factor["key"] == "protein_energy_ratio"
        )
        self.assertAlmostEqual(ratio["value"], 4.68)

    def test_healthy_product_gets_a_high_score(self):
        result = calculate_health_score(
            make_product(
                {
                    "energy-kcal_100g": 90,
                    "proteins_100g": 10,
                    "sugars_100g": 3,
                    "saturated-fat_100g": 0.5,
                    "salt_100g": 0.1,
                    "fiber_100g": 6,
                }
            )
        )

        self.assertEqual(result["score"], 100)

    def test_unknown_factors_are_left_out_and_weights_redistributed(self):
        result = calculate_health_score(
            make_product(
                {
                    "energy-kcal_100g": 90,
                    "sugars_100g": 3,
                    "saturated-fat_100g": 0.5,
                    "salt_100g": 0.1,
                }
            )
        )

        self.assertEqual(result["status"], STATUS_OK)
        self.assertEqual(result["score"], 100)
        self.assertEqual(len(result["factors"]), 4)

    def test_too_few_known_factors_gives_no_score(self):
        result = calculate_health_score(
            make_product(
                {
                    "sugars_100g": 3,
                    "salt_100g": 0.1,
                    "fiber_100g": 6,
                }
            )
        )

        self.assertEqual(result["status"], STATUS_INSUFFICIENT_DATA)
        self.assertIsNone(result["score"])

    def test_protein_ratio_is_unknown_without_energy(self):
        result = calculate_health_score(
            make_product(
                {
                    "energy-kcal_100g": 0,
                    "proteins_100g": 10,
                    "sugars_100g": 3,
                    "saturated-fat_100g": 0.5,
                    "salt_100g": 0.1,
                }
            )
        )

        keys = [factor["key"] for factor in result["factors"]]
        self.assertNotIn("protein_energy_ratio", keys)

    def test_estimated_values_are_marked(self):
        result = calculate_health_score(
            make_product(
                NUTELLA_NUTRIMENTS, estimated_fields=["fiber_100g", "energy-kcal_100g"]
            )
        )

        estimated = {factor["key"]: factor["estimated"] for factor in result["factors"]}
        self.assertTrue(estimated["fiber"])
        self.assertTrue(estimated["energy"])
        self.assertTrue(estimated["protein_energy_ratio"])
        self.assertFalse(estimated["sugars"])


if __name__ == "__main__":
    unittest.main()
