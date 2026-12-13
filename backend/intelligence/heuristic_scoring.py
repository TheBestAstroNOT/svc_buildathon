from .hybrid_schemas import HeuristicFeatures


HEURISTIC_VERSION = "growthpilot-heuristic-v1"

FACTOR_WEIGHTS = {
    "purchase_intent": 30,
    "engagement_level": 25,
    "product_suitability": 20,
    "days_since_last_interaction": 15,
    "response_behavior": 10,
}

POINT_TABLES = {
    "purchase_intent": {
        "high": 30,
        "medium": 18,
        "low": 6,
        "none": 0,
    },
    "engagement_level": {
        "high": 25,
        "medium": 15,
        "low": 5,
        "none": 0,
    },
    "product_suitability": {
        "strong": 20,
        "moderate": 12,
        "weak": 4,
        "none": 0,
    },
    "response_behavior": {
        "positive": 10,
        "neutral": 5,
        "negative": 0,
        "no_response": 0,
    },
}

MIN_EVIDENCE_COVERAGE = 0.50


def recency_points(days):

    if days is None:
        return 0

    if days <= 2:
        return 15

    if days <= 7:
        return 12

    if days <= 14:
        return 8

    if days <= 29:
        return 4

    return 0


def score_priority(score):

    if score >= 70:
        return "high"

    if score >= 40:
        return "medium"

    return "low"


def score_heuristic(features):

    validated = HeuristicFeatures.model_validate(
        features
    )

    values = validated.model_dump()

    factors = []

    total_points = 0
    known_weight = 0

    for name, maximum in FACTOR_WEIGHTS.items():

        value = values[name]

        known = value is not None

        if not known:

            points = 0

        elif name == "days_since_last_interaction":

            points = recency_points(value)

        else:

            points = POINT_TABLES[name][value]

        if known:
            known_weight += maximum

        total_points += points

        factors.append({
            "factor": name,
            "value": value,
            "points": points,
            "max_points": maximum,
            "evidence_available": known,
        })

    coverage = known_weight / 100.0

    sufficient = coverage >= MIN_EVIDENCE_COVERAGE

    priority = (
        score_priority(total_points)
        if sufficient
        else "unassessed"
    )

    return {
        "prediction_mode": "heuristic",
        "conversion_probability": None,
        "priority_score": float(total_points),
        "priority": priority,
        "model_version": None,
        "heuristic_version": HEURISTIC_VERSION,
        "validation_scope": "deterministic_business_rules",
        "evidence_coverage": coverage,
        "evidence_sufficient": sufficient,
        "scoring_factors": factors,
        "warnings": [
            "Heuristic priority is not a conversion probability.",
            "Weights are operational assumptions, not learned parameters.",
            "Missing evidence receives no points.",
        ],
    }
