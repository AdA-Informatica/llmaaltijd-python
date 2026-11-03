import os
from pprint import pprint

import requests

OFF_SEARCH_URL = "https://search.openfoodfacts.org/search"
OFF_USER_AGENT = os.getenv(
    "OFF_USER_AGENT",
    "FoodPrepNutritionAPI/1.0 (FoodPrepNutritionAPI@user.com)",
)
PRODUCT_FIELDS = "code,product_name,product_name_nl,categories_tags,nutriments,nova_group"


def get_by_barcode(barcode: str) -> dict:
    """Search Open Food Facts by barcode and return the raw JSON response."""
    params = {
        "q": f"code:{barcode}",
        "fields": PRODUCT_FIELDS,
    }

    response = requests.get(
        OFF_SEARCH_URL,
        params=params,
        headers={"User-Agent": OFF_USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()


def search(search_term: str, nutriments: str = "nutriments: *") -> dict:
    """Search by search term in Open Food Facts and return the raw JSON response."""
    params = {
        "q": f"{search_term} {nutriments} lang:nl",
        "page": 1,
        "page_size": 100,
        "fields": PRODUCT_FIELDS,
    }
    response = requests.get(
        OFF_SEARCH_URL,
        params=params,
        headers={"User-Agent": OFF_USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()
