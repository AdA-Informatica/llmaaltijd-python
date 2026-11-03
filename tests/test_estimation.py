"""Nutrient and NOVA estimation."""

from nutrition_service.cleaning import parse_product
from nutrition_service.models import Product
from nutrition_service.nova import estimate_nova_groups
from nutrition_service.nutrients import predict_missing_values
from tests.fakes import raw_product


def batch(count: int) -> list[Product]:
    return [parse_product(raw_product(str(10000000 + index), sugars=index % 10)) for index in range(count)]


def test_missing_nutrients_are_estimated_and_marked() -> None:
    products = batch(30)
    target = products[0]
    target.nutriments["fiber_100g"] = None

    predict_missing_values(products)

    assert target.nutriments["fiber_100g"] is not None
    assert 0 <= target.nutriments["fiber_100g"] <= 100
    assert target.estimated_fields == ["fiber_100g"]
    assert products[1].estimated_fields == []


def test_nothing_is_estimated_from_too_few_comparable_products() -> None:
    products = batch(5)
    products[0].nutriments["fiber_100g"] = None

    predict_missing_values(products)

    assert products[0].nutriments["fiber_100g"] is None
    assert products[0].estimated_fields == []


def nova_product(code: str, name: str, ingredients: list[str], nova_group: int | None, additives: int) -> Product:
    return parse_product(
        {**raw_product(code, name, nova_group=nova_group), "ingredients_tags": ingredients, "additives_n": additives}
    )


def nova_batch() -> list[Product]:
    processed = [
        nova_product(str(100 + i), "chocolademelk drink", ["en:milk", "en:glucose-syrup", "en:e407"], 4, 4)
        for i in range(8)
    ]
    plain = [nova_product(str(200 + i), "halfvolle melk", ["en:milk"], 1, 0) for i in range(8)]
    unlabelled = [nova_product(str(300 + i), "melk", ["en:milk"], None, 0) for i in range(4)]
    return [*processed, *plain, *unlabelled]


def test_missing_nova_group_is_estimated_with_confidence_and_reasons() -> None:
    products = nova_batch()
    target = nova_product("1", "chocolademelk", ["en:milk", "en:glucose-syrup", "en:e407"], None, 5)

    estimate_nova_groups([target, *products])

    assert target.nova_group == 4
    assert "nova_group" in target.estimated_fields
    assert target.nova_confidence is not None and 0.5 < target.nova_confidence <= 1
    assert 0 < len(target.nova_reasons) <= 3
    assert {reason.kind for reason in target.nova_reasons} <= {"name", "category", "ingredient", "additives"}
    assert any(reason.value in {"en:glucose-syrup", "en:e407", "3+", "chocolademelk"} for reason in target.nova_reasons)


def test_known_nova_groups_are_kept() -> None:
    products = nova_batch()

    estimate_nova_groups(products)

    assert all("nova_group" not in product.estimated_fields for product in products[:16])
    assert all(product.nova_group == 1 for product in products[16:])


def test_one_known_group_is_used_with_its_share_as_confidence() -> None:
    products = [nova_product(str(i), "cola", [], 4, 2) for i in range(3)]
    target = nova_product("9", "cola zero", [], None, 2)

    estimate_nova_groups([target, *products])

    assert target.nova_group == 4
    assert target.nova_confidence == 0.75
    assert target.nova_reasons[0].kind == "similar_products"


def test_nova_group_stays_unknown_without_any_known_group() -> None:
    products = [nova_product(str(i), "cola", [], None, 2) for i in range(3)]

    estimate_nova_groups(products)

    assert all(product.nova_group is None and product.estimated_fields == [] for product in products)
