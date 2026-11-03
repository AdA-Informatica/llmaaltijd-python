import unittest
from unittest.mock import patch

import requests
from fastapi import HTTPException

from nutrition_service.nutrition import search_router
from nutrition_service.nutrition.config import SEARCH_RESULT_LIMIT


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
    return {
        "code": code,
        "product_name": f"Product {code}",
        "categories_tags": [],
        "nutriments": nutriments,
    }


def no_estimates(products):
    return products


class SearchProductsTest(unittest.TestCase):
    def test_returns_at_most_the_limit_sorted_by_prep_score(self):
        hits = [
            hit(str(10000000 + index), sugars=index)
            for index in range(SEARCH_RESULT_LIMIT + 5)
        ]

        with patch.object(search_router, "search_food", return_value={"hits": hits}):
            results = search_router.search_products(q="pasta")

        totals = [result["prep_score"]["total"] for result in results]
        self.assertEqual(len(results), SEARCH_RESULT_LIMIT)
        self.assertEqual(totals, sorted(totals, reverse=True))

    def test_estimates_missing_values_once_for_the_whole_batch(self):
        hits = [
            hit(str(10000000 + index), sugars=5, missing_fiber=True)
            for index in range(30)
        ]

        with (
            patch.object(search_router, "search_food", return_value={"hits": hits}),
            patch.object(
                search_router, "predict_missing_values", side_effect=no_estimates
            ) as predict,
        ):
            search_router.search_products(q="pasta")

        predict.assert_called_once()
        self.assertEqual(len(predict.call_args.args[0]), 30)

    def test_missing_nova_group_is_estimated_so_it_costs_the_same_as_on_the_product_page(self):
        hits = [
            {**hit(str(10000000 + index), sugars=5), "product_name": "Chocolademelk", "nova_group": 4}
            for index in range(3)
        ]
        hits.append({**hit("20000000", sugars=5), "product_name": "Chocolademelk", "nova_group": None})

        with patch.object(search_router, "search_food", return_value={"hits": hits}):
            results = {result["code"]: result for result in search_router.search_products(q="chocomel")}

        estimated = results["20000000"]
        self.assertEqual(estimated["nova_group"], 4)
        self.assertIn("nova_group", estimated["estimated_fields"])
        self.assertEqual(estimated["prep_score"]["total"], results["10000000"]["prep_score"]["total"])

    def test_nova_group_stays_unknown_when_no_result_has_one(self):
        hits = [hit("10000000", sugars=5), hit("10000001", sugars=5)]

        with patch.object(search_router, "search_food", return_value={"hits": hits}):
            results = search_router.search_products(q="pasta")

        self.assertTrue(all(result["nova_group"] is None for result in results))

    def test_open_food_facts_error_returns_502(self):
        with patch.object(
            search_router, "search_food", side_effect=requests.ConnectionError("down")
        ):
            with self.assertRaises(HTTPException) as context:
                search_router.search_products(q="pasta")

        self.assertEqual(context.exception.status_code, 502)


if __name__ == "__main__":
    unittest.main()
