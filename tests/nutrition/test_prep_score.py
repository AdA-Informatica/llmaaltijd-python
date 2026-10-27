import unittest
from unittest.mock import patch

from nutrition_service.nutrition import prep_score
from nutrition_service.nutrition.config import (
    PREP_SCORE_VERSION,
    PRICE_STATUS_NOT_USED,
    STATUS_INSUFFICIENT_DATA,
)
from nutrition_service.nutrition.prep_score import calculate_prep_score, combine_scores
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


HEALTHY_NUTRIMENTS = {
    "energy-kcal_100g": 90,
    "proteins_100g": 10,
    "sugars_100g": 3,
    "saturated-fat_100g": 0.5,
    "salt_100g": 0.1,
    "fiber_100g": 6,
}


class PrepScoreTest(unittest.TestCase):
    def test_total_equals_health_score_while_price_is_not_used(self):
        result = calculate_prep_score(make_product(HEALTHY_NUTRIMENTS))

        self.assertEqual(result["version"], PREP_SCORE_VERSION)
        self.assertEqual(result["total"], result["health"]["score"])
        self.assertEqual(
            result["price"], {"status": PRICE_STATUS_NOT_USED, "score": None}
        )

    def test_based_on_estimates_when_a_factor_is_estimated(self):
        result = calculate_prep_score(
            make_product(HEALTHY_NUTRIMENTS, estimated_fields=["fiber_100g"])
        )

        self.assertTrue(result["based_on_estimates"])

    def test_not_based_on_estimates_without_estimated_factors(self):
        result = calculate_prep_score(make_product(HEALTHY_NUTRIMENTS))

        self.assertFalse(result["based_on_estimates"])

    def test_no_total_with_insufficient_data(self):
        result = calculate_prep_score(make_product({"sugars_100g": 3}))

        self.assertEqual(result["status"], STATUS_INSUFFICIENT_DATA)
        self.assertIsNone(result["total"])


class CombineScoresTest(unittest.TestCase):
    def test_price_is_ignored_while_its_weight_is_zero(self):
        self.assertEqual(combine_scores(80, 20), 80)

    def test_price_counts_once_it_has_a_weight(self):
        with (
            patch.object(prep_score, "HEALTH_WEIGHT_IN_TOTAL", 0.7),
            patch.object(prep_score, "PRICE_WEIGHT_IN_TOTAL", 0.3),
        ):
            self.assertEqual(combine_scores(80, 20), 62)

    def test_missing_price_falls_back_to_health_only(self):
        with (
            patch.object(prep_score, "HEALTH_WEIGHT_IN_TOTAL", 0.7),
            patch.object(prep_score, "PRICE_WEIGHT_IN_TOTAL", 0.3),
        ):
            self.assertEqual(combine_scores(80, None), 80)

    def test_no_health_score_gives_no_total(self):
        self.assertIsNone(combine_scores(None, 50))


if __name__ == "__main__":
    unittest.main()
