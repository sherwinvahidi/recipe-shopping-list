"""Pure reduction and conversion rules for display quantities."""
from fractions import Fraction
from math import floor

from shopping_list.core.units import Ladder, OUTPUT_LADDERS, SYSTEMS, UNIT_INFO

_HALF = Fraction(1, 2)
_FIVE_PERCENT = Fraction(5, 100)


def _round_half_up(x: Fraction) -> Fraction:
    return Fraction(floor(x + _HALF))


def _nearest_multiple(value: Fraction, step: Fraction) -> Fraction:
    return step * floor(value / step + _HALF)


def is_clean(value: Fraction, steps: tuple[Fraction, ...]) -> bool:
    if value.denominator == 1:
        return True
    return any((value * step.denominator).denominator == 1 for step in steps)


def _floor(total_in_base: Fraction, ladder: Ladder) -> tuple[Fraction, str]:
    unit, steps = ladder[-1]
    value = total_in_base / UNIT_INFO[unit].factor
    step = min(steps) if steps else Fraction(1)
    rounded = max(step, _nearest_multiple(value, step))
    return rounded, unit


def reduce(total_in_base: Fraction, ladder: Ladder) -> tuple[Fraction, str]:
    for unit, steps in ladder:
        value = total_in_base / UNIT_INFO[unit].factor
        if value >= 1 and is_clean(value, steps):
            return value, unit
    return _floor(total_in_base, ladder)


def _nearest_clean(value: Fraction, steps: tuple[Fraction, ...]) -> Fraction:
    if not steps:
        return _round_half_up(value)
    candidates = [_nearest_multiple(value, step) for step in steps]
    return min(candidates, key=lambda c: (abs(c - value), c))


def reduce_approximate(total_in_base: Fraction, ladder: Ladder) -> tuple[Fraction, str]:
    for unit, steps in ladder:
        value = total_in_base / UNIT_INFO[unit].factor
        rounded = _nearest_clean(value, steps)
        if rounded >= 1 and abs(rounded - value) <= value * _FIVE_PERCENT:
            return rounded, unit
    return _floor(total_in_base, ladder)


def reduce_metric(total_in_base: Fraction, dimension: str) -> tuple[Fraction, str]:
    small, large = ("ml", "l") if dimension == "volume" else ("g", "kg")
    whole = _round_half_up(total_in_base / UNIT_INFO[small].factor)
    if whole >= 1000:
        large_value = total_in_base / UNIT_INFO[large].factor
        rounded = Fraction(floor(large_value * 100 + _HALF), 100)
        return rounded, large
    return max(Fraction(1), whole), small


def reduce_for(total_in_base: Fraction, dimension: str, system: str,
               approximate: bool) -> tuple[Fraction, str]:
    if system not in SYSTEMS:
        raise ValueError(f"unknown unit system: {system!r}")
    if system == "metric":
        return reduce_metric(total_in_base, dimension)
    ladder = OUTPUT_LADDERS[(system, dimension)]
    if approximate:
        return reduce_approximate(total_in_base, ladder)
    return reduce(total_in_base, ladder)
