"""M3 Calculation Tool - deterministic numerical utilities"""


def calculate_total(values):
    if not isinstance(values, list) or not values:
        raise ValueError("Provide a non-empty list of numbers.")
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) for x in values):
        raise TypeError("All values must be numbers.")
    return sum(values)


def calculate_average(values):
    return calculate_total(values) / len(values)


def calculate_percentage(part, total):
    if isinstance(part, bool) or isinstance(total, bool):
        raise TypeError("Inputs must be numbers.")
    if not isinstance(part, (int, float)) or not isinstance(total, (int, float)):
        raise TypeError("Inputs must be numbers.")
    if total == 0:
        raise ValueError("Total cannot be zero.")
    return (part / total) * 100


def calculate_weighted_score(criteria_scores, weights):
    if not isinstance(criteria_scores, dict) or not isinstance(weights, dict):
        raise TypeError("Scores and weights must be dictionaries.")
    if not criteria_scores or set(criteria_scores) != set(weights):
        raise ValueError("Scores and weights must have matching criteria.")

    weighted_sum = 0
    total_weight = 0

    for criterion, score in criteria_scores.items():
        weight = weights[criterion]

        if isinstance(score, bool) or not isinstance(score, (int, float)):
            raise TypeError("Scores must be numbers.")
        if isinstance(weight, bool) or not isinstance(weight, (int, float)):
            raise TypeError("Weights must be numbers.")
        if not 0 <= score <= 100 or weight < 0:
            raise ValueError("Scores must be 0-100 and weights non-negative.")

        weighted_sum += score * weight
        total_weight += weight

    if total_weight == 0:
        raise ValueError("Total weight cannot be zero.")

    return round(weighted_sum / total_weight, 2)


def compare_options(options, weights):
    if not isinstance(options, dict) or not options:
        raise ValueError("Provide at least one option.")

    results = []

    for option_name, scores in options.items():
        score = calculate_weighted_score(scores, weights)
        results.append({
            "option": option_name,
            "weighted_score": score
        })

    results.sort(key=lambda item: item["weighted_score"], reverse=True)

    return {
        "ranked_options": results,
        "recommended_option": results[0]["option"]
    }
