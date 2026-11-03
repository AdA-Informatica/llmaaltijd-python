"""Estimates missing nutrition values with machine learning.

For every nutrient a random forest learns that nutrient from the other
nutrients of comparable products (the batch: search results for the same
product name or category). Products that miss the nutrient get the
prediction, clamped to its physical range, and the key is listed in
`estimated_fields` so the app can mark it as an estimate.
"""

import math

from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline, make_pipeline

from nutrition_service.cleaning import number
from nutrition_service.config import (
    MAX_GRAMS_PER_100G,
    MAX_KCAL_PER_100G,
    MIN_KNOWN_FEATURES,
    MIN_TRAINING_SAMPLES,
    MODEL_TREES,
    NUTRIENT_KEYS,
)
from nutrition_service.models import Product


def nutrient_value(product: Product, key: str) -> float | None:
    """A finite value of a nutrient, or None when it is unknown."""
    return number(product.nutriments.get(key))


def feature_row(product: Product, features: list[str]) -> list[float]:
    return [math.nan if (value := nutrient_value(product, key)) is None else value for key in features]


def train(products: list[Product], target: str) -> tuple[list[str], Pipeline] | None:
    """A model for one nutrient, or None with fewer than MIN_TRAINING_SAMPLES examples."""
    features = [key for key in NUTRIENT_KEYS if key != target]
    rows: list[list[float]] = []
    targets: list[float] = []

    for product in products:
        value = nutrient_value(product, target)
        if value is None or target in product.estimated_fields:
            continue
        row = feature_row(product, features)
        if sum(not math.isnan(cell) for cell in row) < MIN_KNOWN_FEATURES:
            continue
        rows.append(row)
        targets.append(value)

    if len(rows) < MIN_TRAINING_SAMPLES:
        return None

    model = make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True),
        RandomForestRegressor(n_estimators=MODEL_TREES, min_samples_leaf=2, random_state=42, n_jobs=1),
    )
    model.fit(rows, targets)
    return features, model


def predict_missing_values(products: list[Product]) -> list[Product]:
    """Fill missing nutrients of every product in the batch, in place.

    Products that miss too many other nutrients (MIN_KNOWN_FEATURES) are left
    as they are: a prediction from almost nothing is not a useful estimate.
    """
    for target in NUTRIENT_KEYS:
        if all(nutrient_value(product, target) is not None for product in products):
            continue

        trained = train(products, target)
        if trained is None:
            continue
        features, model = trained

        for product in products:
            if nutrient_value(product, target) is not None:
                continue
            row = feature_row(product, features)
            if sum(not math.isnan(cell) for cell in row) < MIN_KNOWN_FEATURES:
                continue

            maximum = MAX_KCAL_PER_100G if target == "energy-kcal_100g" else MAX_GRAMS_PER_100G
            prediction = float(model.predict([row])[0])
            product.nutriments[target] = round(max(0.0, min(prediction, maximum)), 2)
            product.estimated_fields.append(target)

    return products
