from datetime import datetime, timezone

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from llmaaltijd_python.schemas import ProductInput, ProductPrediction


USED_FIELDS = ["product_name", "brands", "categories", "ingredients_text"]


def product_to_text(product: ProductInput) -> str:
    """Combine the product fields used by the NOVA classifier."""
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
    for product in products:
        if product.nova_groups is not None:
            predictions.append(
                ProductPrediction(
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
            ProductPrediction(
                product=updated_product,
                confidence=float(probabilities[best_index]),
                used_fields=USED_FIELDS,
                estimated=True,
                predicted_at=datetime.now(timezone.utc),
            )
        )

    return predictions