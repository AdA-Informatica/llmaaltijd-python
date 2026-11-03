"""The Open Food Facts client builds the right queries."""

from typing import Any

import requests

from nutrition_service.open_food_facts import OpenFoodFacts, category_tag


class Recorder(requests.Session):
    """A session that records requests and answers with an empty search."""

    def __init__(self, content: bytes = b'{"hits": []}') -> None:
        super().__init__()
        self.sent: list[dict[str, Any]] = []
        self.content = content

    def get(self, url: str | bytes, **kwargs: Any) -> requests.Response:
        self.sent.append(kwargs.get("params") or {})
        response = requests.Response()
        response.status_code = 200
        response._content = self.content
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


def test_dutch_names_are_cached_and_only_new_tags_are_asked_for() -> None:
    session = Recorder(b'{"en:yogurts": {"name": {"nl": "Yoghurts"}}, "en:x": {"name": {}}}')
    client = OpenFoodFacts(session)

    first = client.taxonomy_names("categories", ["en:yogurts", "en:x"])
    second = client.taxonomy_names("categories", ["en:yogurts", "en:x", "en:dairies"])

    assert first == {"en:yogurts": "Yoghurts"}
    assert second == {"en:yogurts": "Yoghurts"}
    assert [params["tags"] for params in session.sent] == ["en:x,en:yogurts", "en:dairies"]
