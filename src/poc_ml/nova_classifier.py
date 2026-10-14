from datetime import datetime, timezone

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline

from .schemas import NovaProductInput, NovaProductPrediction


USED_FIELDS = ["product_name", "brands", "categories", "ingredients_text"]


"""Combine the product fields used by the NOVA classifier."""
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


""" Split the products into labeled and unlabeled products and predict the NOVA group for the unlabeled products. """
def predict_products(products: list[NovaProductInput]) -> list[NovaProductPrediction]:
    # Split the products into labeled and unlabeled products
    labeled_products = [product for product in products if product.nova_groups is not None]
    products_to_estimate = [product for product in products if product.nova_groups is None]


    # Train a model on the labeled products
    model = None
    if products_to_estimate:
        labels = [product.nova_groups for product in labeled_products]
        if len(set(labels)) < 2:
            SINGLE_LABEL = labels[0]
            print(f"Only one label found in the labeled products: {SINGLE_LABEL}. All unlabeled products will be assigned this label.")
        else:
            SINGLE_LABEL = None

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
                    predicted_at=datetime.now(timezone.utc),
                )
            )
            continue

        # If the product doesn't have a NOVA group, we need to estimate it
        if SINGLE_LABEL is not None:
            updated_product = product.model_copy(update={"nova_groups": SINGLE_LABEL})

            predictions.append(
                NovaProductPrediction(
                    product=updated_product,
                    confidence=1.0,
                    used_fields=[],
                    estimated=True,
                    predicted_at=datetime.now(timezone.utc),
                )
            )

            print(f"Assigned single label {SINGLE_LABEL} to product {product.barcode}.")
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