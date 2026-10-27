import hashlib
import re
from dataclasses import dataclass

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

from nutrition_service.prediction_schemas import ProductInput

MODEL_SIGNATURE = b"open-food-facts-taxonomy-tfidf-v1"


@dataclass(frozen=True)
class Prediction:
    """Result of a category prediction."""

    category: str
    confidence: float
    alternatives: list[tuple[str, float]]
    used_fields: list[str]


def normalize_category(category: str) -> str:
    without_language = re.sub(r"^[a-z]+:", "", category.lower())

    return without_language.replace("-", " ").replace("_", " ").strip()


def build_product_text(product: ProductInput) -> tuple[str, list[str]]:
    fields = {
        "product_name": product.product_name,
        "brands": product.brands,
        "categories": " ".join(
            normalize_category(category) for category in product.categories
        ),
        "ingredients_text": product.ingredients_text,
    }
    filled = {name: value for name, value in fields.items() if value.strip()}

    return " ".join(filled.values()).lower(), list(filled)


def _confidence(similarity: float, base: float, cap: float) -> float:
    return min(cap, base + similarity * 0.4)


class ProductCategoryClassifier:
    name = "open-food-facts-taxonomy-tfidf"
    version = hashlib.sha256(MODEL_SIGNATURE).hexdigest()[:12]

    def predict(self, product: ProductInput, expected_category: str) -> Prediction:
        text, used_fields = build_product_text(product)
        categories = list(dict.fromkeys(product.categories))

        text_similarity, category_similarities = self._similarities(
            expected_category, text, categories
        )

        ranked_categories = sorted(
            zip(categories, category_similarities, strict=True),
            key=lambda item: item[1],
            reverse=True,
        )

        category, confidence = self._decide(
            product, expected_category, categories, text_similarity, ranked_categories
        )
        alternatives = [
            (name, round(float(score), 4))
            for name, score in ranked_categories
            if name != category
        ][:3]

        return Prediction(
            category=category,
            confidence=round(float(confidence), 4),
            alternatives=alternatives,
            used_fields=used_fields,
        )

    def _decide(
        self,
        product: ProductInput,
        expected_category: str,
        categories: list[str],
        text_similarity: float,
        ranked_categories: list[tuple[str, float]],
    ) -> tuple[str, float]:

        # 1. Exact match with the categories from the product.
        if expected_category in categories:
            return expected_category, 0.99

        # 2. Own (Custom) categorie, that literally appears in text.
        if self._is_custom_match(product, expected_category):
            return expected_category, 0.92

        # 3. No exact match, but the product has categories.
        if ranked_categories:
            closest_category, category_similarity = ranked_categories[0]
            similarity = max(text_similarity, category_similarity)

            if similarity >= 0.62:
                confidence = _confidence(similarity, 0.55, 0.94)
                return expected_category, confidence

            confidence = min(0.9, max(0.05, category_similarity))
            return expected_category, confidence

        # 4. No category: Only the product text is able to help.
        if text_similarity >= 0.62:
            confidence = _confidence(text_similarity, 0.5, 0.9)
            return expected_category, confidence

        return "unknown", max(0.0, text_similarity)

    @staticmethod
    def _is_custom_match(product: ProductInput, expected_category: str) -> bool:
        if not expected_category.startswith("custom"):
            return False

        searchable = f"{product.product_name} {product.ingredients_text}".lower()
        return normalize_category(expected_category) in searchable

    @staticmethod
    def _similarities(
        expected_category: str, text: str, categories: list[str]
    ) -> tuple[float, list[float]]:
        documents = [
            normalize_category(expected_category) or "unknown category",
            text or "unknown product",
            *(normalize_category(category) for category in categories),
        ]
        vectors = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(2, 5),
            strip_accents="unicode",
            sublinear_tf=True,
        ).fit_transform(documents)

        scores = cosine_similarity(vectors[0:1], vectors[1:]).flatten().tolist()
        return scores[0], scores[1:]
