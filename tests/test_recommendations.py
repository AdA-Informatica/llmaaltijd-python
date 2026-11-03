"""The recommender and its cold-start layers."""

from nutrition_service.catalog import Catalog
from nutrition_service.models import Interaction, RecommendationRequest
from nutrition_service.recommendations import rank_candidates
from tests.fakes import FakeOpenFoodFacts, raw_product

YOGHURT, KWARK, SKYR, MUESLI, COLA = "10000001", "10000002", "10000003", "10000004", "10000005"


def saved(user: str, *barcodes: str) -> list[Interaction]:
    return [Interaction(user_id=user, barcode=barcode, kind="product_saved") for barcode in barcodes]


def test_users_with_a_similar_history_drive_personal_recommendations() -> None:
    interactions = [
        *saved("anna", YOGHURT, KWARK, SKYR),
        *saved("bram", YOGHURT, KWARK, SKYR),
        *saved("cees", COLA, MUESLI),
        *saved("dewi", YOGHURT, KWARK),
    ]

    candidates = rank_candidates("dewi", interactions)

    assert candidates[0].barcode == SKYR
    assert candidates[0].strategy == "personal"
    assert all(candidate.barcode not in {YOGHURT, KWARK} for candidate in candidates)


def test_a_new_user_gets_what_others_interact_with_most() -> None:
    interactions = [
        *saved("anna", SKYR, YOGHURT),
        *saved("bram", SKYR),
        Interaction(user_id="cees", barcode=COLA, kind="alternative_shown"),
    ]

    candidates = rank_candidates("nieuw", interactions)

    assert [candidate.barcode for candidate in candidates] == [SKYR, YOGHURT, COLA]
    assert {candidate.strategy for candidate in candidates} == {"popular"}


def test_without_any_history_the_best_meal_prep_staples_are_recommended() -> None:
    staples = [raw_product(f"2000000{i}", f"Yoghurt {i}", sugars=4, brand=f"B{i}", nova_group=1) for i in range(3)]
    unhealthy = raw_product("20000009", "Toetje", sugars=40, nova_group=4)
    catalog = Catalog(FakeOpenFoodFacts(categories={"en:plain-yogurts": [unhealthy, *staples]}))

    response = catalog.recommendations(RecommendationRequest(user_id="nieuw", limit=2))

    assert [item.strategy for item in response.recommendations] == ["starter", "starter"]
    assert all((item.prep_score["total"] or 0) >= 40 for item in response.recommendations)
    assert "20000009" not in [item.code for item in response.recommendations]


def test_known_and_unhealthy_products_are_never_recommended() -> None:
    healthy, sweet = (
        raw_product(SKYR, "Skyr", sugars=4, nova_group=1),
        raw_product(COLA, "Cola", sugars=40, nova_group=4),
    )
    catalog = Catalog(FakeOpenFoodFacts([healthy, sweet]))
    interactions = [*saved("anna", SKYR, COLA, YOGHURT), *saved("nieuw", YOGHURT)]

    response = catalog.recommendations(RecommendationRequest(user_id="nieuw", interactions=interactions, limit=3))

    assert [item.code for item in response.recommendations] == [SKYR]
    assert response.recommendations[0].strategy == "popular"
