import os
import requests

OFF_SEARCH_URL = "https://search.openfoodfacts.org/search"
OFF_USER_AGENT = os.getenv(
    "OFF_USER_AGENT",
    "FoodPrepNutritionAPI/1.0 (FoodPrepNutritionAPI@user.com)",
)


def get_product_by_barcode(barcode: str) -> dict:
    params = {
            "q": f"code:{barcode}",
            "fields": "code,product_name,categories_tags,nutriments",
        }
    
    url = f"https://search.openfoodfacts.org/search"

    response = requests.get(
        url,
        params=params,
        headers={"User-Agent": OFF_USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()

def search_off(search_terms: str) -> dict:
    params = {
        "q": search_terms,
        "page": 1,
        # The per-nutrient model needs at least 20 complete training examples.
        "page_size": 100,
        "fields": "code,product_name,categories_tags,nutriments",
        # "json": True,
    }
    response = requests.get(
        OFF_SEARCH_URL,
        params=params,
        headers={"User-Agent": OFF_USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()