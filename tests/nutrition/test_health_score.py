import unittest

from nutrition_service.nutrition.config import STATUS_INSUFFICIENT_DATA, STATUS_OK
from nutrition_service.nutrition.health_score import (
    calculate_health_score,
    linear_score,
)
from nutrition_service.nutrition.schemas import Product


def make_product(
    nutriments: dict, estimated_fields: list[str] | None = None
) -> Product:
    return Product(
        code="3017624010701",
        product_name="Test product",
        nutriments=nutriments,
        estimated_fields=estimated_fields or [],
    )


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
    def test_nutella_only_scores_on_salt(self):
        result = calculate_health_score(make_product(NUTELLA_NUTRIMENTS))

        self.assertEqual(result["status"], STATUS_OK)
        self.assertEqual(result["score"], 15)
        scores = {factor["key"]: factor["score"] for factor in result["factors"]}
        self.assertEqual(scores["salt"], 100)
        self.assertEqual(scores["sugars"], 0)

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
