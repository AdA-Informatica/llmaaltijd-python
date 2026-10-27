from nutrition_service.nutrition.config import PRICE_STATUS_NOT_USED


def calculate_price_score(product) -> dict:
    """Calculate the price score of a product.

    Version 1 has no reliable price source, so the price is not used yet.
    A future version scores the price per kg relative to comparable search results.
    """
    return {"status": PRICE_STATUS_NOT_USED, "score": None}
