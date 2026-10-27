from datetime import datetime, timezone

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from .prediction_schemas import NovaProductInput, NovaProductPrediction

USED_FIELDS = ["product_name", "brands", "categories", "ingredients_text"]


def product_to_text(product: NovaProductInput) -> str:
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


def predict_products(products: list[NovaProductInput]) -> list[NovaProductPrediction]:
    """Split the products into labeled and unlabeled products and predict the NOVA group for the unlabeled products."""
    # Split the products into labeled and unlabeled products
    labeled_products = [
        product for product in products if product.nova_groups is not None
    ]
    products_to_estimate = [
        product for product in products if product.nova_groups is None
    ]

    # Train a model on the labeled products
    model = None
    if products_to_estimate:
        labels = [product.nova_groups for product in labeled_products]
        if len(set(labels)) < 2:
            single_label = labels[0]
            print(
                f"Only one label found in the labeled products: {single_label}. All unlabeled products will be assigned this label."
            )
        else:
            single_label = None

            model = make_pipeline(
                TfidfVectorizer(),
                LogisticRegression(max_iter=1000),
            )
            model.fit(
                [product_to_text(product) for product in labeled_products],
                labels,
            )

    # Predict the NOVA group for the unlabeled products
    predictions: list[NovaProductPrediction] = []
    for product in products:
        # If the product already has a NOVA group, we don't need to estimate it
        if product.nova_groups is not None:
            predictions.append(
                NovaProductPrediction(
                    product=product,
                    confidence=1.0,
                    used_fields=[],
                    estimated=False,
                    predicted_at=None,
                )
            )
            continue

        # If the product doesn't have a NOVA group, we need to estimate it
        if single_label is not None:
            updated_product = product.model_copy(update={"nova_groups": single_label})

            predictions.append(
                NovaProductPrediction(
                    product=updated_product,
                    confidence=1.0,
                    used_fields=[],
                    estimated=True,
                    predicted_at=datetime.now(timezone.utc),
                )
            )

            print(f"Assigned single label {single_label} to product {product.barcode}.")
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
