# LLMaaltijd nutrition service

This is the product data service of LLMaaltijd, the meal-prep app (BP5 AI Food Prep). It's the app's only source of
product data. It fetches Dutch products from Open Food Facts, cleans them, fills in missing values with machine
learning (nutrients, NOVA groups), and gives each product a Prep-score. It also finds better alternatives and
recommends products.

The web app [llmaaltijd-laravel](https://github.com/AdA-Informatica/llmaaltijd-laravel) is the only client. Users
never talk to this service directly.

| Part | Technology |
| --- | --- |
| API | FastAPI with Pydantic models, served by Uvicorn |
| Machine learning | scikit-learn |
| Data | Open Food Facts APIs; no database of its own, only in-memory caches |
| Tooling | uv for dependencies, pytest, mypy (strict), ruff |

## Quick start

You need Docker (Docker Desktop on macOS and Windows) and Git.

```sh
git clone git@github.com:AdA-Informatica/llmaaltijd-python.git
cd llmaaltijd-python
docker compose up --build
```

The service runs at <http://localhost:8100>.
- <http://localhost:8100/health> confirms it's up.
- <http://localhost:8100/docs> is the interactive API documentation.

Your checkout is mounted into the container and Uvicorn runs with `--reload`, so code changes apply straight away.
The service listens on port 5678 inside the container; set `APP_PORT` to use a host port other than 8100.

The Laravel app reaches this service at `http://host.docker.internal:8100`. Start this service before the Laravel
app.

### Without Docker

You need Python 3.13 and [uv](https://docs.astral.sh/uv/).

```sh
uv sync --group dev
uv run uvicorn nutrition_service.app:app --host 127.0.0.1 --port 8100 --reload
```

## Daily commands

Run these on your own computer after `uv sync --group dev`. uv installs the right Python version and the
dependencies into `.venv`.

```sh
uv run pytest                                          # all tests
uv run pytest tests/test_alternatives.py -k category   # one file or test
uv run mypy                                            # strict type check of src and tests
uv run ruff check . && uv run ruff format .            # lint and format
uv run python -m nutrition_service.evaluation yoghurt  # cross-validated quality of the estimators
```

To run the tests in the container: `docker compose exec app python -m pytest`. Use uv on your own computer for
mypy, because mypy sometimes crashes in the container on Docker Desktop.

Add a dependency with `uv add <package>` (or `uv add --group dev <package>` for tooling). Commit both
`pyproject.toml` and `uv.lock`; the Docker images install exactly what's in the lock file.

## Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Service health |
| GET | `/barcode?barcode=8712800032359` | One product: cleaned values, estimates, NOVA group with reasons, serving size, Prep-score |
| GET | `/products/search?q=yoghurt&category=plain-yogurts` | Dutch products ranked by Prep-score, with Dutch category names; `category` is optional |
| GET | `/products/alternatives?barcode=8712800032359` | Comparable products with a clearly better Prep-score |
| POST | `/recommendations` | Products for a user from implicit feedback, with a cold-start fallback |
| GET | `/evaluation?q=yoghurt` | Cross-validated quality of the nutrient and NOVA estimates |

If Open Food Facts fails or rate-limits, the endpoints answer 502 with the reason in `detail`.

## How it works

Every product goes through the same steps (`catalog.py`), so it scores the same everywhere:

1. **Open Food Facts** (`open_food_facts.py`)
   - The product API (v2) is the source of truth for a product.
   - Search-a-licious finds products and supplies training batches. Its index can lag behind, so the search
     results that are shown are refreshed from the product API.
   - The taxonomy API gives the Dutch names of categories and ingredients.
   - Only Dutch products and names are used.
2. **Cleaning** (`cleaning.py`)
   - kJ is converted to kcal, and salt and sodium are derived from each other.
   - Impossible values are dropped and listed in `rejected_fields`: out of range, a part larger than its whole,
     or energy that doesn't match the macronutrients.
   - Duplicate products are merged.
3. **Estimation**
   - Missing nutrients come from a random forest per nutrient (`nutrients.py`).
   - Missing NOVA groups come from semi-supervised self-training on name, categories, ingredients and additives
     (`nova.py`). Each estimate comes with a confidence and the properties that weighed most (`nova_reasons`).
   - Every estimated value is listed in `estimated_fields`.
4. **Prep-score** (`scoring.py`): an explainable health score in which every factor reports its points.
5. **Alternatives** (`alternatives.py`): products from the same category that are at least 10 points better
   (also when only known values count), most alike nutrient profile (k-nearest neighbours) and name first.
6. **Recommendations** (`recommendations.py`): matrix factorization of the user-product interactions.
   - New users get what other users like.
   - Without any history (cold start), users get the best products from meal-prep staples.
7. **Evaluation** (`evaluation.py`): cross-validation of both estimators against simple baselines.

All thresholds, weights and Open Food Facts settings live in `config.py`. To use another Open Food Facts field,
add it to `OFF_FIELDS` there and to the `Product` model in `models.py`.

## Open Food Facts limits

Open Food Facts rate-limits by IP address (HTTP 429), and a whole team on one network shares that limit. The
service limits what it asks for:
- Products are cached for an hour.
- Dutch names are cached for a day, and only new tags are requested.
- A bulk refresh skips products that fail instead of failing as a whole.

The caches are in memory, so a restart (also a `--reload` after a code change) empties them. If you get 429s,
wait a few minutes.

The tests never call Open Food Facts. They use `tests/fakes.py`, a fake source that implements the same
`ProductSource` protocol.

## Project structure

| Path | Contents |
| --- | --- |
| `src/nutrition_service/app.py` | HTTP routes, input validation, error handling |
| `src/nutrition_service/catalog.py` | The steps every product goes through (the facade the routes call) |
| `src/nutrition_service/models.py` | Typed products, scores and API responses |
| `src/nutrition_service/config.py` | All constants |
| `src/nutrition_service/<step>.py` | One module per step from [How it works](#how-it-works) |
| `tests/` | One test module per step, plus API tests (`test_api.py`) against `tests/fakes.py` |

## Conventions

- **Types:** every function is typed, and `mypy --strict` must pass. Use Pydantic models for API data and
  TypedDicts for score structures.
- **Docs and copy:** every module and public function has a docstring. Text that users see is Dutch.
- **Constants:** no magic numbers in the code; they belong in `config.py`.
- **Before a PR:** run pytest, mypy and ruff.
- **Branches:** branch from `develop` (`feature/…`, `hotfix/…`, `docs/…`) and open a PR into `develop`.

## Production

Production uses the `production` stage of the `Dockerfile`: no dev dependencies, compiled bytecode, a non-root
user, and no reload. Build and publish the image (amd64 and arm64), then start it on the server:

```sh
docker compose -f compose.build.yaml build --push app
docker compose -f compose.production.yaml up -d
```

Rebuild the image after every merge into the production branch; the server pulls `ka07ne/python-llmaaltijd:latest`
on start. Without Docker, `uv sync --locked --no-dev && uv run --no-sync nutrition-service` starts the same service
on `0.0.0.0:5678`.
