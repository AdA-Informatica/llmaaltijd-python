"""Central configuration for the Prep-score.

All thresholds, weights and limits of the Prep-score live in this module,
so the formula can be explained and changed in one place.
"""

PREP_SCORE_VERSION = "1.0"

# Status keys returned by the API. Laravel translates these for the user.
STATUS_OK = "ok"
STATUS_INSUFFICIENT_DATA = "insufficient_data"
PRICE_STATUS_NOT_USED = "not_used"

# Every health factor gets a score from 0 to 100 per 100 g.
# "best" gives 100 points, "worst" gives 0 points, values in between are linear.
# Sugars, saturated fat and salt: UK FSA traffic light thresholds (low / high).
# Protein and fiber: EU nutrition claims "high protein" (20% of energy) and "high fibre" (6 g).
# Energy: project choice, not an official guideline.
HEALTH_FACTORS = {
    "sugars": {"nutriment": "sugars_100g", "best": 5.0, "worst": 22.5, "weight": 20},
    "saturated_fat": {
        "nutriment": "saturated-fat_100g",
        "best": 1.5,
        "worst": 5.0,
        "weight": 20,
    },
    "salt": {"nutriment": "salt_100g", "best": 0.3, "worst": 1.5, "weight": 15},
    "energy": {
        "nutriment": "energy-kcal_100g",
        "best": 100.0,
        "worst": 400.0,
        "weight": 15,
    },
    "protein_energy_ratio": {
        "nutriment": "proteins_100g",
        "best": 20.0,
        "worst": 5.0,
        "weight": 20,
    },
    "fiber": {"nutriment": "fiber_100g", "best": 6.0, "worst": 0.0, "weight": 10},
}

# Protein provides 4 kcal per gram; used to express protein as a percentage of energy.
KCAL_PER_GRAM_PROTEIN = 4
ENERGY_NUTRIMENT = "energy-kcal_100g"

# A health score is only given when at least this many factors are known.
MIN_KNOWN_FACTORS = 4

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
