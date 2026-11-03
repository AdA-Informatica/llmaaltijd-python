"""Turns raw Open Food Facts data into checked products.

Open Food Facts is crowdsourced, so a value is only used when it is possible:

1. Units are normalized: energy given only in kJ is converted to kcal, and
   salt and sodium are derived from each other (salt = 2.5 × sodium).
2. Every value must be within its physical range (0-100 g per 100 g,
   0-900 kcal per 100 g).
3. Values must agree with each other: sugars within carbohydrates, saturated
   fat within fat, the macronutrients together at most about 100 g, and the
   energy close to what the macronutrients provide (Atwater factors).

A value that fails is dropped and listed in `rejected_fields`, so it never
reaches training, scoring or the screen as if it were measured; the
estimators then treat it like any other missing value.
"""

import math
from typing import Any

from nutrition_service.config import (
    ATWATER_KCAL,
    ENERGY_KEY,
    ENERGY_KJ_KEY,
    FRUITS_VEGETABLES_KEY,
    KJ_PER_KCAL,
    MAX_ENERGY_DEVIATION_KCAL,
    MAX_ENERGY_DEVIATION_SHARE,
    MAX_GRAMS_PER_100G,
    MAX_KCAL_PER_100G,
    MAX_MACRONUTRIENT_SUM,
    NUTRIENT_KEYS,
    PART_OF_WHOLE_TOLERANCE,
    SALT_PER_SODIUM,
)
from nutrition_service.models import Product
from nutrition_service.open_food_facts import RawProduct

ENERGY_KCAL = "energy-kcal_100g"
MACRONUTRIENTS = ("carbohydrates_100g", "fat_100g", "proteins_100g", "fiber_100g", "salt_100g")
# (part, whole): the part can't weigh more than the whole.
PARTS_OF_WHOLES = (("sugars_100g", "carbohydrates_100g"), ("saturated-fat_100g", "fat_100g"))


def number(value: Any) -> float | None:
    """A finite number, or None for anything else (text, empty, NaN)."""
    if isinstance(value, bool):
        return None
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def read_nutriments(raw: dict[str, Any]) -> dict[str, float | None]:
    """The nutrients per 100 g, with energy in kcal and salt and sodium both filled."""
    nutriments: dict[str, float | None] = {key: number(raw.get(key)) for key in (*NUTRIENT_KEYS, FRUITS_VEGETABLES_KEY)}

    if nutriments[ENERGY_KCAL] is None:
        kilojoules = number(raw.get(ENERGY_KJ_KEY)) or number(raw.get(ENERGY_KEY))
        if kilojoules is not None:
            nutriments[ENERGY_KCAL] = round(kilojoules / KJ_PER_KCAL, 1)

    salt, sodium = nutriments["salt_100g"], nutriments["sodium_100g"]
    if salt is None and sodium is not None:
        nutriments["salt_100g"] = round(sodium * SALT_PER_SODIUM, 3)
    elif sodium is None and salt is not None:
        nutriments["sodium_100g"] = round(salt / SALT_PER_SODIUM, 3)

    return nutriments


def implausible_fields(nutriments: dict[str, float | None]) -> list[str]:
    """The keys whose values can't be right, following the rules in the module doc."""
    rejected: set[str] = set()

    for key, value in nutriments.items():
        maximum = MAX_KCAL_PER_100G if key == ENERGY_KCAL else MAX_GRAMS_PER_100G
        if value is not None and not 0 <= value <= maximum:
            rejected.add(key)

    def known(key: str) -> float | None:
        return None if key in rejected else nutriments.get(key)

    for part, whole in PARTS_OF_WHOLES:
        part_value, whole_value = known(part), known(whole)
        if part_value is not None and whole_value is not None and part_value > whole_value + PART_OF_WHOLE_TOLERANCE:
            rejected.add(part)

    macronutrients = [known(key) for key in MACRONUTRIENTS]
    if sum(value or 0 for value in macronutrients) > MAX_MACRONUTRIENT_SUM:
        rejected.update(key for key in MACRONUTRIENTS if known(key) is not None)

    energy = known(ENERGY_KCAL)
    atwater_values = {key: known(key) for key in ATWATER_KCAL}
    required = ("carbohydrates_100g", "proteins_100g", "fat_100g")
    if energy is not None and all(atwater_values[key] is not None for key in required):
        expected = sum((atwater_values[key] or 0) * factor for key, factor in ATWATER_KCAL.items())
        if abs(energy - expected) > max(MAX_ENERGY_DEVIATION_KCAL, MAX_ENERGY_DEVIATION_SHARE * expected):
            rejected.add(ENERGY_KCAL)

    if "salt_100g" in rejected or "sodium_100g" in rejected:
        rejected.update({"salt_100g", "sodium_100g"})

    return sorted(rejected)


def parse_product(raw: RawProduct) -> Product:
    """A checked product from one Open Food Facts product or search hit."""
    raw_nutriments = raw.get("nutriments")
    nutriments = read_nutriments(raw_nutriments if isinstance(raw_nutriments, dict) else {})
    rejected = implausible_fields(nutriments)
    for key in rejected:
        nutriments[key] = None

    def text(key: str) -> str:
        value = raw.get(key)
        return value.strip() if isinstance(value, str) else ""

    def tags(key: str) -> list[str]:
        value = raw.get(key)
        return [tag for tag in value if isinstance(tag, str)] if isinstance(value, list) else []

    return Product(
        code=str(raw.get("code") or ""),
        product_name=text("product_name"),
        product_name_nl=text("product_name_nl"),
        brands=raw.get("brands"),
        categories_tags=tags("categories_tags"),
        ingredients_tags=tags("ingredients_tags"),
        additives_n=raw.get("additives_n"),
        nutriments=nutriments,
        nova_group=raw.get("nova_group"),
        nutriscore_grade=raw.get("nutriscore_grade"),
        serving_size=text("serving_size"),
        serving_quantity=raw.get("serving_quantity"),
        rejected_fields=rejected,
    )


def known_value_count(product: Product) -> int:
    return sum(value is not None for value in product.nutriments.values())


def is_same_product(product: Product, other: Product) -> bool:
    """Open Food Facts has duplicates: the same barcode, or the same name with
    the same brand or without a brand on one side, counts as one product."""
    if product.code == other.code:
        return True
    if not product.display_name or product.display_name.lower() != other.display_name.lower():
        return False
    brand = product.brands[0].lower() if product.brands else ""
    other_brand = other.brands[0].lower() if other.brands else ""
    return brand == other_brand or not brand or not other_brand


def deduplicate(products: list[Product]) -> list[Product]:
    """Keep one product per duplicate group: the one with the most known values.

    The first occurrence keeps its position, so a ranked order stays ranked.
    """
    kept: list[Product] = []
    for product in products:
        for index, existing in enumerate(kept):
            if is_same_product(product, existing):
                if known_value_count(product) > known_value_count(existing):
                    kept[index] = product
                break
        else:
            kept.append(product)
    return kept
