"""Estimates missing NOVA groups and explains each estimate.

Open Food Facts knows the NOVA group (1 unprocessed - 4 ultra-processed) for
part of the products. The batch of comparable products is therefore both
labelled and unlabelled, a natural fit for semi-supervised learning: a
logistic regression is trained on the labelled products and, through
self-training, also learns from the unlabelled ones it is sure about
(NOVA_SELF_TRAINING_THRESHOLD).

The model reads tokens of four kinds: words of the name, categories,
ingredients and the number of additives. For each estimate the tokens that
pushed it most towards the predicted group are returned as reasons, with the
model's confidence, so the app can explain the estimate.
"""

import re
from collections import Counter

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.semi_supervised import SelfTrainingClassifier

from nutrition_service.config import MAX_NOVA_REASONS, NOVA_SELF_TRAINING_THRESHOLD
from nutrition_service.models import NovaReason, NovaReasonKind, Product

NOVA_GROUP_FIELD = "nova_group"
UNLABELLED = -1
TOKEN_SEPARATOR = "|"
WORD = re.compile(r"[a-zà-ÿ]{3,}")


def additives_bucket(count: int) -> str:
    if count == 0:
        return "0"
    return "1-2" if count <= 2 else "3+"


def tokens(product: Product) -> list[str]:
    """The properties the model reads, as `kind|value` tokens."""
    result = [f"name{TOKEN_SEPARATOR}{word}" for word in WORD.findall(product.display_name.lower())]
    result += [f"category{TOKEN_SEPARATOR}{tag}" for tag in product.categories_tags]
    result += [f"ingredient{TOKEN_SEPARATOR}{tag}" for tag in product.ingredients_tags]
    if product.additives_n is not None:
        result.append(f"additives{TOKEN_SEPARATOR}{additives_bucket(product.additives_n)}")
    return result


def identity(values: list[str]) -> list[str]:
    return values


def reason_from_token(token: str) -> NovaReason:
    kind, value = token.split(TOKEN_SEPARATOR, 1)
    label = value
    if kind == "additives":
        label = "geen E-nummers" if value == "0" else f"{value} E-nummers"
    elif kind in {"category", "ingredient"}:
        label = value.split(":", 1)[-1].replace("-", " ")
    reason_kind: NovaReasonKind = kind  # type: ignore[assignment]
    return NovaReason(kind=reason_kind, value=value, label=label)


def mark_estimate(product: Product, group: int, confidence: float, reasons: list[NovaReason]) -> None:
    product.nova_group = group
    product.nova_confidence = round(confidence, 2)
    product.nova_reasons = reasons
    if NOVA_GROUP_FIELD not in product.estimated_fields:
        product.estimated_fields.append(NOVA_GROUP_FIELD)


def estimate_nova_groups(products: list[Product]) -> list[Product]:
    """Estimate the missing NOVA groups of a batch, in place.

    Without any labelled product in the batch the groups stay unknown. When
    every labelled product shares one group there is nothing to learn; the
    group is then used with the share of labelled products as confidence and
    "similar products" as the reason.
    """
    missing = [product for product in products if product.nova_group is None]
    labels = [product.nova_group for product in products if product.nova_group is not None]
    if not missing or not labels:
        return products

    if len(set(labels)) == 1:
        group = labels[0]
        confidence = len(labels) / len(products)
        reason = NovaReason(
            kind="similar_products",
            value=str(group),
            label=f"vergelijkbare producten zitten allemaal in groep {group}",
        )
        for product in missing:
            mark_estimate(product, group, confidence, [reason])
        return products

    vectorizer = TfidfVectorizer(analyzer=identity, lowercase=False)
    matrix = vectorizer.fit_transform([tokens(product) for product in products])
    targets = np.array([UNLABELLED if product.nova_group is None else product.nova_group for product in products])

    model = SelfTrainingClassifier(
        estimator=LogisticRegression(max_iter=1000),
        threshold=NOVA_SELF_TRAINING_THRESHOLD,
    )
    model.fit(matrix, targets)
    classes = [int(group) for group in model.classes_]
    coefficients = model.estimator_.coef_
    vocabulary = vectorizer.get_feature_names_out()

    for index, product in enumerate(products):
        if product.nova_group is not None and NOVA_GROUP_FIELD not in product.estimated_fields:
            continue
        row = matrix[index]
        probabilities = model.predict_proba(row)[0]
        best = int(probabilities.argmax())
        # A binary logistic regression has one coefficient row, for the second class.
        if coefficients.shape[0] == 1:
            weights = coefficients[0] if best == 1 else -coefficients[0]
        else:
            weights = coefficients[best]
        contributions = row.multiply(weights).toarray()[0]
        strongest = [int(i) for i in contributions.argsort()[::-1] if contributions[i] > 0][:MAX_NOVA_REASONS]
        reasons = [reason_from_token(str(vocabulary[i])) for i in strongest]
        mark_estimate(product, classes[best], float(probabilities[best]), reasons)

    return products


def label_distribution(products: list[Product]) -> Counter[int]:
    return Counter(product.nova_group for product in products if product.nova_group is not None)
