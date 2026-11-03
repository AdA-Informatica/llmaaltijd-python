from nutrition_service.nova_classifier import predict_products
from nutrition_service.nutrition.schemas import Product
from nutrition_service.prediction_schemas import NovaProductInput

# Open Food Facts key of the NOVA group. Listed in estimated_fields when predicted.
NOVA_GROUP_FIELD = "nova_group"

# Extra search filter: only products that already have a NOVA group.
NOVA_GROUP_FILTER = f"{NOVA_GROUP_FIELD}:*"


def category_text(categories_tags: list[str]) -> str:
    """Turn tags like 'en:hazelnut-spreads' into 'hazelnut spreads'."""
    return " ".join(
        tag.split(":", 1)[-1].replace("-", " ") for tag in categories_tags
    )


def to_nova_input(product: Product) -> NovaProductInput:
    return NovaProductInput(
        barcode=product.code,
        product_name=product.product_name,
        categories=category_text(product.categories_tags),
        nova_groups=product.nova_group,
    )


def estimate_nova_group(product: Product, similar_products: list[Product]) -> Product:
    """Estimate a missing NOVA group with the NOVA classifier.

    The classifier learns from similar products that do have a NOVA group.
    Without any of those the group stays unknown.
    """
    if product.nova_group is not None:
        return product

    labeled = [item for item in similar_products if item.nova_group is not None]
    if not labeled:
        return product

    predictions = predict_products(
        [to_nova_input(product)] + [to_nova_input(item) for item in labeled]
    )

    product.nova_group = predictions[0].product.nova_groups
    product.estimated_fields.append(NOVA_GROUP_FIELD)
    return product


def estimate_nova_groups(products: list[Product]) -> list[Product]:
    """Estimate missing NOVA groups in a batch, learning from the products in it that have one.

    Without any labeled product in the batch the groups stay unknown.
    """
    missing = [product for product in products if product.nova_group is None]
    if not missing or len(missing) == len(products):
        return products

    predictions = predict_products([to_nova_input(product) for product in products])

    for product, prediction in zip(products, predictions, strict=True):
        if product.nova_group is None:
            product.nova_group = prediction.product.nova_groups
            product.estimated_fields.append(NOVA_GROUP_FIELD)

    return products
