from nutrition_service.cleaning import deduplicate, is_same_product, parse_product
from tests.fakes import raw_product


def nutriments(**values: object) -> dict[str, object]:
    return {key.replace("__", "-"): value for key, value in values.items()}


def test_energy_in_kj_only_is_converted_to_kcal() -> None:
    product = parse_product({"code": "1", "nutriments": {"energy-kj_100g": 418.4}})

    assert product.nutriments["energy-kcal_100g"] == 100.0


def test_salt_and_sodium_are_derived_from_each_other() -> None:
    from_sodium = parse_product({"code": "1", "nutriments": {"sodium_100g": 0.4}})
    from_salt = parse_product({"code": "2", "nutriments": {"salt_100g": 1.0}})

    assert from_sodium.nutriments["salt_100g"] == 1.0
    assert from_salt.nutriments["sodium_100g"] == 0.4


def test_text_and_impossible_values_are_dropped_and_listed() -> None:
    product = parse_product(
        {"code": "1", "nutriments": nutriments(energy__kcal_100g=9000, sugars_100g=-2, fat_100g="veel")}
    )

    assert product.nutriments["energy-kcal_100g"] is None
    assert product.nutriments["sugars_100g"] is None
    assert product.nutriments["fat_100g"] is None
    assert product.rejected_fields == ["energy-kcal_100g", "sugars_100g"]


def test_a_part_cannot_weigh_more_than_its_whole() -> None:
    product = parse_product(
        {
            "code": "1",
            "nutriments": nutriments(carbohydrates_100g=10, sugars_100g=30, fat_100g=2, saturated__fat_100g=1),
        }
    )

    assert product.rejected_fields == ["sugars_100g"]
    assert product.nutriments["saturated-fat_100g"] == 1


def test_macronutrients_cannot_add_up_to_more_than_100_gram() -> None:
    product = parse_product(
        {"code": "1", "nutriments": nutriments(carbohydrates_100g=80, fat_100g=50, proteins_100g=20)}
    )

    assert set(product.rejected_fields) == {"carbohydrates_100g", "fat_100g", "proteins_100g"}


def test_energy_far_from_the_macronutrients_is_rejected() -> None:
    plausible = parse_product({"code": "1", "nutriments": raw_product("1")["nutriments"]})
    kilojoules_as_kcal = parse_product(
        {"code": "2", "nutriments": {**raw_product("2")["nutriments"], "energy-kcal_100g": 836}}
    )

    assert plausible.rejected_fields == []
    assert kilojoules_as_kcal.rejected_fields == ["energy-kcal_100g"]


def test_brands_and_serving_sizes_are_read_in_both_formats() -> None:
    product = parse_product({"code": "1", "brands": "Campina, Melkunie", "serving_quantity": "150"})
    unknown = parse_product({"code": "2", "brands": ["Arla"], "serving_quantity": "een schaaltje"})

    assert product.brands == ["Campina", "Melkunie"]
    assert product.serving_quantity == 150.0
    assert unknown.brands == ["Arla"]
    assert unknown.serving_quantity is None


def test_duplicates_keep_the_most_complete_product_in_place() -> None:
    sparse = parse_product(
        {"code": "1", "product_name": "Chocomel", "brands": ["Chocomel"], "nutriments": {"sugars_100g": 11}}
    )
    complete = parse_product({**raw_product("2", "Chocomel"), "brands": []})
    other = parse_product(raw_product("3", "Volle melk"))

    result = deduplicate([sparse, other, complete])

    assert [product.code for product in result] == ["2", "3"]


def test_same_name_from_another_known_brand_is_another_product() -> None:
    first = parse_product(raw_product("1", "Halfvolle yoghurt", brand="Campina"))
    second = parse_product(raw_product("2", "Halfvolle yoghurt", brand="Arla"))
    nameless = parse_product({"code": "3"})

    assert not is_same_product(first, second)
    assert not is_same_product(nameless, parse_product({"code": "4"}))
