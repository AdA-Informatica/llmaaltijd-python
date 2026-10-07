import os
import requests

OFF_SEARCH_URL = "https://search.openfoodfacts.org/search"
OFF_USER_AGENT = os.getenv(
    "OFF_USER_AGENT",
    "FoodPrepNutritionAPI/1.0 (FoodPrepNutritionAPI@user.com)",
)


def get_by_barcode(barcode: str) -> dict:
    """Search Open Food Facts by barcode and return the raw JSON response."""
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

def search(search_term: str, nutriments: str = "nutriments: *") -> dict:
    """Search by search term in Open Food Facts and return the raw JSON response."""
    params = {
        "q": f"{search_term} {nutriments}",
        "page": 1,
        "page_size": 100,
        "fields": "code,product_name,categories_tags,nutriments",
    }
    response = requests.get(
        OFF_SEARCH_URL,
        params=params,
        headers={"User-Agent": OFF_USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    return response.json()