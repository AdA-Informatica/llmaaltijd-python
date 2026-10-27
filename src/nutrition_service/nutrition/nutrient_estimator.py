import math
from typing import Any

from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline

from nutrition_service.nutrition.schemas import NUTRIENT_DEFAULTS

# Use the Open Food Facts nutriment keys as both model targets and features.
NUTRIENTS = tuple(NUTRIENT_DEFAULTS)
MIN_TRAINING_SAMPLES = 20
MIN_KNOWN_FEATURES = 2
MODEL_TREES = 100


def nutrient_value(product, keys: tuple[str, ...]) -> float | None:
    """Return a finite numeric nutrition value, or None when it is absent."""
    nutriments = product.nutriments or {}
    for key in keys:
        raw_value = nutriments.get(key)
        if raw_value is None:
            continue
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(value):
            return value
    return None


def predict_missing_values(products):
    """Train per-nutrient models from the batch and estimate missing values.

    Products with known target values provide training examples. Products with
    missing target values are only updated when a model has enough examples and
    the product has enough known features to make a useful prediction.
    """
    models: dict[str, tuple[list[str], Any]] = {}
    nutrient_names = list(NUTRIENTS)

    # Train one model per nutrient using products that already have that value.
    for target_name in nutrient_names:
        target_keys = (target_name,)
        feature_names = [name for name in nutrient_names if name != target_name]
        training_rows = []
        target_values = []

        for product in products:
            target = nutrient_value(product, target_keys)
            if target is None:
                continue

            row = [nutrient_value(product, (name,)) for name in feature_names]
            if sum(value is not None for value in row) < MIN_KNOWN_FEATURES:
                continue

            training_rows.append(
                [math.nan if value is None else value for value in row]
            )
            target_values.append(target)

        if len(training_rows) < MIN_TRAINING_SAMPLES:
            continue

        model = make_pipeline(
            SimpleImputer(strategy="median"),
            RandomForestRegressor(
                n_estimators=MODEL_TREES,
                min_samples_leaf=2,
                random_state=42,
                n_jobs=1,
            ),
        )
        model.fit(training_rows, target_values)
        models[target_name] = (feature_names, model)

    # Fill missing values in each product and list the fields that were estimated.
    for product in products:
        product.estimated_fields = []

        for target_name in nutrient_names:
            target_keys = (target_name,)
            if nutrient_value(product, target_keys) is not None:
                continue

            trained = models.get(target_name)
            if trained is None:
                continue

            feature_names, model = trained
            feature_values = [
                nutrient_value(product, (name,)) for name in feature_names
            ]
            if sum(value is not None for value in feature_values) < MIN_KNOWN_FEATURES:
                continue

            row = [math.nan if value is None else value for value in feature_values]
            prediction = float(model.predict([row])[0])
            maximum = 900.0 if target_name == "energy-kcal_100g" else 100.0
            prediction = max(0.0, min(prediction, maximum))

            # Use the original Open Food Facts key in the product's nutriments dict.
            product.nutriments[target_keys[0]] = round(prediction, 2)
            product.estimated_fields.append(target_name)

    return products
