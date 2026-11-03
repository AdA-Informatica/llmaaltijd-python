"""Central configuration for the Prep-score.

All thresholds, weights and limits of the Prep-score live in this module,
so the formula can be explained and changed in one place.
"""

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
KIND_LIMIT = "limit"
KIND_BONUS = "bonus"
MAX_HEALTH_SCORE = 100

# Limit factors per 100 g. Sugars, saturated fat and salt: UK FSA traffic
# light thresholds (low / high). Energy: project choice.
LIMIT_FACTORS = {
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
BEVERAGE_THRESHOLDS = {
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
BONUS_FACTORS = {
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

# Search: minimum query length and the maximum number of scored results.
MIN_SEARCH_LENGTH = 2
SEARCH_RESULT_LIMIT = 10

# Barcodes: EAN-8 up to GTIN-14.
BARCODE_PATTERN = r"^\d{8,14}$"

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
