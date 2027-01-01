"""Unit alias canonicalization, unit table and output ladders."""
import re
from dataclasses import dataclass
from fractions import Fraction

CANONICAL_UNITS: tuple[str, ...] = (
    "tsp", "tbsp", "fl oz", "cup", "pint", "quart", "gallon",
    "ml", "l", "oz", "lb", "g", "kg",
)

SYSTEMS = ("us", "metric")
DEFAULT_SYSTEM = "us"
SYSTEM_SETTING_KEY = "units.system"
METRIC_OUTPUT_UNITS = frozenset({"ml", "l", "g", "kg"})


@dataclass(frozen=True)
class UnitInfo:
    dimension: str
    system: str
    factor: Fraction


# Factors are exact quantities of the dimension base unit (tsp for volume,
# g for mass). 1 ml = 1/29.5735295625 tsp = 100000000000/492892159375 tsp;
# 1 oz = 28.349523125 g.
UNIT_INFO: dict[str, UnitInfo] = {
    "tsp": UnitInfo("volume", "us", Fraction(1)),
    "tbsp": UnitInfo("volume", "us", Fraction(3)),
    "fl oz": UnitInfo("volume", "us", Fraction(6)),
    "cup": UnitInfo("volume", "us", Fraction(48)),
    "pint": UnitInfo("volume", "us", Fraction(96)),
    "quart": UnitInfo("volume", "us", Fraction(192)),
    "gallon": UnitInfo("volume", "us", Fraction(768)),
    "ml": UnitInfo("volume", "metric", Fraction(100000000000, 492892159375)),
    "l": UnitInfo("volume", "metric", 1000 * Fraction(100000000000, 492892159375)),
    "g": UnitInfo("mass", "metric", Fraction(1)),
    "kg": UnitInfo("mass", "metric", Fraction(1000)),
    "oz": UnitInfo("mass", "us", Fraction(28349523125, 1000000000)),
    "lb": UnitInfo("mass", "us", 16 * Fraction(28349523125, 1000000000)),
}

Ladder = tuple[tuple[str, tuple[Fraction, ...]], ...]

OUTPUT_LADDERS: dict[tuple[str, str], Ladder] = {
    ("us", "volume"): (
        ("gallon", ()), ("quart", ()),
        ("cup", (Fraction(1, 2), Fraction(1, 3), Fraction(1, 4), Fraction(1, 8))),
        ("tbsp", (Fraction(1, 2),)),
        ("tsp", (Fraction(1, 2), Fraction(1, 4), Fraction(1, 8))),
    ),
    ("us", "mass"): (
        ("lb", (Fraction(1, 2), Fraction(1, 4))),
        ("oz", (Fraction(1, 2), Fraction(1, 4))),
    ),
    ("metric", "volume"): (("l", ()), ("ml", ())),
    ("metric", "mass"): (("kg", ()), ("g", ())),
}

_ALIAS_GROUPS: dict[str, tuple[str, ...]] = {
    "tsp": ("tsp", "tsps", "teaspoon", "teaspoons"),
    "tbsp": ("tbsp", "tbsps", "tbs", "tbl", "tablespoon", "tablespoons"),
    "fl oz": ("fl oz", "floz", "fluid ounce", "fluid ounces"),
    "cup": ("c", "cup", "cups"),
    "pint": ("pt", "pint", "pints"),
    "quart": ("qt", "quart", "quarts"),
    "gallon": ("gal", "gallon", "gallons"),
    "ml": ("ml", "milliliter", "milliliters", "millilitre", "millilitres"),
    "l": ("l", "liter", "liters", "litre", "litres"),
    "oz": ("oz", "ounce", "ounces"),
    "lb": ("lb", "lbs", "pound", "pounds"),
    "g": ("g", "gram", "grams"),
    "kg": ("kg", "kilogram", "kilograms"),
}

_ALIASES: dict[str, str] = {
    alias: canon for canon, aliases in _ALIAS_GROUPS.items() for alias in aliases
}
# "t" and "T" differ only by case, so they are matched on the exact text first.
_CASE_SENSITIVE = {"t": "tsp", "T": "tbsp"}


def normalize_unit_text(text: str) -> str:
    """Trim, drop a trailing period, collapse whitespace and read "fl." as "fl"."""
    key = text.strip()
    if key.endswith("."):
        key = key[:-1]
    key = re.sub(r"\s+", " ", key)
    return re.sub(r"(?i)\bfl\.", "fl", key)


def canonical_unit(text: str) -> tuple[str | None, bool]:
    """Return (canonical, True) for a known alias, (trimmed, False) for an
    unknown unit, and (None, True) for blank input."""
    trimmed = text.strip()
    if not trimmed:
        return None, True
    key = normalize_unit_text(trimmed)
    if key in _CASE_SENSITIVE:
        return _CASE_SENSITIVE[key], True
    canon = _ALIASES.get(key.lower())
    if canon is not None:
        return canon, True
    return trimmed, False
