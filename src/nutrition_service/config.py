"""Central configuration of the nutrition service.

Every threshold, weight and limit lives in this module, so each rule can be
explained and changed in one place. Values marked "project choice" are our
own decisions; the others cite their source.
"""

from typing import Final

PREP_SCORE_VERSION = "1.1"

# Status keys returned by the API. Laravel translates these for the user.
STATUS_OK = "ok"
STATUS_INSUFFICIENT_DATA = "insufficient_data"
PRICE_STATUS_NOT_USED = "not_used"

# How the health score works (version 1.1), following the idea of Nutri-Score:
# a product starts at 100 points, loses points on what you should limit and
# gains points on what is good for you. The result is kept between 0 and 100.
#
# Every factor first gets a score from 0 to 100: "best" gives 100, "worst"
# gives 0, values in between are linear. "points" is the most a factor can
# take away (limit) or add (bonus).
KIND_LIMIT: Final = "limit"
KIND_BONUS: Final = "bonus"
MAX_HEALTH_SCORE = 100

# Limit factors per 100 g. Sugars, saturated fat and salt: UK FSA traffic
# light thresholds (low / high). Energy: project choice.
LIMIT_FACTORS: dict[str, dict[str, float | int | str]] = {
    "sugars": {"nutriment": "sugars_100g", "best": 5.0, "worst": 22.5, "points": 50},
    "saturated_fat": {
        "nutriment": "saturated-fat_100g",
        "best": 1.5,
        "worst": 5.0,
        "points": 50,
    },
    "salt": {"nutriment": "salt_100g", "best": 0.3, "worst": 1.5, "points": 40},
    "energy": {
        "nutriment": "energy-kcal_100g",
        "best": 100.0,
        "worst": 400.0,
        "points": 30,
    },
}

# Drinks are judged per 100 ml with stricter thresholds, like Nutri-Score does.
# Sugars, saturated fat and salt: UK FSA thresholds for drinks.
# Energy: Nutri-Score beverages (0 points up to 30 kJ, maximum from 270 kJ).
BEVERAGE_CATEGORY = "en:beverages"
BEVERAGE_THRESHOLDS: dict[str, dict[str, float]] = {
    "sugars": {"best": 2.5, "worst": 11.25},
    "saturated_fat": {"best": 0.75, "worst": 2.5},
    "salt": {"best": 0.3, "worst": 0.75},
    "energy": {"best": 7.0, "worst": 65.0},
}

# Processing (NOVA group): the more processed, the more points are lost.
NOVA_FACTOR = "nova"
NOVA_GROUP_SCORES = {1: 100, 2: 67, 3: 33, 4: 0}
NOVA_POINTS = 30
UNPROCESSED_NOVA_GROUP = 1

# WHO: sugars in fresh fruit, vegetables and milk are not "free sugars" and
# have no reported adverse effects. So sugars don't cost points when a
# product is unprocessed (NOVA group 1).
NATURAL_SUGARS_NOTE = "natural_sugars"

# Bonus factors. Protein and fiber: EU nutrition claims "high protein"
# (20% of energy) and "high fibre" (6 g per 100 g). Fruit, vegetables and
# legumes: Nutri-Score (points from 40%, maximum from 80%).
BONUS_FACTORS: dict[str, dict[str, float | int | str]] = {
    "protein_energy_ratio": {
        "nutriment": "proteins_100g",
        "best": 20.0,
        "worst": 5.0,
        "points": 15,
    },
    "fiber": {"nutriment": "fiber_100g", "best": 6.0, "worst": 0.0, "points": 15},
    "fruits_vegetables_legumes": {
        "nutriment": "fruits-vegetables-legumes-estimate-from-ingredients_100g",
        "best": 80.0,
        "worst": 40.0,
        "points": 20,
    },
}

# Protein provides 4 kcal per gram; used to express protein as a percentage of energy.
KCAL_PER_GRAM_PROTEIN = 4
ENERGY_NUTRIMENT = "energy-kcal_100g"

# A health score is only given when at least this many limit factors
# (sugars, saturated fat, salt, energy) are known.
MIN_KNOWN_LIMIT_FACTORS = 3

# Share of each component in the total Prep-score.
# Version 1 has no reliable price data, so price does not count yet.
# The planned split (project choice) is 0.7 health and 0.3 price.
HEALTH_WEIGHT_IN_TOTAL = 1.0
PRICE_WEIGHT_IN_TOTAL = 0.0


# Smarter alternative: a comparable product with a clearly better Prep-score.
#
# "Comparable" means sharing an Open Food Facts category. A product's
# categories_tags run from broad to specific, so the last tag is tried first.
# When it gives too few alternatives, the next broader tag is tried, at most
# ALTERNATIVE_CATEGORY_LEVELS tags in total, so "yogurts" never widens to
# "dairies".
ALTERNATIVE_CATEGORY_LEVELS = 2

# "Better" means a Prep-score at least this many points higher (project
# choice). The same difference must also hold on known values alone: factors
# that are estimated for either product are left out of that second check, so
# an estimate can never be the only reason for a suggestion.
MIN_SCORE_IMPROVEMENT = 10

# Of the better products, the one most like the original comes first, so plain
# yoghurt is replaced by another plain yoghurt and not by the healthiest
# product in the category. Likeness combines:
# - the nutrient profile: k-nearest neighbours on these values per 100 g,
#   standardized within the category so every nutrient counts equally;
# - the name: TF-IDF on character n-grams.
# Likeness is rounded to two decimals, so only among practically equally alike
# products the higher score wins.
PROFILE_NUTRIENTS = (
    "energy-kcal_100g",
    "fat_100g",
    "saturated-fat_100g",
    "carbohydrates_100g",
    "sugars_100g",
    "fiber_100g",
    "proteins_100g",
    "salt_100g",
)
PROFILE_SIMILARITY_WEIGHT = 0.6
NAME_SIMILARITY_WEIGHT = 0.4
SIMILARITY_DECIMALS = 2

# Number of alternatives returned by default and at most.
DEFAULT_ALTERNATIVES = 3
MAX_ALTERNATIVES = 10

# Number of factor differences given as the reason for an alternative.
MAX_ALTERNATIVE_REASONS = 3

# Status keys of the alternatives response. Laravel translates these.
ALTERNATIVES_STATUS_OK = "ok"
ALTERNATIVES_STATUS_NO_CATEGORY = "no_category"
ALTERNATIVES_STATUS_NO_SCORE = "no_score"
ALTERNATIVES_STATUS_NONE_FOUND = "none_found"


# Open Food Facts. The product API (v2) returns one product with every field
# we need in about 0.1 s; it has no fast search. Search-a-licious is the fast
# search index; it lacks ingredient texts and serving sizes, but has the
# ingredient tags and additive counts the NOVA model learns from.
OFF_PRODUCT_URL = "https://world.openfoodfacts.org/api/v2/product/{barcode}"
OFF_SEARCH_URL = "https://search.openfoodfacts.org/search"
OFF_TAXONOMY_URL = "https://world.openfoodfacts.org/api/v2/taxonomy"
OFF_LANGUAGE = "nl"
OFF_TIMEOUT_SECONDS = 30
OFF_SEARCH_PAGE_SIZE = 100
OFF_FIELDS = (
    "code,product_name,product_name_nl,brands,categories_tags,ingredients_tags,"
    "additives_n,nutriments,nova_group,nutriscore_grade,serving_size,serving_quantity"
)

# Nutrients per 100 g the service reads, checks and estimates (Open Food Facts keys).
NUTRIENT_KEYS = (
    "carbohydrates_100g",
    "energy-kcal_100g",
    "fat_100g",
    "fiber_100g",
    "proteins_100g",
    "salt_100g",
    "saturated-fat_100g",
    "sodium_100g",
    "sugars_100g",
)
ENERGY_KJ_KEY = "energy-kj_100g"
ENERGY_KEY = "energy_100g"  # always kJ in Open Food Facts
FRUITS_VEGETABLES_KEY = "fruits-vegetables-legumes-estimate-from-ingredients_100g"

# Data cleaning. Open Food Facts is crowdsourced, so values are checked before
# they reach estimation, scoring or display. A rejected value counts as
# missing and is estimated (and marked) like any other missing value.
KJ_PER_KCAL = 4.184
SALT_PER_SODIUM = 2.5
MAX_GRAMS_PER_100G = 100.0
MAX_KCAL_PER_100G = 900.0  # pure fat; anything above is impossible
# Tolerance for rounding on labels when one value must contain another
# (sugars within carbohydrates, saturated fat within fat).
PART_OF_WHOLE_TOLERANCE = 0.5
# The macronutrients of 100 g can't weigh more than 100 g (plus rounding).
MAX_MACRONUTRIENT_SUM = 105.0
# Energy must roughly match the macronutrients (Atwater factors: 4 kcal per
# gram of carbohydrate and protein, 9 per gram of fat, 2 per gram of fibre).
ATWATER_KCAL = {
    "carbohydrates_100g": 4.0,
    "proteins_100g": 4.0,
    "fat_100g": 9.0,
    "fiber_100g": 2.0,
}
# Project choice: energy may differ this much from the Atwater estimate
# (labels round, polyols and alcohol are not counted) before it's rejected.
MAX_ENERGY_DEVIATION_KCAL = 80.0
MAX_ENERGY_DEVIATION_SHARE = 0.4

# Nutrient estimation: one random forest per nutrient, trained on the other
# nutrients of comparable products (the search batch).
MIN_TRAINING_SAMPLES = 20
MIN_KNOWN_FEATURES = 2
MODEL_TREES = 100

# NOVA estimation: semi-supervised (self-training) logistic regression on the
# name, categories, ingredients and number of additives. Unlabelled products
# from the same batch are pseudo-labelled when the model is at least this sure.
NOVA_SELF_TRAINING_THRESHOLD = 0.8
MAX_NOVA_REASONS = 3
NOVA_GROUPS = (1, 2, 3, 4)

# Search: minimum query length and the maximum number of scored results.
MIN_SEARCH_LENGTH = 2
SEARCH_RESULT_LIMIT = 10

# Barcodes: EAN-8 up to GTIN-14.
BARCODE_PATTERN = r"^\d{8,14}$"

# Recommender. Implicit feedback from normal use, weighted by how much it says
# about interest (project choice).
INTERACTION_WEIGHTS = {
    "product_viewed": 1.0,
    "product_scanned": 2.0,
    "product_saved": 3.0,
    "meal_planned": 4.0,
    "alternative_shown": 0.25,
    "alternative_opened": 1.5,
    "alternative_saved": 3.0,
}
# Matrix factorization needs a user with history and some other users.
MIN_PERSONAL_PRODUCTS = 2
MIN_MATRIX_USERS = 2
MAX_MATRIX_COMPONENTS = 10
# Cold start: with too little history, recommend the best scoring products in
# these meal-prep staples (project choice: protein- and fibre-rich basics).
STARTER_CATEGORIES = (
    "en:plain-yogurts",
    "en:rolled-oats",
    "en:legumes",
)
# Only products that are reasonably healthy are recommended.
MIN_RECOMMENDATION_SCORE = 40
DEFAULT_RECOMMENDATIONS = 5
MAX_RECOMMENDATIONS = 20

# Evaluation: folds for cross-validating the estimators on a search batch.
EVALUATION_FOLDS = 5
