"""Cross-validation of the estimators."""

from nutrition_service.cleaning import parse_product
from nutrition_service.evaluation import evaluate_nova, evaluate_nutrients
from tests.fakes import raw_product


def test_nutrient_estimates_are_compared_with_a_median_baseline() -> None:
    # Sugars follow carbohydrates exactly, so the model must beat the median.
    products = [
        parse_product(raw_product(str(10000000 + i), sugars=i % 20, carbohydrates_100g=i % 20 + 20)) for i in range(40)
    ]

    results = {result.nutrient: result for result in evaluate_nutrients(products)}

    sugars = results["sugars_100g"]
    assert sugars.samples == 40
    assert sugars.mean_absolute_error < sugars.baseline_mean_absolute_error


def test_nova_is_not_evaluated_with_one_group_or_too_few_labels() -> None:
    one_group = [parse_product(raw_product(str(i), nova_group=4)) for i in range(20)]
    few = [parse_product(raw_product(str(i), nova_group=1 + i % 2)) for i in range(4)]

    assert evaluate_nova(one_group) is None
    assert evaluate_nova(few) is None


def test_nova_accuracy_is_compared_with_the_most_common_group() -> None:
    products = [
        parse_product(
            {
                **raw_product(str(i), "chocolademelk" if i % 2 else "halfvolle melk", nova_group=4 if i % 2 else 1),
                "additives_n": 4 if i % 2 else 0,
            }
        )
        for i in range(20)
    ]

    result = evaluate_nova(products)

    assert result is not None
    assert result.samples == 20
    assert result.accuracy > result.baseline_accuracy
