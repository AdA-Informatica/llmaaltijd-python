import os
import requests

OFF_SEARCH_URL = "https://search.openfoodfacts.org/search"
OFF_USER_AGENT = os.getenv(
    "OFF_USER_AGENT",
    "FoodPrepNutritionAPI/1.0 (FoodPrepNutritionAPI@user.com)",
)
OFF_PRODUCT_URL = "https://world.openfoodfacts.org/api/v2/product/{barcode}"
OFF_TAXONOMY_URL = "https://world.openfoodfacts.org/api/v2/taxonomy"
PRODUCT_FIELDS = (
    "code,product_name,product_name_nl,brands,categories_tags,nutriments,nova_group"
)
# The search index has no serving sizes; the product API does.
SERVING_FIELDS = "serving_size,serving_quantity"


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


def search_by_category(category: str, nutriments: str = "nutriments: *") -> dict:
    """Search Dutch products in one category and return the raw JSON response."""
    return search(f'categories_tags:"{category}"', nutriments)


def get_serving(barcode: str) -> dict:
    """Return the serving size fields of a product (empty when unknown)."""
    response = requests.get(
        OFF_PRODUCT_URL.format(barcode=barcode),
        params={"fields": SERVING_FIELDS},
        headers={"User-Agent": OFF_USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()
    return response.json().get("product") or {}


def get_category_names(categories: list[str], language: str = "nl") -> dict[str, str]:
    """Return the translated names of category tags, for tags that have one."""
    response = requests.get(
        OFF_TAXONOMY_URL,
        params={
            "tagtype": "categories",
            "tags": ",".join(categories),
            "lc": language,
            "fields": "name",
        },
        headers={"User-Agent": OFF_USER_AGENT},
        timeout=30,
    )
    response.raise_for_status()

    names = {}
    for tag, entry in response.json().items():
        name = (entry.get("name") or {}).get(language) if isinstance(entry, dict) else None
        if name:
            names[tag] = name
    return names
