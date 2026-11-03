# Nutrition Service

Python API for product nutrition lookup, missing-nutrient estimation, Prep-scores,
category matching, and NOVA classification. Built with FastAPI and managed with uv.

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
| GET | `/health` | Service health and category model metadata |
| GET | `/products/search?q=chocolate` | Products ranked by Prep-score |
| GET | `/barcode?barcode=3017624010701` | Product nutrition, Prep-score and serving size |
| GET | `/products/alternatives?barcode=8712800032359` | Comparable products with a clearly better Prep-score |
| GET | `/search?search_terms=chocolate` | Product search without Prep-scores |
| POST | `/v1/category-predictions` | Match a product against an expected category |
| POST | `/v1/nova-predictions` | Estimate missing NOVA groups |

Interactive API documentation is available at `/docs`.

## Structure

- `src/nutrition_service/app.py`: application and route registration.
- `src/nutrition_service/category_classifier.py`: category matching.
- `src/nutrition_service/nova_classifier.py`: NOVA group prediction.
- `src/nutrition_service/prediction_schemas.py`: prediction request and response models.
- `src/nutrition_service/nutrition/`: product lookup, nutrient estimation, scoring,
  configuration, and HTTP routes.
- `tests/`: application route tests and nutrition tests.

Nutrition lookup uses Open Food Facts. Set `OFF_USER_AGENT` to identify your
deployment when making upstream requests. Dependencies are defined in
`pyproject.toml` and pinned in `uv.lock`.

## Tests

```sh
uv run --group dev pytest
```
