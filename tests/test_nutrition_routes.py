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
    with patch.object(
        router,
        "get_by_barcode",
        return_value={"hits": [{**hit("3017624010701", sugars=5), "nova_group": 4}]},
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
