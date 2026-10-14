from datetime import datetime, timezone

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from .schemas import NovaProductInput, NovaProductPrediction


USED_FIELDS = ["product_name", "brands", "categories", "ingredients_text"]


def product_to_text(product: ProductInput) -> str:
def product_to_text(product: NovaProductInput) -> str:
    return " ".join(
        value.strip()
        for value in (
            product.product_name,
            product.brands,
            product.categories,
            product.ingredients_text,
        )
        if value and value.strip()
    )


def predict_products(products: list[ProductInput]) -> list[ProductPrediction]:
    """Keep known NOVA groups and estimate missing ones, preserving input order."""
def predict_products(products: list[NovaProductInput]) -> list[NovaProductPrediction]:
    labeled_products = [product for product in products if product.nova_groups is not None]
    products_to_estimate = [product for product in products if product.nova_groups is None]


    model = None
    if products_to_estimate:
        labels = [product.nova_groups for product in labeled_products]
        if len(set(labels)) < 2:
            raise ValueError("At least two different labeled NOVA groups are needed to estimate products.")

        model = make_pipeline(
            TfidfVectorizer(),
            LogisticRegression(max_iter=1000),
        )
        model.fit(
            [product_to_text(product) for product in labeled_products],
            labels,
        )

    predictions: list[ProductPrediction] = []
    predictions: list[NovaProductPrediction] = []
    for product in products:
        if product.nova_groups is not None:
            predictions.append(
                NovaProductPrediction(
                    product=product,
                    confidence=1.0,
                    used_fields=[],
                    estimated=False,
                    predicted_at=datetime.now(timezone.utc),
                )
            )
            continue

        assert model is not None
        text = product_to_text(product)
        probabilities = model.predict_proba([text])[0]
        best_index = int(probabilities.argmax())
        estimated_group = int(model[-1].classes_[best_index])
        updated_product = product.model_copy(update={"nova_groups": estimated_group})

        predictions.append(
            NovaProductPrediction(
                product=updated_product,
                confidence=float(probabilities[best_index]),
                used_fields=USED_FIELDS,
                estimated=True,
                predicted_at=datetime.now(timezone.utc),
            )
        )

    return predictions