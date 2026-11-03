"""A fake Open Food Facts for the tests: products are dicts in memory."""

from typing import Any

from nutrition_service.open_food_facts import OpenFoodFactsError, RawProduct


def raw_product(
    code: str,
    name: str = "",
    *,
    sugars: float = 5,
    brand: str = "Merk",
    categories: list[str] | None = None,
    nova_group: int | None = None,
    **nutriments: Any,
) -> RawProduct:
    """A raw product as Open Food Facts sends it, with plausible defaults."""
    values: dict[str, Any] = {
        "carbohydrates_100g": 40,
        "energy-kcal_100g": 200,
        "fat_100g": 5,
        "fiber_100g": 3,
        "proteins_100g": 8,
        "salt_100g": 0.2,
        "saturated-fat_100g": 1,
        "sugars_100g": sugars,
        **{key.replace("__", "-"): value for key, value in nutriments.items()},
    }
    return {
        "code": code,
        "product_name": name or f"Product {code}",
        "brands": [brand],
        "categories_tags": categories if categories is not None else ["en:dairies", "en:yogurts"],
        "nova_group": nova_group,
        "nutriments": values,
    }


class FakeOpenFoodFacts:
    def __init__(
        self,
        products: list[RawProduct] | None = None,
        *,
        searches: dict[str, list[RawProduct]] | None = None,
        categories: dict[str, list[RawProduct]] | None = None,
        names: dict[str, str] | None = None,
        fail: bool = False,
    ) -> None:
        self.catalog = {str(product["code"]): product for product in products or []}
        self.searches = searches or {}
        self.categories = categories or {}
        self.names = names or {}
        self.fail = fail
        self.fail_taxonomy = False
        self.searched: list[str] = []

    def product(self, barcode: str) -> RawProduct | None:
        self._maybe_fail()
        return self.catalog.get(barcode)

    def products(self, barcodes: list[str]) -> dict[str, RawProduct]:
        return {barcode: product for barcode in barcodes if (product := self.product(barcode)) is not None}

    def search(self, query: str, category: str = "") -> list[RawProduct]:
        self._maybe_fail()
        self.searched.append(f"{query} [{category}]" if category else query)
        return self.searches.get(query, [])

    def search_category(self, category: str) -> list[RawProduct]:
        self._maybe_fail()
        self.searched.append(category)
        return self.categories.get(category, [])

    def taxonomy_names(self, tag_type: str, tags: list[str]) -> dict[str, str]:
        self._maybe_fail()
        if self.fail_taxonomy:
            raise OpenFoodFactsError("Could not reach Open Food Facts: taxonomy down")
        return {tag: self.names[tag] for tag in tags if tag in self.names}

    def _maybe_fail(self) -> None:
        if self.fail:
            raise OpenFoodFactsError("Could not reach Open Food Facts: down")
