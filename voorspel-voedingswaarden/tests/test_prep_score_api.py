import unittest
from unittest.mock import patch

import requests
from fastapi import HTTPException

import prep_score_api
from prep_score_config import SEARCH_RESULT_LIMIT


def hit(code: str, sugars: float, missing_fiber: bool = False) -> dict:
    nutriments = {
        "carbohydrates_100g": 40,
        "energy-kcal_100g": 200,
        "fat_100g": 5,
        "fiber_100g": None if missing_fiber else 3,
        "proteins_100g": 8,
        "salt_100g": 0.2,
        "saturated-fat_100g": 1,
        "sodium_100g": 0.08,
        "sugars_100g": sugars,
    }
    return {"code": code, "product_name": f"Product {code}", "categories_tags": [], "nutriments": nutriments}


def no_estimates(products):
    return products


class SearchProductsTest(unittest.TestCase):
    def test_returns_at_most_the_limit_sorted_by_prep_score(self):
        hits = [hit(str(10000000 + index), sugars=index) for index in range(SEARCH_RESULT_LIMIT + 5)]

        with patch.object(prep_score_api, "search_food", return_value={"hits": hits}):
            results = prep_score_api.search_products(q="pasta")

        totals = [result["prep_score"]["total"] for result in results]
        self.assertEqual(len(results), SEARCH_RESULT_LIMIT)
        self.assertEqual(totals, sorted(totals, reverse=True))

    def test_estimates_missing_values_once_for_the_whole_batch(self):
        hits = [hit(str(10000000 + index), sugars=5, missing_fiber=True) for index in range(30)]

        with patch.object(prep_score_api, "search_food", return_value={"hits": hits}), \
                patch.object(prep_score_api, "predict_missing_values", side_effect=no_estimates) as predict:
            prep_score_api.search_products(q="pasta")

        predict.assert_called_once()
        self.assertEqual(len(predict.call_args.args[0]), 30)

    def test_open_food_facts_error_returns_502(self):
        with patch.object(prep_score_api, "search_food", side_effect=requests.ConnectionError("down")):
            with self.assertRaises(HTTPException) as context:
                prep_score_api.search_products(q="pasta")

        self.assertEqual(context.exception.status_code, 502)


class ProductByBarcodeTest(unittest.TestCase):
    def test_returns_product_with_prep_score(self):
        with patch.object(prep_score_api, "get_by_barcode", return_value={"hits": [hit("3017624010701", sugars=5)]}):
            result = prep_score_api.product_by_barcode(barcode="3017624010701")

        self.assertEqual(result["code"], "3017624010701")
        self.assertIn("total", result["prep_score"])

    def test_unknown_barcode_returns_404(self):
        with patch.object(prep_score_api, "get_by_barcode", return_value={"hits": []}):
            with self.assertRaises(HTTPException) as context:
                prep_score_api.product_by_barcode(barcode="4335619432321")

        self.assertEqual(context.exception.status_code, 404)

    def test_missing_values_are_estimated_with_training_data(self):
        with patch.object(prep_score_api, "get_by_barcode", return_value={"hits": [hit("3017624010701", sugars=5, missing_fiber=True)]}), \
                patch.object(prep_score_api, "search_food", return_value={"hits": [hit("10000000", sugars=5)]}) as search, \
                patch.object(prep_score_api, "predict_missing_values", side_effect=no_estimates) as predict:
            prep_score_api.product_by_barcode(barcode="3017624010701")

        search.assert_called_once()
        predict.assert_called_once()

    def test_open_food_facts_error_returns_502(self):
        with patch.object(prep_score_api, "get_by_barcode", side_effect=requests.Timeout("slow")):
            with self.assertRaises(HTTPException) as context:
                prep_score_api.product_by_barcode(barcode="3017624010701")

        self.assertEqual(context.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
