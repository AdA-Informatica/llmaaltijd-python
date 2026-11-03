import unittest
from unittest.mock import patch

import requests
from fastapi import HTTPException

from nutrition_service.nutrition import router
from tests.nutrition.test_search_router import hit, no_estimates


class WithoutServingLookup(unittest.TestCase):
    """Serving sizes come from a second Open Food Facts call; tests skip it."""

    def setUp(self):
        serving = patch.object(router, "get_serving", return_value={})
        self.get_serving = serving.start()
        self.addCleanup(serving.stop)


def nova_hit(code: str, name: str, nova_group: int | None) -> dict:
    return {**hit(code, sugars=5), "product_name": name, "nova_group": nova_group}


class BarcodeTest(WithoutServingLookup):
    def test_returns_product_with_prep_score(self):
        with patch.object(
            router,
            "get_by_barcode",
            return_value={"hits": [nova_hit("3017624010701", "Nutella", 4)]},
        ):
            result = router.barcode(barcode="3017624010701")

        self.assertEqual(result["code"], "3017624010701")
        self.assertIn("total", result["prep_score"])

    def test_serving_size_is_added_from_the_product_api(self):
        self.get_serving.return_value = {
            "serving_size": "1 portion (150 g)",
            "serving_quantity": "150",
        }

        with patch.object(
            router,
            "get_by_barcode",
            return_value={"hits": [nova_hit("3017624010701", "Yoghurt", 1)]},
        ):
            result = router.barcode(barcode="3017624010701")

        self.get_serving.assert_called_once_with("3017624010701")
        self.assertEqual(result["serving_size"], "1 portion (150 g)")
        self.assertEqual(result["serving_quantity"], 150.0)

    def test_unusable_or_unreachable_serving_size_is_left_empty(self):
        for serving in ({"serving_quantity": "a bowl"}, requests.Timeout("slow")):
            if isinstance(serving, Exception):
                self.get_serving.side_effect = serving
            else:
                self.get_serving.return_value = serving

            with patch.object(
                router,
                "get_by_barcode",
                return_value={"hits": [nova_hit("3017624010701", "Yoghurt", 1)]},
            ):
                result = router.barcode(barcode="3017624010701")

            self.assertIsNone(result["serving_quantity"])
            self.assertIn("total", result["prep_score"])

    def test_unknown_barcode_returns_404(self):
        with patch.object(router, "get_by_barcode", return_value={"hits": []}):
            with self.assertRaises(HTTPException) as context:
                router.barcode(barcode="4335619432321")

        self.assertEqual(context.exception.status_code, 404)

    def test_missing_values_are_estimated_with_training_data(self):
        with (
            patch.object(
                router,
                "get_by_barcode",
                return_value={
                    "hits": [
                        {
                            **hit("3017624010701", sugars=5, missing_fiber=True),
                            "nova_group": 4,
                        }
                    ]
                },
            ),
            patch.object(
                router,
                "search_food",
                return_value={"hits": [hit("10000000", sugars=5)]},
            ) as search,
            patch.object(
                router, "predict_missing_values", side_effect=no_estimates
            ) as predict,
        ):
            router.barcode(barcode="3017624010701")

        search.assert_called_once()
        predict.assert_called_once()

    def test_open_food_facts_error_returns_502(self):
        with patch.object(
            router, "get_by_barcode", side_effect=requests.Timeout("slow")
        ):
            with self.assertRaises(HTTPException) as context:
                router.barcode(barcode="3017624010701")

        self.assertEqual(context.exception.status_code, 502)


class BarcodeNovaGroupTest(WithoutServingLookup):
    def barcode_with_similar(self, product: dict, similar: list[dict]) -> dict:
        with (
            patch.object(router, "get_by_barcode", return_value={"hits": [product]}),
            patch.object(
                router, "search_food", return_value={"hits": similar}
            ) as search,
        ):
            result = router.barcode(barcode=product["code"])

        self.search = search
        return result

    def test_known_nova_group_is_returned_as_is(self):
        result = self.barcode_with_similar(nova_hit("3017624010701", "Nutella", 4), [])

        self.assertEqual(result["nova_group"], 4)
        self.assertNotIn("nova_group", result["estimated_fields"])
        self.search.assert_not_called()

    def test_missing_nova_group_is_estimated_from_similar_products(self):
        similar = [
            nova_hit("10000000", "Hazelnut spread", 4),
            nova_hit("10000001", "Chocolate hazelnut spread", 4),
        ]

        result = self.barcode_with_similar(
            nova_hit("3017624010701", "Nutella hazelnut spread", None), similar
        )

        self.assertEqual(result["nova_group"], 4)
        self.assertIn("nova_group", result["estimated_fields"])

    def test_estimate_uses_only_products_with_a_nova_group(self):
        similar = [
            nova_hit("10000000", "Plain rice", 1),
            nova_hit("10000001", "Chocolate spread", 4),
            nova_hit("10000002", "Rice without group", None),
        ]

        result = self.barcode_with_similar(
            nova_hit("3017624010701", "Chocolate spread", None), similar
        )

        self.assertIn(result["nova_group"], [1, 4])
        self.assertIn("nova_group", result["estimated_fields"])

    def test_nova_group_stays_unknown_without_similar_products(self):
        result = self.barcode_with_similar(
            nova_hit("3017624010701", "Nutella", None),
            [nova_hit("10000000", "Other product", None)],
        )

        self.assertIsNone(result["nova_group"])
        self.assertNotIn("nova_group", result["estimated_fields"])

    def test_open_food_facts_error_keeps_product_without_nova_group(self):
        with (
            patch.object(
                router,
                "get_by_barcode",
                return_value={"hits": [nova_hit("3017624010701", "Nutella", None)]},
            ),
            patch.object(
                router, "search_food", side_effect=requests.Timeout("slow")
            ),
        ):
            result = router.barcode(barcode="3017624010701")

        self.assertIsNone(result["nova_group"])
        self.assertIn("total", result["prep_score"])


if __name__ == "__main__":
    unittest.main()
