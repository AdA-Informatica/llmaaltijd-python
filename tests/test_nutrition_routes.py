from unittest.mock import patch

import pytest
import requests
from fastapi.testclient import TestClient

from nutrition_service.app import app
from nutrition_service.nutrition import router, search_router
from tests.nutrition.test_search_router import hit

client = TestClient(app)


def test_main_app_serves_product_search_with_prep_scores():
    products = [hit("10000000", sugars=20), hit("10000001", sugars=5)]

    with patch.object(
        search_router, "search_food", return_value={"hits": products}
    ) as search:
        response = client.get("/products/search", params={"q": "yoghurt"})

    assert response.status_code == 200
    search.assert_called_once_with("yoghurt")
    results = response.json()
    assert [product["code"] for product in results] == ["10000001", "10000000"]
    assert all(isinstance(product["prep_score"]["total"], int) for product in results)


def test_main_app_serves_barcode_lookup_with_prep_score():
    with (
        patch.object(
            router,
            "get_by_barcode",
            return_value={"hits": [{**hit("3017624010701", sugars=5), "nova_group": 4}]},
        ),
        patch.object(router, "get_serving", return_value={}),
    ):
        response = client.get("/barcode", params={"barcode": "3017624010701"})

    assert response.status_code == 200
    assert response.json()["code"] == "3017624010701"
    assert isinstance(response.json()["prep_score"]["total"], int)
    assert response.json()["nova_group"] == 4


def test_main_app_returns_404_for_unknown_barcode():
    with patch.object(router, "get_by_barcode", return_value={"hits": []}):
        response = client.get("/barcode", params={"barcode": "3017624010701"})

    assert response.status_code == 404
    assert response.json()["detail"] == "Product 3017624010701 not found"


def test_main_app_returns_502_when_product_search_upstream_fails():
    with patch.object(
        search_router, "search_food", side_effect=requests.Timeout("slow")
    ):
        response = client.get("/products/search", params={"q": "yoghurt"})

    assert response.status_code == 502
    assert "Open Food Facts" in response.json()["detail"]


@pytest.mark.parametrize("query", [{}, {"q": "a"}])
def test_main_app_rejects_invalid_search_queries_before_calling_upstream(query):
    with patch.object(search_router, "search_food") as search:
        response = client.get("/products/search", params=query)

    assert response.status_code == 422
    search.assert_not_called()


def yoghurt(code: str, name: str, sugars: float, brand: str) -> dict:
    return {
        **hit(code, sugars=sugars),
        "product_name": name,
        "brands": [brand],
        "categories_tags": ["en:yogurts", "en:plain-yogurts"],
        "nova_group": 3,
    }


def test_main_app_serves_alternatives_with_category_names():
    original = yoghurt("8712800032359", "Halfvolle yoghurt", sugars=15, brand="A")
    better = yoghurt("54025349", "Halfvolle yoghurt", sugars=4, brand="B")

    with (
        patch.object(router, "get_by_barcode", return_value={"hits": [original]}),
        patch.object(
            router, "search_by_category", return_value={"hits": [original, better]}
        ) as search,
        patch.object(
            router,
            "get_category_names",
            return_value={"en:plain-yogurts": "Natuurlijke yoghurt"},
        ),
    ):
        response = client.get(
            "/products/alternatives", params={"barcode": "8712800032359", "limit": 1}
        )

    assert response.status_code == 200
    search.assert_called_once_with("en:plain-yogurts")
    body = response.json()
    assert body["status"] == "ok"
    assert body["product"]["code"] == "8712800032359"
    assert body["categories"][0] == {"tag": "en:plain-yogurts", "name": "Natuurlijke yoghurt"}
    assert [item["code"] for item in body["alternatives"]] == ["54025349"]
    assert body["alternatives"][0]["comparison"]["category_name"] == "Natuurlijke yoghurt"


def test_alternatives_keep_category_tags_when_names_are_unavailable():
    original = yoghurt("8712800032359", "Halfvolle yoghurt", sugars=15, brand="A")

    with (
        patch.object(router, "get_by_barcode", return_value={"hits": [original]}),
        patch.object(router, "search_by_category", return_value={"hits": []}),
        patch.object(
            router, "get_category_names", side_effect=requests.Timeout("slow")
        ),
    ):
        response = client.get(
            "/products/alternatives", params={"barcode": "8712800032359"}
        )

    assert response.status_code == 200
    assert response.json()["status"] == "none_found"
    assert response.json()["categories"][0] == {"tag": "en:plain-yogurts", "name": None}


def test_alternatives_return_502_when_the_category_search_fails():
    original = yoghurt("8712800032359", "Halfvolle yoghurt", sugars=15, brand="A")

    with (
        patch.object(router, "get_by_barcode", return_value={"hits": [original]}),
        patch.object(
            router, "search_by_category", side_effect=requests.Timeout("slow")
        ),
    ):
        response = client.get(
            "/products/alternatives", params={"barcode": "8712800032359"}
        )

    assert response.status_code == 502


@pytest.mark.parametrize(
    "query", [{}, {"barcode": "abc"}, {"barcode": "8712800032359", "limit": 0}]
)
def test_alternatives_reject_invalid_queries_before_calling_upstream(query):
    with patch.object(router, "get_by_barcode") as lookup:
        response = client.get("/products/alternatives", params=query)

    assert response.status_code == 422
    lookup.assert_not_called()
