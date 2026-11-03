# Nutrition Service

The app's only source of product data: Dutch Open Food Facts products, cleaned, completed with machine
learning (nutrients, NOVA groups) and scored, plus alternatives and recommendations. Built with FastAPI and managed with uv.

## Development

Requires Python 3.13 or newer and uv.

```sh
uv sync --group dev
uv run uvicorn nutrition_service.app:app --host 127.0.0.1 --port 8100 --reload
```

Or start the development container:

```sh
docker compose up --build
```

The container exposes host port `8100` by default and listens on port `5678`
internally. Set `APP_PORT` to change the host port.

## Production

```sh
uv sync --locked --no-dev
uv run --no-sync nutrition-service
```

The production launcher listens on `0.0.0.0:5678` with automatic reload disabled.
Both Docker image targets use `nutrition_service.app:app`.

Build and publish the configured production image, then deploy it:

```sh
docker compose -f compose.build.yaml build --push app
docker compose -f compose.production.yaml up -d
```

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Service health |
| GET | `/barcode?barcode=8712800032359` | One product: cleaned values, estimates, NOVA group with reasons, serving size, Prep-score |
| GET | `/products/search?q=yoghurt` | Dutch products ranked by Prep-score |
| GET | `/products/alternatives?barcode=8712800032359` | Comparable products with a clearly better Prep-score |
| POST | `/recommendations` | Products for a user from implicit feedback, with a cold-start fallback |
| GET | `/evaluation?q=yoghurt` | Cross-validated quality of the nutrient and NOVA estimates |

Interactive API documentation is available at `/docs`.

## How it works

Every product goes through the same steps (`catalog.py`), so it scores the same everywhere:

1. **Open Food Facts** (`open_food_facts.py`): the product API (v2) is the source of truth for a product;
   Search-a-licious finds products and supplies training batches. Its index can lag behind, so shown search
   results are refreshed from the product API. Dutch products and names only.
2. **Cleaning** (`cleaning.py`): kJ is converted to kcal, salt and sodium are derived from each other, and
   impossible values (out of range, a part larger than its whole, energy that doesn't match the
   macronutrients) are dropped and listed in `rejected_fields`. Duplicates are merged.
3. **Estimation**: missing nutrients with a random forest per nutrient (`nutrients.py`); missing NOVA groups
   with semi-supervised self-training on name, categories, ingredients and additives (`nova.py`), returned
   with a confidence and the properties that weighed most (`nova_reasons`). Estimates are listed in
   `estimated_fields`.
4. **Prep-score** (`scoring.py`): an explainable health score; every factor reports its points.
5. **Alternatives** (`alternatives.py`): same category, at least 10 points better (also on known values
   alone), most alike nutrient profile (k-nearest neighbours) and name first.
6. **Recommendations** (`recommendations.py`): matrix factorization of the user-product interactions; new
   users get what others like, and without history the best products from meal-prep staples (cold start).
7. **Evaluation** (`evaluation.py`): cross-validation of both estimators against simple baselines, also from
   the command line: `uv run python -m nutrition_service.evaluation yoghurt`.

All thresholds and weights live in `config.py`.

## Structure

- `src/nutrition_service/app.py`: HTTP routes.
- `src/nutrition_service/catalog.py`: the steps every product goes through.
- `src/nutrition_service/models.py`: typed products, scores and API responses.
- `tests/`: one test module per step, plus API tests against a fake Open Food Facts (`tests/fakes.py`).

## Tests and checks

```sh
uv run --group dev pytest
uv run --group dev mypy
uv run --group dev ruff check src tests
```
