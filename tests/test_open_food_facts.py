"""The Open Food Facts client builds the right queries."""

from typing import Any

import requests

from nutrition_service.open_food_facts import OpenFoodFacts, category_tag


class Recorder(requests.Session):
    """A session that records requests and answers with an empty search."""

    def __init__(self) -> None:
        super().__init__()
        self.sent: list[dict[str, Any]] = []

    def get(self, url: str | bytes, **kwargs: Any) -> requests.Response:
        self.sent.append(kwargs.get("params") or {})
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"hits": []}'
        return response


def test_category_tags_get_the_english_prefix_once() -> None:
    assert category_tag("plain-yogurts") == "en:plain-yogurts"
    assert category_tag("en:plain-yogurts") == "en:plain-yogurts"
    assert category_tag(" Yogurts ") == "en:yogurts"


def test_search_filters_on_dutch_products_with_nutrients_and_an_optional_category() -> None:
    session = Recorder()
    client = OpenFoodFacts(session)

    client.search("yoghurt")
    client.search("yoghurt", "plain-yogurts")

    assert session.sent[0]["q"] == "yoghurt nutriments: * lang:nl"
    assert session.sent[1]["q"] == 'yoghurt categories_tags:"en:plain-yogurts" nutriments: * lang:nl'
    assert session.sent[1]["langs"] == "nl"
