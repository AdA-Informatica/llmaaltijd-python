"""The only gateway to Open Food Facts.

Two APIs are used, each for what it does well:

- the product API (v2) for one product by barcode: every field, about 0.1 s;
- Search-a-licious (search.openfoodfacts.org) for searches: fast, with
  filters such as `categories_tags:"en:yogurts"` and `lang:nl`.

The search index can lag behind: products are re-indexed later than they are
edited. The product API is therefore the source of truth for the products
that are shown; the index finds them and supplies training batches.

The taxonomy API translates category and ingredient tags into Dutch names.
Every failure is raised as OpenFoodFactsError, so routes can answer 502.

Open Food Facts rate-limits its product API (HTTP 429), so product answers
are cached for PRODUCT_CACHE_SECONDS and a bulk refresh skips products that
fail instead of failing as a whole. Dutch names change even less, so they
are cached for TAXONOMY_CACHE_SECONDS; only tags not seen yet are asked for.
"""

import time
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
from typing import Any, Protocol

import requests

from nutrition_service.config import (
    OFF_FIELDS,
    OFF_LANGUAGE,
    OFF_PRODUCT_URL,
    OFF_SEARCH_PAGE_SIZE,
    OFF_SEARCH_URL,
    OFF_TAXONOMY_URL,
    OFF_TIMEOUT_SECONDS,
)

RawProduct = dict[str, Any]
USER_AGENT = "LLMaaltijd/1.0 (AdA Informatica student project)"
PARALLEL_REQUESTS = 5
PRODUCT_CACHE_SECONDS = 3600
TAXONOMY_CACHE_SECONDS = 86400


def category_tag(category: str) -> str:
    """The Open Food Facts tag of a category; English ("en:") when no language is given."""
    category = category.strip().lower()
    return category if ":" in category else f"en:{category}"


class OpenFoodFactsError(Exception):
    """Open Food Facts could not be reached or answered with an error."""


class ProductSource(Protocol):
    """What the service needs from Open Food Facts; tests pass a fake."""

    def product(self, barcode: str) -> RawProduct | None: ...

    def products(self, barcodes: list[str]) -> dict[str, RawProduct]: ...

    def search(self, query: str, category: str = "") -> list[RawProduct]: ...

    def search_category(self, category: str) -> list[RawProduct]: ...

    def taxonomy_names(self, tag_type: str, tags: list[str]) -> dict[str, str]: ...


class OpenFoodFacts:
    """HTTP client for the Open Food Facts APIs (Dutch products and names)."""

    def __init__(self, session: requests.Session | None = None) -> None:
        self._session = session or requests.Session()
        self._session.headers["User-Agent"] = USER_AGENT
        self._cache: dict[str, tuple[float, RawProduct | None]] = {}
        self._cache_lock = Lock()
        # (tag type, tag) -> (fetched at, Dutch name or None when it has none).
        self._names: dict[tuple[str, str], tuple[float, str | None]] = {}

    def product(self, barcode: str) -> RawProduct | None:
        """Return the raw product, or None when the barcode is unknown (cached)."""
        with self._cache_lock:
            cached = self._cache.get(barcode)
        if cached is not None and time.monotonic() - cached[0] < PRODUCT_CACHE_SECONDS:
            return cached[1]

        product = self._fetch_product(barcode)
        with self._cache_lock:
            self._cache[barcode] = (time.monotonic(), product)
        return product

    def _fetch_product(self, barcode: str) -> RawProduct | None:
        response = self._get(OFF_PRODUCT_URL.format(barcode=barcode), {"fields": OFF_FIELDS})
        if response.status_code == 404:
            return None
        body = self._json(response)
        product = body.get("product")
        if body.get("status") != 1 or not isinstance(product, dict):
            return None
        return {**product, "code": str(body.get("code") or barcode)}

    def products(self, barcodes: list[str]) -> dict[str, RawProduct]:
        """The current data of several products at once, by barcode.

        Unknown products and products that fail (for example rate-limited)
        are left out, so the caller can keep the data it already has.
        """

        def product_or_none(barcode: str) -> RawProduct | None:
            try:
                return self.product(barcode)
            except OpenFoodFactsError:
                return None

        with ThreadPoolExecutor(max_workers=PARALLEL_REQUESTS) as pool:
            found = pool.map(product_or_none, barcodes)
        return {barcode: product for barcode, product in zip(barcodes, found, strict=True) if product is not None}

    def search(self, query: str, category: str = "") -> list[RawProduct]:
        """Search Dutch products that have nutrition values, optionally within one category.

        The category is a tag like "plain-yogurts" or "en:plain-yogurts".
        """
        category_filter = f' categories_tags:"{category_tag(category)}"' if category else ""
        return self._search(f"{query}{category_filter} nutriments: * lang:{OFF_LANGUAGE}")

    def search_category(self, category: str) -> list[RawProduct]:
        """Return Dutch products with nutrition values in one category."""
        return self._search(f'categories_tags:"{category}" nutriments: * lang:{OFF_LANGUAGE}')

    def taxonomy_names(self, tag_type: str, tags: list[str]) -> dict[str, str]:
        """Dutch names of tags (tag_type "categories" or "ingredients") that have one (cached)."""
        now = time.monotonic()
        with self._cache_lock:
            cached = {
                tag: entry[1]
                for tag in tags
                if (entry := self._names.get((tag_type, tag))) is not None and now - entry[0] < TAXONOMY_CACHE_SECONDS
            }
        missing = sorted({tag for tag in tags if tag not in cached})
        if missing:
            fetched = self._fetch_names(tag_type, missing)
            with self._cache_lock:
                for tag in missing:
                    self._names[(tag_type, tag)] = (now, fetched.get(tag))
            cached.update({tag: fetched.get(tag) for tag in missing})
        return {tag: name for tag, name in cached.items() if name is not None}

    def _fetch_names(self, tag_type: str, tags: list[str]) -> dict[str, str]:
        body = self._json(
            self._get(
                OFF_TAXONOMY_URL,
                {"tagtype": tag_type, "tags": ",".join(tags), "lc": OFF_LANGUAGE, "fields": "name"},
            )
        )
        names: dict[str, str] = {}
        for tag, entry in body.items():
            name = entry.get("name", {}).get(OFF_LANGUAGE) if isinstance(entry, dict) else None
            if isinstance(name, str) and name:
                names[tag] = name
        return names

    def _search(self, query: str) -> list[RawProduct]:
        body = self._json(
            self._get(
                OFF_SEARCH_URL,
                {
                    "q": query,
                    "langs": OFF_LANGUAGE,
                    "page": 1,
                    "page_size": OFF_SEARCH_PAGE_SIZE,
                    "fields": OFF_FIELDS,
                },
            )
        )
        hits = body.get("hits")
        return [hit for hit in hits if isinstance(hit, dict) and hit.get("code")] if isinstance(hits, list) else []

    def _get(self, url: str, params: dict[str, Any]) -> requests.Response:
        try:
            return self._session.get(url, params=params, timeout=OFF_TIMEOUT_SECONDS)
        except requests.RequestException as error:
            raise OpenFoodFactsError(f"Could not reach Open Food Facts: {error}") from error

    @staticmethod
    def _json(response: requests.Response) -> dict[str, Any]:
        if response.status_code >= 400:
            raise OpenFoodFactsError(f"Open Food Facts answered with status {response.status_code}")
        try:
            body = response.json()
        except ValueError as error:
            raise OpenFoodFactsError("Open Food Facts sent no valid JSON") from error
        return body if isinstance(body, dict) else {}
