import unittest
from unittest.mock import patch

import requests
from fastapi import HTTPException

from nutrition_service.nutrition import router
from tests.nutrition.test_search_router import hit, no_estimates


class BarcodeTest(unittest.TestCase):
    def test_returns_product_with_prep_score(self):
        with patch.object(
            router,
            "get_by_barcode",
            return_value={"hits": [hit("3017624010701", sugars=5)]},
        ):
            result = router.barcode(barcode="3017624010701")

        self.assertEqual(result["code"], "3017624010701")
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
                    "hits": [hit("3017624010701", sugars=5, missing_fiber=True)]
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


if __name__ == "__main__":
    unittest.main()
