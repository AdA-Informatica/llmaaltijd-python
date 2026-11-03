"""Evaluates the estimators by cross-validation on real Open Food Facts data.

Both estimators learn from a batch of comparable products, so they are
evaluated the same way: known values (or NOVA groups) of one fold are hidden,
the estimator fills them from the rest of the batch, and the estimate is
compared with the hidden truth. A simple baseline (median value, most common
NOVA group) shows whether the model adds anything.

Run it for a search term with `python -m nutrition_service.evaluation yoghurt`
or call GET /evaluation?q=yoghurt.
"""

import statistics
import sys
from collections import Counter

from sklearn.model_selection import KFold

from nutrition_service.config import EVALUATION_FOLDS, NUTRIENT_KEYS
from nutrition_service.models import NovaEvaluation, NutrientEvaluation, Product
from nutrition_service.nova import estimate_nova_groups
from nutrition_service.nutrients import nutrient_value, predict_missing_values

# Salt and sodium are derived from each other, so they are hidden together.
LINKED_NUTRIENTS = {"salt_100g": "sodium_100g", "sodium_100g": "salt_100g"}


def folds_of(indexes: list[int], folds: int) -> list[tuple[list[int], list[int]]]:
    splitter = KFold(n_splits=folds, shuffle=True, random_state=42)
    return [([indexes[i] for i in train], [indexes[i] for i in test]) for train, test in splitter.split(indexes)]


def evaluate_nutrients(products: list[Product], folds: int = EVALUATION_FOLDS) -> list[NutrientEvaluation]:
    """Mean absolute error per nutrient, next to that of predicting the median."""
    results: list[NutrientEvaluation] = []

    for target in NUTRIENT_KEYS:
        known = [index for index, product in enumerate(products) if nutrient_value(product, target) is not None]
        if len(known) < folds * 2:
            continue

        errors: list[float] = []
        baseline_errors: list[float] = []
        for train, test in folds_of(known, folds):
            batch = [product.model_copy(deep=True) for product in products]
            for index in test:
                batch[index].nutriments[target] = None
                if target in LINKED_NUTRIENTS:
                    batch[index].nutriments[LINKED_NUTRIENTS[target]] = None
            predict_missing_values(batch)
            median = statistics.median(nutrient_value(products[index], target) or 0.0 for index in train)

            for index in test:
                truth = nutrient_value(products[index], target) or 0.0
                estimate = nutrient_value(batch[index], target)
                if estimate is not None:
                    errors.append(abs(estimate - truth))
                    baseline_errors.append(abs(median - truth))

        if errors:
            results.append(
                NutrientEvaluation(
                    nutrient=target,
                    samples=len(errors),
                    mean_absolute_error=round(statistics.fmean(errors), 2),
                    baseline_mean_absolute_error=round(statistics.fmean(baseline_errors), 2),
                )
            )

    return results


def evaluate_nova(products: list[Product], folds: int = EVALUATION_FOLDS) -> NovaEvaluation | None:
    """Accuracy of the NOVA estimate, next to always guessing the most common group."""
    labelled = [index for index, product in enumerate(products) if product.nova_group is not None]
    if len(labelled) < folds * 2 or len({products[index].nova_group for index in labelled}) < 2:
        return None

    correct = 0
    baseline_correct = 0
    for train, test in folds_of(labelled, folds):
        batch = [product.model_copy(deep=True) for product in products]
        for index in test:
            batch[index].nova_group = None
        estimate_nova_groups(batch)
        most_common = Counter(products[index].nova_group for index in train).most_common(1)[0][0]

        for index in test:
            correct += batch[index].nova_group == products[index].nova_group
            baseline_correct += most_common == products[index].nova_group

    return NovaEvaluation(
        samples=len(labelled),
        accuracy=round(correct / len(labelled), 3),
        baseline_accuracy=round(baseline_correct / len(labelled), 3),
    )


def main() -> None:
    """Print the evaluation for the search term given on the command line."""
    from nutrition_service.catalog import Catalog
    from nutrition_service.open_food_facts import OpenFoodFacts

    query = " ".join(sys.argv[1:]) or "yoghurt"
    print(Catalog(OpenFoodFacts()).evaluate(query).model_dump_json(indent=2))


if __name__ == "__main__":
    main()
