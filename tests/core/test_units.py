from fractions import Fraction as F
import pytest
from shopping_list.core.units import (
    CANONICAL_UNITS, OUTPUT_LADDERS, UNIT_INFO, canonical_unit,
)

ALIASES = {
    "tsp": ["t", "tsp", "tsps", "teaspoon", "teaspoons", "TSP", "Tsp.", "teaspoons."],
    "tbsp": ["T", "tbsp", "tbsps", "tbs", "tbl", "tablespoon", "Tablespoons", "Tbsp."],
    "fl oz": ["fl oz", "fl. oz", "floz", "fluid ounce", "Fluid Ounces", "fl  oz"],
    "cup": ["c", "cup", "Cups"], "pint": ["pt", "pint", "pints"],
    "quart": ["qt", "quart", "quarts"], "gallon": ["gal", "gallon", "gallons"],
    "ml": ["ml", "mL", "milliliter", "millilitres"], "l": ["l", "L", "liter", "litres"],
    "oz": ["oz", "ounce", "Ounces"], "lb": ["lb", "lbs", "pound", "Pounds"],
    "g": ["g", "gram", "grams"], "kg": ["kg", "kilogram", "kilograms"],
}


@pytest.mark.parametrize("canon,alias", [(c, a) for c, al in ALIASES.items() for a in al])
def test_aliases(canon, alias):
    assert canonical_unit(alias) == (canon, True)


def test_t_vs_T_case_sensitive():
    assert canonical_unit("t") == ("tsp", True)
    assert canonical_unit("T") == ("tbsp", True)


def test_blank():
    assert canonical_unit("  ") == (None, True)


def test_unknown_passthrough_trimmed():
    assert canonical_unit("  Clove ") == ("Clove", False)


def test_canonical_set_complete():
    assert set(ALIASES) == set(CANONICAL_UNITS)


FACTORS = {
    "tsp": ("volume", "us", F(1)), "tbsp": ("volume", "us", F(3)),
    "fl oz": ("volume", "us", F(6)), "cup": ("volume", "us", F(48)),
    "pint": ("volume", "us", F(96)), "quart": ("volume", "us", F(192)),
    "gallon": ("volume", "us", F(768)),
    "ml": ("volume", "metric", F(100000000000, 492892159375)),
    "l": ("volume", "metric", 1000 * F(100000000000, 492892159375)),
    "g": ("mass", "metric", F(1)), "kg": ("mass", "metric", F(1000)),
    "oz": ("mass", "us", F(28349523125, 1000000000)),
    "lb": ("mass", "us", 16 * F(28349523125, 1000000000)),
}


@pytest.mark.parametrize("unit,info", FACTORS.items())
def test_unit_info(unit, info):
    got = UNIT_INFO[unit]
    assert (got.dimension, got.system, got.factor) == info


def test_every_canonical_unit_has_info():
    assert set(UNIT_INFO) == set(CANONICAL_UNITS)


def test_round_trip_us_metric_is_exact():
    for q in (F(1), F(3, 7), F(5), F(768)):
        base = q * UNIT_INFO["cup"].factor
        ml = base / UNIT_INFO["ml"].factor
        assert ml * UNIT_INFO["ml"].factor == base
    for q in (F(1), F(20), F(7, 16)):
        base = q * UNIT_INFO["lb"].factor
        kg = base / UNIT_INFO["kg"].factor
        assert kg * UNIT_INFO["kg"].factor == base


def test_ladders_use_valid_output_units():
    assert {u for ladder in OUTPUT_LADDERS.values() for u, _ in ladder} == {
        "gallon", "quart", "cup", "tbsp", "tsp", "lb", "oz", "l", "ml", "kg", "g"}
    for (system, dim), ladder in OUTPUT_LADDERS.items():
        assert all(UNIT_INFO[u].system == system and UNIT_INFO[u].dimension == dim
                   for u, _ in ladder)
