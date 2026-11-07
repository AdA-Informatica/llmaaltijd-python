"""Smarter alternatives."""

from nutrition_service.alternatives import find_alternatives
from nutrition_service.cleaning import parse_product
from nutrition_service.models import ScoredProduct
from nutrition_service.scoring import with_prep_score
from tests.fakes import raw_product

CATEGORIES = ["en:dairies", "en:yogurts", "en:plain-yogurts"]


def scored(
    code: str,
    name: str,
    sugars: float,
    brand: str = "Merk",
    nova_group: int | None = None,
    estimated: list[str] | None = None,
    **nutriments: float,
) -> ScoredProduct:
    product = parse_product(
        raw_product(code, name, sugars=sugars, brand=brand, categories=CATEGORIES, nova_group=nova_group, **nutriments)
    )
    product.estimated_fields = estimated or []
    return with_prep_score(product)


class Categories:
    def __init__(self, by_category: dict[str, list[ScoredProduct]]) -> None:
        self.by_category = by_category
        self.searched: list[str] = []

    def __call__(self, category: str) -> list[ScoredProduct]:
        self.searched.append(category)
        return self.by_category.get(category, [])


def test_suggests_a_clearly_better_product_from_the_most_specific_category_with_reasons() -> None:
    original = scored("1", "Halfvolle yoghurt", sugars=15)
    categories = Categories({"en:plain-yogurts": [scored("2", "Halfvolle yoghurt light", sugars=4, brand="Ander")]})

    result = find_alternatives(original, categories, limit=1)

    assert result.status == "ok"
    assert categories.searched == ["en:plain-yogurts"]
    comparison = result.alternatives[0].comparison
    assert comparison.category == "en:plain-yogurts"
    assert comparison.score_difference >= 10
    assert comparison.reasons[0]["key"] == "sugars"


def test_skips_the_same_product_duplicates_and_small_improvements() -> None:
    original = scored("1", "Halfvolle yoghurt", sugars=15)
    candidates = [
        scored("1", "Halfvolle yoghurt", 4),
        scored("3", "Halfvolle yoghurt", 4),
        scored("4", "Bijna even zoet", 14, brand="Ander"),
    ]

    result = find_alternatives(original, Categories({"en:plain-yogurts": candidates}), limit=3)

    assert result.status == "none_found"


def test_an_estimated_value_is_never_the_only_reason() -> None:
    original = scored("1", "Halfvolle yoghurt", sugars=6, nova_group=4, estimated=["nova_group"])
    only_less_processed = scored("2", "Volle yoghurt", sugars=6, brand="A", nova_group=1)

    result = find_alternatives(original, Categories({"en:plain-yogurts": [only_less_processed]}), limit=3)

    assert result.status == "none_found"


def test_skips_products_that_miss_a_penalty_the_original_has() -> None:
    original = scored("1", "Halfvolle yoghurt", sugars=4, nova_group=4)
    unknown_processing = scored("2", "Yoghurt naturel", sugars=4, brand="A")

    result = find_alternatives(original, Categories({"en:plain-yogurts": [unknown_processing]}), limit=3)

    assert result.status == "none_found"


def test_ranks_the_closest_nutrient_profile_first_when_names_are_alike() -> None:
    original = scored("1", "Yoghurt", sugars=15, proteins_100g=4)
    not_better = [scored(str(10 + i), "Yoghurt", 14, brand=f"C{i}", proteins_100g=4 + i / 4) for i in range(6)]
    candidates = [
        scored("2", "Yoghurt naturel", 4, brand="A", proteins_100g=12),
        scored("3", "Yoghurt naturel", 4, brand="B", proteins_100g=4),
        *not_better,
    ]

    result = find_alternatives(original, Categories({"en:plain-yogurts": candidates}), limit=3)

    assert [item.code for item in result.alternatives] == ["3", "2"]
    first, second = (item.comparison for item in result.alternatives)
    assert first.profile_similarity > second.profile_similarity
    assert first.name_similarity == second.name_similarity


def test_widens_to_the_next_broader_category_but_no_further() -> None:
    original = scored("1", "Halfvolle yoghurt", sugars=15)
    categories = Categories(
        {
            "en:plain-yogurts": [scored("2", "Yoghurt naturel", 4, brand="A")],
            "en:yogurts": [scored("3", "Yoghurt mild", 4, brand="B")],
            "en:dairies": [scored("4", "Melk", 4, brand="C")],
        }
    )

    result = find_alternatives(original, categories, limit=3)

    assert categories.searched == ["en:plain-yogurts", "en:yogurts"]
    assert [item.code for item in result.alternatives] == ["2", "3"]


def test_skips_category_tags_that_are_not_in_the_taxonomy() -> None:
    categories = Categories({})

    find_alternatives(
        scored("1", "Halfvolle yoghurt", 15), categories, limit=3, known_categories={"en:dairies", "en:yogurts"}
    )

    assert categories.searched == ["en:yogurts", "en:dairies"]


def test_products_without_score_or_category_get_no_alternatives() -> None:
    no_score = with_prep_score(parse_product({"code": "1", "product_name": "Onbekend", "categories_tags": CATEGORIES}))
    no_category = scored("2", "Yoghurt", 15).model_copy(update={"categories_tags": []})

    assert find_alternatives(no_score, Categories({}), limit=3).status == "no_score"
    assert find_alternatives(no_category, Categories({}), limit=3).status == "no_category"
