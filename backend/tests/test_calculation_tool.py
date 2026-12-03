import pytest

from backend.tools.calculation_tool import (
    calculate_total,
    calculate_average,
    calculate_percentage,
    calculate_weighted_score,
    compare_options,
)


def test_calculate_total():
    assert calculate_total([10, 20, 30]) == 60


def test_calculate_average():
    assert calculate_average([10, 20, 30]) == 20


def test_calculate_percentage():
    assert calculate_percentage(25, 100) == 25


def test_calculate_weighted_score():
    scores = {"cost": 80, "quality": 90}
    weights = {"cost": 0.4, "quality": 0.6}

    assert calculate_weighted_score(scores, weights) == 86.0


def test_compare_options():
    options = {
        "Option A": {"cost": 80, "quality": 90},
        "Option B": {"cost": 90, "quality": 70},
    }

    weights = {"cost": 0.4, "quality": 0.6}

    result = compare_options(options, weights)

    assert result["recommended_option"] == "Option A"


def test_empty_values():
    with pytest.raises(ValueError):
        calculate_total([])


def test_zero_total_percentage():
    with pytest.raises(ValueError):
        calculate_percentage(10, 0)


def test_invalid_weighted_score():
    with pytest.raises(ValueError):
        calculate_weighted_score(
            {"cost": 80},
            {"quality": 0.5}
        )
