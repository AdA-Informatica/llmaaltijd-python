import pytest
from fastapi.testclient import TestClient

from nutrition_service.app import app

client = TestClient(app)


def predict(expected_category: str, **product_fields) -> dict:
    product = {"barcode": "8710000000000", **product_fields}
    response = client.post(
        "v1/category-predictions",
        json={"expected_category": expected_category, "product": product},
    )
    assert response.status_code == 200
    return response.json()


def test_health_exposes_loaded_model() -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json()["status"] == "ok"
    assert response.json()["model"] == "open-food-facts-taxonomy-tfidf"


def test_predicts_a_yoghurt_product() -> None:
    payload = predict(
        "en:yogurts",
        product_name="Greek natural yogurt",
        brands="Demo Dairy",
        categories=["en:dairies", "en:yogurts"],
        ingredients_text="milk, yogurt cultures",
    )
    assert payload["predicted_category"] == "en:yogurts"
    assert payload["matches_expected"] is True
    assert payload["estimated"] is True
    assert payload["model"]["version"]


def test_exact_category_match_has_highest_confidence() -> None:
    payload = predict(
        "en:rices",
        product_name="Basmati rice",
        categories=["en:rices"],
        ingredients_text="bastami rice",
    )

    assert payload["predicted_category"] == "en:rices"
    assert payload["matches_expected"] is True
    assert payload["confidence"] == 0.99


def test_matches_a_custom_ingredient_against_product_text() -> None:
    payload = predict(
        "custom:taco-shells",
        product_name="Crunchy taco shells",
        categories=["en:corn-products", "en:meal-kits"],
        ingredients_text="corn flour, sunflower oil, salt",
    )

    assert payload["predicted_category"] == "custom:taco-shells"
    assert payload["matches_expected"] is True


def test_returns_unknown_without_categories_or_text() -> None:
    payload = predict("en:chocolates")

    assert payload["predicted_category"] == "unknown"
    assert payload["matches_expected"] is False


@pytest.mark.parametrize("body", [{}, {"expected_category": "en:rices"}])
def test_rejects_incomplete_requests(body: dict) -> None:
    response = client.post("/v1/category-predictions", json=body)

    assert response.status_code == 422
