"""The HTTP API, with a fake Open Food Facts behind the catalog."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from nutrition_service.app import app, get_catalog
from nutrition_service.catalog import Catalog
from tests.fakes import FakeOpenFoodFacts, raw_product

BARCODE = "8712800032359"


@pytest.fixture
def source() -> FakeOpenFoodFacts:
    return FakeOpenFoodFacts()


@pytest.fixture
def client(source: FakeOpenFoodFacts) -> Iterator[TestClient]:
    app.dependency_overrides[get_catalog] = lambda: Catalog(source)
    yield TestClient(app)
    app.dependency_overrides.clear()


def test_barcode_returns_a_cleaned_scored_product_with_its_serving_size(
    client: TestClient, source: FakeOpenFoodFacts
) -> None:
    source.catalog[BARCODE] = {
        **raw_product(BARCODE, "Halfvolle yoghurt", nova_group=1),
        "serving_quantity": 150,
        "brands": "Campina",
    }

    response = client.get("/barcode", params={"barcode": BARCODE})

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == BARCODE
    assert body["brands"] == ["Campina"]
    assert body["serving_quantity"] == 150
    assert isinstance(body["prep_score"]["total"], int)
    assert source.searched == ["Halfvolle yoghurt"]


def test_barcode_estimates_from_comparable_products_and_explains_nova(
    client: TestClient, source: FakeOpenFoodFacts
) -> None:
    source.catalog[BARCODE] = {**raw_product(BARCODE, "Chocolademelk"), "additives_n": 4}
    source.searches["Chocolademelk"] = [
        {
            **raw_product(
                str(10000000 + i), "Chocolademelk" if i % 2 else "Melk", brand=f"B{i}", nova_group=4 if i % 2 else 1
            ),
            "additives_n": 4 if i % 2 else 0,
        }
        for i in range(20)
    ]

    body = client.get("/barcode", params={"barcode": BARCODE}).json()

    assert body["nova_group"] == 4
    assert "nova_group" in body["estimated_fields"]
    assert body["nova_reasons"] and body["nova_confidence"] is not None


def test_barcode_rejects_implausible_values(client: TestClient, source: FakeOpenFoodFacts) -> None:
    source.catalog[BARCODE] = raw_product(BARCODE, "Fout", energy__kcal_100g=9000)

    body = client.get("/barcode", params={"barcode": BARCODE}).json()

    assert body["rejected_fields"] == ["energy-kcal_100g"]
    assert body["nutriments"]["energy-kcal_100g"] is None


def test_unknown_barcode_is_404_and_an_invalid_one_422(client: TestClient) -> None:
    assert client.get("/barcode", params={"barcode": BARCODE}).status_code == 404
    assert client.get("/barcode", params={"barcode": "abc"}).status_code == 422


def test_search_ranks_by_prep_score_with_current_product_data(client: TestClient, source: FakeOpenFoodFacts) -> None:
    stale = raw_product("10000001", "Chocomel", sugars=3)
    source.searches["chocomel"] = [stale, raw_product("10000002", "Chocomel light", sugars=1, brand="B")]
    source.catalog["10000001"] = raw_product("10000001", "Chocomel", sugars=20)

    results = client.get("/products/search", params={"q": "chocomel"}).json()

    assert [product["code"] for product in results] == ["10000002", "10000001"]
    assert results[1]["nutriments"]["sugars_100g"] == 20


def test_search_can_be_limited_to_one_category(client: TestClient, source: FakeOpenFoodFacts) -> None:
    source.searches["yoghurt"] = [raw_product("10000001", "Yoghurt naturel")]

    response = client.get("/products/search", params={"q": "yoghurt", "category": "plain-yogurts"})

    assert response.status_code == 200
    assert source.searched[0] == "yoghurt [plain-yogurts]"
    assert client.get("/products/search", params={"q": "yoghurt", "category": "<script>"}).status_code == 422


def test_search_results_come_with_dutch_category_names(client: TestClient, source: FakeOpenFoodFacts) -> None:
    source.searches["yoghurt"] = [raw_product("10000001", "Yoghurt naturel", categories=["en:plain-yogurts", "en:x"])]
    source.names = {"en:plain-yogurts": "Natuurlijke yoghurt"}

    results = client.get("/products/search", params={"q": "yoghurt"}).json()

    assert results[0]["category_names"] == {"en:plain-yogurts": "Natuurlijke yoghurt"}


def test_search_works_without_category_names_when_the_taxonomy_is_down(
    client: TestClient, source: FakeOpenFoodFacts
) -> None:
    source.searches["yoghurt"] = [raw_product("10000001", "Yoghurt naturel", categories=["en:plain-yogurts"])]
    source.fail_taxonomy = True

    results = client.get("/products/search", params={"q": "yoghurt"}).json()

    assert results[0]["category_names"] == {}


def test_search_rejects_too_short_queries(client: TestClient, source: FakeOpenFoodFacts) -> None:
    assert client.get("/products/search", params={"q": "a"}).status_code == 422
    assert source.searched == []


def test_open_food_facts_failure_is_502(client: TestClient, source: FakeOpenFoodFacts) -> None:
    source.fail = True

    response = client.get("/products/search", params={"q": "yoghurt"})

    assert response.status_code == 502
    assert "Open Food Facts" in response.json()["detail"]


def test_alternatives_come_with_dutch_category_names(client: TestClient, source: FakeOpenFoodFacts) -> None:
    categories = ["en:yogurts", "en:plain-yogurts"]
    source.catalog[BARCODE] = raw_product(
        BARCODE, "Halfvolle yoghurt", sugars=15, brand="A", categories=categories, nova_group=3
    )
    source.categories["en:plain-yogurts"] = [
        raw_product("54025349", "Halfvolle yoghurt", sugars=4, brand="B", categories=categories, nova_group=3)
    ]
    source.names = {"en:plain-yogurts": "Natuurlijke yoghurt", "en:yogurts": "Yoghurts"}

    body = client.get("/products/alternatives", params={"barcode": BARCODE, "limit": 1}).json()

    assert body["status"] == "ok"
    assert body["categories"][0] == {"tag": "en:plain-yogurts", "name": "Natuurlijke yoghurt"}
    assert body["alternatives"][0]["code"] == "54025349"
    assert body["alternatives"][0]["comparison"]["category_name"] == "Natuurlijke yoghurt"


def test_recommendations_validate_their_interactions(client: TestClient) -> None:
    bad = {"user_id": "u", "interactions": [{"user_id": "u", "barcode": "1", "kind": "liked"}]}

    assert client.post("/recommendations", json=bad).status_code == 422
    assert client.post("/recommendations", json={"user_id": "u"}).json() == {"recommendations": []}


def test_evaluation_reports_on_a_search(client: TestClient, source: FakeOpenFoodFacts) -> None:
    source.searches["yoghurt"] = [
        raw_product(str(10000000 + i), sugars=i % 10, carbohydrates_100g=i % 10 + 20) for i in range(30)
    ]

    body = client.get("/evaluation", params={"q": "yoghurt"}).json()

    assert body["products"] == 30
    assert any(result["nutrient"] == "sugars_100g" for result in body["nutrients"])
