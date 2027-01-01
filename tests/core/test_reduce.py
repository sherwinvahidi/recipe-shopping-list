from fractions import Fraction as F
import pytest
from shopping_list.core.reduce import (reduce, reduce_approximate,
                                       reduce_metric, reduce_for)
from shopping_list.core.units import OUTPUT_LADDERS, UNIT_INFO

US_VOL = OUTPUT_LADDERS[("us", "volume")]
US_MASS = OUTPUT_LADDERS[("us", "mass")]
ML = UNIT_INFO["ml"].factor
OZ = UNIT_INFO["oz"].factor


@pytest.mark.parametrize("total,expected", [
    (F(6), (F(2), "tbsp")),
    (F(60), (F(5, 4), "cup")),
    (F(5), (F(5), "tsp")),
    (F(54), (F(9, 8), "cup")),
    (F(21), (F(7), "tbsp")),
    (F(768), (F(1), "gallon")),
    (F(192), (F(1), "quart")),
    (F(64), (F(4, 3), "cup")),
])
def test_us_volume_examples(total, expected):
    assert reduce(total, US_VOL) == expected


@pytest.mark.parametrize("total,expected", [
    (20 * OZ, (F(5, 4), "lb")), (10 * OZ, (F(10), "oz")),
])
def test_us_mass_examples(total, expected):
    assert reduce(total, US_MASS) == expected


def test_floor_rounds_to_nearest_step():
    assert reduce(F(53, 10), US_VOL) == (F(21, 4), "tsp")


def test_floor_minimum():
    assert reduce(F(1, 16), US_VOL) == (F(1, 8), "tsp")
    assert reduce(F(1, 100), US_MASS) == (F(1, 4), "oz")


@pytest.mark.parametrize("total,dim,expected", [
    (F(1250), "mass", (F(5, 4), "kg")),
    (F(250), "mass", (F(250), "g")),
    (F(2, 5), "mass", (F(1), "g")),
    (F(9), "volume", (F(44), "ml")),
    (F(48), "volume", (F(237), "ml")),
    (F(4998, 5) * ML, "volume", (F(1), "l")),
    (1250 * ML, "volume", (F(5, 4), "l")),
])
def test_metric_rule(total, dim, expected):
    assert reduce_metric(total, dim) == expected


def test_approximate_uses_nearest_clean_within_five_percent():
    assert reduce_for(F(200), "mass", "us", True) == (F(7), "oz")


def test_approximate_rejects_outside_five_percent():
    # 1.06 cups: nearest clean cup value 1 is 5.66 % away, so use tbsp.
    assert reduce_approximate(F(1272, 25), US_VOL) == (F(17), "tbsp")


def test_approximate_accepts_exact_five_percent_boundary():
    # 20/19 cups is exactly 5 % above the clean value 1 cup.
    assert reduce_approximate(F(960, 19), US_VOL) == (F(1), "cup")


def test_approximate_falls_through_to_floor_minimum():
    assert reduce_for(F(1), "mass", "us", True) == (F(1, 4), "oz")


def test_acceptance_conversions():
    assert reduce_for(F(200), "mass", "us", True) == (F(7), "oz")
    assert reduce_for(F(9), "volume", "metric", True) == (F(44), "ml")
    assert reduce_for(F(1250), "mass", "metric", False) == (F(5, 4), "kg")


def test_invalid_system_raises():
    with pytest.raises(ValueError):
        reduce_for(F(1), "volume", "imperial", False)
