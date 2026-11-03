import unittest

from nutrition_service.nutrition.alternatives import find_alternatives
from nutrition_service.nutrition.config import (
    ALTERNATIVES_STATUS_NO_CATEGORY,
    ALTERNATIVES_STATUS_NO_SCORE,
    ALTERNATIVES_STATUS_NONE_FOUND,
    ALTERNATIVES_STATUS_OK,
)
from nutrition_service.nutrition.prep_score import calculate_prep_score
from nutrition_service.nutrition.schemas import Product
from tests.nutrition.test_search_router import hit

CATEGORIES = ["en:dairies", "en:yogurts", "en:plain-yogurts"]


def product(
    code: str,
    name: str,
    sugars: float,
    brand: str = "Merk",
    nova_group: int | None = None,
    estimated_fields: list[str] | None = None,
    **nutriments: float,
) -> Product:
    product_hit = hit(code, sugars=sugars)
    return Product.model_validate(
        {
            **product_hit,
            "product_name": name,
            "brands": [brand],
            "categories_tags": CATEGORIES,
            "nova_group": nova_group,
            "estimated_fields": estimated_fields or [],
            "nutriments": {**product_hit["nutriments"], **nutriments},
        }
    )


def scored(products: list[Product]) -> list[tuple[Product, dict]]:
    return [(item, calculate_prep_score(item)) for item in products]


class FindAlternativesTest(unittest.TestCase):
    def alternatives_for(
        self,
        original: Product,
        by_category: dict[str, list[Product]],
        limit: int = 3,
        known_categories: set[str] | None = None,
    ) -> dict:
        self.searched = []

        def candidates_in(category: str) -> list[Product]:
            self.searched.append(category)
            return by_category.get(category, [])

        return find_alternatives(
            original,
            calculate_prep_score(original),
            candidates_in,
            scored,
            limit,
            known_categories,
        )

    def test_suggests_clearly_better_products_from_the_most_specific_category(self):
        original = product("1", "Halfvolle yoghurt", sugars=15)
        better = product("2", "Halfvolle yoghurt light", sugars=4, brand="Ander")

        result = self.alternatives_for(original, {"en:plain-yogurts": [better]}, limit=1)

        self.assertEqual(result["status"], ALTERNATIVES_STATUS_OK)
        self.assertEqual(self.searched, ["en:plain-yogurts"])
        alternative = result["alternatives"][0]
        self.assertEqual(alternative["code"], "2")
        self.assertEqual(alternative["comparison"]["category"], "en:plain-yogurts")
        self.assertGreaterEqual(alternative["comparison"]["score_difference"], 10)
        self.assertEqual(alternative["comparison"]["reasons"][0]["key"], "sugars")
        self.assertGreater(alternative["comparison"]["reasons"][0]["points_difference"], 0)

    def test_reason_carries_the_note_that_explains_it(self):
        original = product("1", "Halfvolle yoghurt", sugars=6, nova_group=4)
        unprocessed = product("2", "Volle yoghurt", sugars=12, brand="Ander", nova_group=1)

        result = self.alternatives_for(original, {"en:plain-yogurts": [unprocessed]}, limit=1)

        reasons = {reason["key"]: reason for reason in result["alternatives"][0]["comparison"]["reasons"]}
        self.assertEqual(reasons["sugars"]["note"], "natural_sugars")
        self.assertIsNone(reasons["nova"]["note"])

    def test_skips_the_same_product_duplicates_and_small_improvements(self):
        original = product("1", "Halfvolle yoghurt", sugars=15)
        candidates = [
            product("1", "Halfvolle yoghurt", sugars=4),
            product("3", "Halfvolle yoghurt", sugars=4),
            product("4", "Yoghurt bijna even zoet", sugars=14, brand="Ander"),
        ]

        result = self.alternatives_for(original, {"en:plain-yogurts": candidates})

        self.assertEqual(result["status"], ALTERNATIVES_STATUS_NONE_FOUND)
        self.assertEqual(result["alternatives"], [])

    def test_ranks_the_most_alike_product_before_the_highest_score(self):
        original = product("1", "Halfvolle yoghurt", sugars=15)
        candidates = [
            product("2", "Kwark naturel", sugars=1, brand="A"),
            product("3", "Halfvolle yoghurt", sugars=6, brand="B"),
        ]

        result = self.alternatives_for(original, {"en:plain-yogurts": candidates})

        self.assertEqual([item["code"] for item in result["alternatives"]], ["3", "2"])

    def test_an_estimated_value_is_never_the_only_reason(self):
        original = product(
            "1", "Halfvolle yoghurt", sugars=6, nova_group=4, estimated_fields=["nova_group"]
        )
        only_less_processed = product("2", "Volle yoghurt", sugars=6, brand="A", nova_group=1)

        result = self.alternatives_for(original, {"en:plain-yogurts": [only_less_processed]})

        self.assertEqual(result["status"], ALTERNATIVES_STATUS_NONE_FOUND)

    def test_a_known_improvement_still_counts_next_to_an_estimate(self):
        original = product(
            "1", "Halfvolle yoghurt", sugars=18, nova_group=4, estimated_fields=["nova_group"]
        )
        less_sugar = product("2", "Volle yoghurt", sugars=4, brand="A", nova_group=1)

        result = self.alternatives_for(original, {"en:plain-yogurts": [less_sugar]})

        self.assertEqual([item["code"] for item in result["alternatives"]], ["2"])

    def test_ranks_the_closest_nutrient_profile_first_when_names_are_alike(self):
        original = product("1", "Yoghurt", sugars=15, **{"proteins_100g": 4})
        # Comparable products that are not better still set the spread of the category.
        not_better = [
            product(str(10 + index), "Yoghurt", sugars=14, brand=f"C{index}", **{"proteins_100g": 4 + index / 4})
            for index in range(6)
        ]
        candidates = [
            product("2", "Yoghurt naturel", sugars=4, brand="A", **{"proteins_100g": 12}),
            product("3", "Yoghurt naturel", sugars=4, brand="B", **{"proteins_100g": 4}),
            *not_better,
        ]

        result = self.alternatives_for(original, {"en:plain-yogurts": candidates})

        self.assertEqual([item["code"] for item in result["alternatives"]], ["3", "2"])
        closest = result["alternatives"][0]["comparison"]
        self.assertGreater(closest["profile_similarity"], result["alternatives"][1]["comparison"]["profile_similarity"])
        self.assertEqual(closest["name_similarity"], result["alternatives"][1]["comparison"]["name_similarity"])

    def test_same_name_without_a_brand_counts_as_the_same_product(self):
        original = product("1", "Chocomel", sugars=15)
        candidates = [
            product("2", "Chocomel", sugars=4, brand=""),
            product("3", "Chocomel", sugars=4, brand="Ander merk"),
        ]

        result = self.alternatives_for(original, {"en:plain-yogurts": candidates})

        self.assertEqual([item["code"] for item in result["alternatives"]], ["3"])

    def test_skips_category_tags_that_are_not_in_the_taxonomy(self):
        original = product("1", "Halfvolle yoghurt", sugars=15)

        self.alternatives_for(
            original, {}, known_categories={"en:dairies", "en:yogurts"}
        )

        self.assertEqual(self.searched, ["en:yogurts", "en:dairies"])

    def test_widens_to_the_next_broader_category_but_no_further(self):
        original = product("1", "Halfvolle yoghurt", sugars=15)
        by_category = {
            "en:plain-yogurts": [product("2", "Yoghurt naturel", sugars=4, brand="A")],
            "en:yogurts": [product("3", "Yoghurt mild", sugars=4, brand="B")],
            "en:dairies": [product("4", "Melk", sugars=4, brand="C")],
        }

        result = self.alternatives_for(original, by_category, limit=3)

        self.assertEqual(self.searched, ["en:plain-yogurts", "en:yogurts"])
        self.assertEqual(
            [item["comparison"]["category"] for item in result["alternatives"]],
            ["en:plain-yogurts", "en:yogurts"],
        )

    def test_skips_products_that_miss_a_penalty_the_original_has(self):
        original = product("1", "Halfvolle yoghurt", sugars=4, nova_group=4)
        unknown_processing = product("2", "Yoghurt naturel", sugars=4, brand="A")

        result = self.alternatives_for(
            original, {"en:plain-yogurts": [unknown_processing]}
        )

        self.assertEqual(result["status"], ALTERNATIVES_STATUS_NONE_FOUND)

    def test_product_without_score_gets_no_alternatives(self):
        original = Product.model_validate(
            {"code": "1", "product_name": "Onbekend", "categories_tags": CATEGORIES}
        )

        result = self.alternatives_for(original, {})

        self.assertEqual(result["status"], ALTERNATIVES_STATUS_NO_SCORE)
        self.assertEqual(self.searched, [])

    def test_product_without_category_gets_no_alternatives(self):
        original = product("1", "Halfvolle yoghurt", sugars=15).model_copy(
            update={"categories_tags": []}
        )

        result = self.alternatives_for(original, {})

        self.assertEqual(result["status"], ALTERNATIVES_STATUS_NO_CATEGORY)
        self.assertEqual(self.searched, [])


if __name__ == "__main__":
    unittest.main()
