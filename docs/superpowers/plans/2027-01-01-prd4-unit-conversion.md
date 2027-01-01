# PRD 4 — Unit Conversion & Reduction Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Merge the same ingredient across units of the same dimension, convert known units to the user's chosen US or metric system, reduce every total to one clean quantity in one unit (marking cross-system conversions with `≈`), and add a Preferences dialog that changes the system for the open list and future lists.

**Architecture:** `core/units.py` gains an exact `Fraction` unit table (`UNIT_INFO`), output ladders with clean steps (`OUTPUT_LADDERS`), and system constants. New `core/reduce.py` holds the pure reduction/conversion rules. `core/shopping.py` groups known units by `(name_key, dimension)`, converts totals to the output system, calls `reduce_for`, and records `approximate`; unknown units and counted items behave as in PRDs 2–3. Migration 2 adds a `settings` table behind `storage/settings.py`; `ui/preferences_dialog.py` and a menu action drive `ShoppingView.set_system`.

**Tech Stack:** Python 3.11+, PySide6 ≥ 6.6, stdlib `fractions`/`math`, pytest ≥ 8, pytest-qt ≥ 4.4.

**Spec:** `docs/superpowers/specs/2026-10-19-04-unit-conversion-design.md` (with `docs/superpowers/specs/2026-10-19-00-overview.md` for architecture).

**Setup:** This plan builds on the PRD 3 code (`docs/superpowers/plans/2027-01-01-prd3-serving-scaling.md`, branch `feat/prd3-serving-scaling`, PR #5). Branch `feat/prd4-unit-conversion` from the PR #5 branch head if it is not yet merged, otherwise from `main` after it merges. If the working tree has no `.venv`, run `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"`. Baseline: `.venv/bin/pytest -q` → `335 passed`.

## Global Constraints

- Quantities are exact `fractions.Fraction`, never `float`.
- `shopping_list/core/` must not import PySide6 or `sqlite3`.
- Conversion is volume ↔ volume and mass ↔ mass only; never volume ↔ mass.
- Unknown units (`clove`, `can`, `pinch`, …) are never converted or reduced; they group by lowercased normalized unit text exactly as in PRD 2.
- `fl oz` and `pint` are accepted as input units but never chosen for output.
- Ingredient matching stays case/whitespace/plural only; no aliases, no fuzzy matching.
- Target servings stay view-only; the only new persisted setting is `units.system` ∈ {`us`, `metric`}, default `us`.
- Exact copy: approximate lines render `name — ≈ 1 cup` (a space between `≈` and the amount); exact lines keep `name — 1 cup`. Metric output uses decimals, never fractions (`1.25 kg`, `44 ml`, `2 l`). US output keeps `format_quantity` glyphs (`1¼ cups`). The PRD 3 `Exact: {amount} · From: {sources}` tooltip stays for rounded counted lines only; other lines keep `From: {sources}`.
- Schema changes are numbered migrations on `PRAGMA user_version`; migration 2 is `CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);`.
- `ShoppingLine.key` stays `(name_key, second)`: second is now `"volume"` / `"mass"` for known-unit lines, lowercased unit text for unknown units, `None` for counted / to-taste-only lines. Check state equality still compares the stored quantity.

### Decisions the spec leaves open

- **`exact_quantity` on known-unit lines:** set to the reduced display quantity, so PRD 3's `Exact:` tooltip only appears where a counted amount was rounded. Approximate lines carry `approximate=True` and no `Exact:` tooltip.
- **Rounding mode:** round-half-up (`floor(x + 1/2)`) everywhere (floor fallback, nearest clean step, metric whole numbers and 2-decimal rounding). "Within 5 %" is inclusive: `abs(rounded - value) <= value / 20`.
- **Nearest clean step** (US approximate step 1): for each clean step `s` of the unit, round `value` to the nearest multiple of `s` (half-up); take the candidate closest to `value`, breaking ties toward the smaller candidate. Units with no fractional clean steps round to the nearest whole number. `is_clean(value, steps)` is true when `value` is a whole number or `value * d` is a whole number for some step `1/d` in `steps`.
- **Preferences lifecycle:** toggling a radio button in the Preferences dialog persists `units.system` immediately and emits `system_changed`; the dialog has a Close button (no OK/Cancel). `MainWindow.open_preferences()` creates a fresh dialog on each trigger.
- **Display formatting:** metric output units (`ml`, `l`, `g`, `kg`) are rendered by a new `quantity.format_decimal(q)`; everything else keeps `format_quantity(q)`.

---

## File Structure

```
shopping_list/
  core/
    units.py           # Task 1: UnitInfo, UNIT_INFO, OUTPUT_LADDERS, system constants
    reduce.py          # Task 1: reduce, reduce_approximate, reduce_metric, reduce_for
    quantity.py        # Task 1: format_decimal
    shopping.py        # Task 2: dimension grouping, conversion/reduction, approximate, format_line
  storage/
    db.py              # Task 3: migration 2 (settings table)
    settings.py        # Task 3: SettingsRepository
  ui/
    preferences_dialog.py  # Task 4: US / Metric radio dialog
    main_window.py         # Task 4: Preferences menu action, SettingsRepository, dialog wiring
    shopping_view.py       # Task 4: reads units.system, set_system, passes system to build_shopping_list
tests/
  core/test_units.py       # Task 1 (extend)
  core/test_quantity.py    # Task 1 (extend)
  core/test_reduce.py      # Task 1 (new)
  core/test_shopping.py    # Task 2 (update existing + extend)
  storage/test_settings.py # Task 3 (new)
  ui/test_preferences.py   # Task 4 (new)
```

## Review Focus

1. **Approximate 5 % rule and rejection** — `1.06` cups must not display as `1 cup` (5.66 % off); the largest ladder unit whose nearest clean value is ≥ 1 and within 5 % wins, otherwise fall through (`1.06 cups → 17 tbsp`; `1 cup + 100 ml → ≈ 1⅜ cups`). Tests: Task 1 `test_approximate_rejects_outside_five_percent`, `test_approximate_accepts_exact_five_percent_boundary`; Task 2 `test_same_dimension_merges_across_us_and_metric_with_approximation`.
2. **Never zero, never awkward** — `1/16 tsp → ⅛ tsp` and `1 g` (US) → `¼ oz` in the floor unit; metric `0.4 g → 1 g`; `999.6 ml → 1 l`; `1250 g → 1.25 kg`. Tests: Task 1 `test_floor_minimum`, `test_floor_rounds_to_nearest_step`, `test_metric_rule`.
3. **Clean boundaries use the largest clean unit** — `16 cups → 1 gallon`, `4 cups → 1 quart`, `18 tbsp → 1⅛ cups`, `64 tsp → 1⅓ cups` (third-cup step), `6 tsp → 2 tbsp`, `5 tsp → 5 tsp`, `7 tbsp → 7 tbsp`. Tests: Task 1 `test_us_volume_examples`, `test_clean_third_cup_step`.
4. **Dimensions stay separate and unknown units untouched** — `flour 2 cups + 200 g` is two lines; `garlic 4 clove` stays `4 clove` in both systems; a known-unit line's key is its dimension so changing display unit does not change the key. Tests: Task 2 `test_volume_and_mass_of_same_ingredient_stay_separate`, `test_unknown_units_never_convert_or_reduce`.
5. **Preference and check state** — switching system recomputes the open list, keeps checked lines checked, persists for new views; an all-same-system total never carries `≈`, any other-system contribution does. Tests: Task 4 `test_switching_to_metric_updates_open_list_and_keeps_checks`, `test_new_view_starts_in_saved_system`; Task 2 `test_different_units_same_dimension_merge` vs `test_same_dimension_merges_across_us_and_metric_with_approximation`.

---

### Task 1: Unit table, reduction rules, decimal metric formatting

**Files:**
- Modify: `shopping_list/core/units.py`
- Create: `shopping_list/core/reduce.py`
- Modify: `shopping_list/core/quantity.py`
- Test: `tests/core/test_units.py` (extend), `tests/core/test_quantity.py` (extend), `tests/core/test_reduce.py` (new)

**Interfaces:**
- Consumes: existing `CANONICAL_UNITS`, `canonical_unit`, `normalize_unit_text`.
- Produces in `units.py`:
  - `@dataclass(frozen=True) class UnitInfo: dimension: str; system: str; factor: Fraction`
  - `UNIT_INFO: dict[str, UnitInfo]` — one entry per canonical unit; factor is to the dimension base (`tsp` for volume, `g` for mass).
  - `SYSTEMS = ("us", "metric")`, `DEFAULT_SYSTEM = "us"`, `SYSTEM_SETTING_KEY = "units.system"`, `METRIC_OUTPUT_UNITS = frozenset({"ml", "l", "g", "kg"})`.
  - `Ladder = tuple[tuple[str, tuple[Fraction, ...]], ...]`; `OUTPUT_LADDERS: dict[tuple[str, str], Ladder]`.
- Produces in `reduce.py`:
  - `is_clean(value: Fraction, steps: tuple[Fraction, ...]) -> bool`
  - `reduce(total_in_base: Fraction, ladder: Ladder) -> tuple[Fraction, str]` — exact US rule.
  - `reduce_approximate(total_in_base: Fraction, ladder: Ladder) -> tuple[Fraction, str]` — US approximate rule (step 1 with rounded clean values + 5 % check; else same floor step as `reduce`).
  - `reduce_metric(total_in_base: Fraction, dimension: str) -> tuple[Fraction, str]`.
  - `reduce_for(total_in_base: Fraction, dimension: str, system: str, approximate: bool) -> tuple[Fraction, str]` — raises `ValueError` for unknown system.
- Produces in `quantity.py`:
  - `format_decimal(q: Fraction) -> str` — up to 2 decimals, trailing zeros trimmed (`Fraction(5, 4) -> "1.25"`, `Fraction(2) -> "2"`).

- [ ] **Step 1: Add the failing tests.**

Append to `tests/core/test_units.py` (add `Fraction as F` and the new imports at the top):

```python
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
```

Append to `tests/core/test_quantity.py` (import `format_decimal` alongside `format_quantity`):

```python
@pytest.mark.parametrize("q,text", [
    (F(44), "44"), (F(5, 4), "1.25"), (F(2), "2"), (F(1, 2), "0.5"),
    (F(1, 100), "0.01"), (F(999), "999")])
def test_format_decimal(q, text):
    assert format_decimal(q) == text
```

Create `tests/core/test_reduce.py`:

```python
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
```

- [ ] **Step 2: Run to verify failure.**

Run: `.venv/bin/pytest tests/core/test_units.py tests/core/test_quantity.py tests/core/test_reduce.py -q`
Expected: FAIL/collection errors for missing `UnitInfo`, `UNIT_INFO`, `OUTPUT_LADDERS`, `format_decimal`, `reduce_for`.

- [ ] **Step 3: Implement `units.py`, `quantity.py`, `reduce.py`.**

`units.py`: add `from dataclasses import dataclass`, `from fractions import Fraction`; define `UnitInfo`, `UNIT_INFO` with the factors in the test table, `SYSTEMS`, `DEFAULT_SYSTEM`, `SYSTEM_SETTING_KEY`, `METRIC_OUTPUT_UNITS`, `Ladder`, and:

```python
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
```

Keep `CANONICAL_UNITS` and alias code unchanged.

`quantity.py`: add `format_decimal(q: Fraction) -> str` using exact integer math after rounding to hundredths half-up (`hundredths = floor(q * 100 + 1/2)` as a Fraction), rendering trailing zeros stripped and no decimal point when the fractional part is zero.

`reduce.py`: implement per the rules above:
- `_round_half_up(x) = Fraction(floor(x + Fraction(1, 2)))`; nearest multiple of `step` is `step * floor(value / step + 1/2)`.
- `is_clean(value, steps)`: `value.denominator == 1` or any `(value * step.denominator).denominator == 1` for `step in steps`.
- `reduce`: walk `ladder` largest first; `value = total_in_base / UNIT_INFO[unit].factor`; return `(value, unit)` for the first `value >= 1` and `is_clean(value, steps)`. Otherwise floor: last ladder unit, `step = min(steps)` if steps else `Fraction(1)`, `rounded = max(step, nearest_multiple(value, step))`.
- `reduce_approximate`: walk `ladder` largest first; `rounded = _nearest_clean(value, steps)` (whole-number rounding when `steps` is empty; otherwise nearest multiple of each step per the decision above, closest candidate, ties to smaller); return `(rounded, unit)` for the first `rounded >= 1` and `abs(rounded - value) <= value * Fraction(5, 100)`; otherwise floor exactly like `reduce`.
- `reduce_metric`: volume uses small/large `ml`/`l`, mass `g`/`kg`; `whole = _round_half_up(total_in_base / UNIT_INFO[small].factor)`; if `whole >= 1000` return `(Fraction(floor((total_in_base / UNIT_INFO[large].factor) * 100 + Fraction(1, 2)), 100), large)`; else `(max(Fraction(1), whole), small)`.
- `reduce_for`: raise `ValueError` if `system` not in `SYSTEMS`; metric → `reduce_metric`; US → `reduce_approximate` if `approximate` else `reduce`.

- [ ] **Step 4: Run tests to verify they pass.**

Run: `.venv/bin/pytest tests/core -q`
Expected: all core tests PASS (existing tests included).

- [ ] **Step 5: Commit.**

```bash
git add shopping_list/core/units.py shopping_list/core/quantity.py shopping_list/core/reduce.py tests/core/test_units.py tests/core/test_quantity.py tests/core/test_reduce.py
git commit -m "feat: add unit table, conversion and reduction rules"
```

---

### Task 2: Dimension merging, system-aware reduction and `approximate` in the shopping list

**Files:**
- Modify: `shopping_list/core/shopping.py`
- Test: `tests/core/test_shopping.py`

**Interfaces:**
- Consumes: `UNIT_INFO`, `METRIC_OUTPUT_UNITS`, `SYSTEMS` from `units.py`; `reduce_for` from `reduce.py`; `format_decimal` from `quantity.py` (Task 1).
- Produces:
  - `build_shopping_list(selections: list[Selection], system: str = "us") -> list[ShoppingLine]` — raises `ValueError` for an unknown system.
  - `ShoppingLine` gains a trailing field `approximate: bool = False`.
  - `format_line(line)` renders metric units with `format_decimal`, other units with `format_quantity`, prefixes amount with `≈ ` when `line.approximate`, and keeps the ` — ` separator and pluralization (`PLURAL_UNITS` only).

- [ ] **Step 1: Update the existing tests to the new behaviour and add the failing tests.**

In `tests/core/test_shopping.py`:
- Change the `L` helper to accept an optional approximate flag: `def L(name, q, unit, approx=False): return ShoppingLine((name, unit), name, q, unit, ("A",), q, approx)`.
- `test_same_name_and_unit_merge_across_case_and_alias`: key assertion becomes `("olive oil", "volume")`.
- `test_to_taste_absorbed_into_quantified_line`: key assertion becomes `("salt", "volume")`.
- Replace `test_different_units_stay_separate` with:

```python
def test_different_units_same_dimension_merge():
    lines = build_shopping_list([S(R("A", I("milk", F(1), "cup"))),
                                 S(R("B", I("milk", F(4), "tbsp")))])
    assert [format_line(l) for l in lines] == ["milk — 1¼ cups"]
    assert lines[0].key == ("milk", "volume") and not lines[0].approximate
```

- Replace `test_to_taste_absorbed_into_first_in_sort_order` with:

```python
def test_to_taste_prefers_volume_line_over_mass():
    lines = build_shopping_list([
        S(R("A", I("milk", F(4), "oz"), I("milk", F(1), "cup"))),
        S(R("B", I("milk", None, None)))])
    assert [(l.key, l.sources) for l in lines] == [
        (("milk", "volume"), ("A", "B")), (("milk", "mass"), ("A",))]
```

- `test_extreme_target_servings_stay_exact`: change the `"cup"` unit on the `Big` recipe to an unknown unit `"scoop"` (known units are now reduced; the test is about exact scaling). Expectation stays `F(1, 2997)`.

Append the new tests:

```python
def test_same_dimension_merges_across_us_and_metric_with_approximation():
    lines = build_shopping_list([S(R("A", I("milk", F(1), "cup"))),
                                 S(R("B", I("milk", F(100), "ml")))])
    assert [format_line(l) for l in lines] == ["milk — ≈ 1⅜ cups"]
    assert lines[0].approximate and lines[0].key == ("milk", "volume")


def test_acceptance_examples_end_to_end():
    assert texts([R("A", I("baking powder", F(6), "tsp"))]) == ["baking powder — 2 tbsp"]
    assert texts([R("A", I("baking powder", F(5), "tsp"))]) == ["baking powder — 5 tsp"]
    assert texts([R("A", I("spaghetti", F(200), "g"))]) == ["spaghetti — ≈ 7 oz"]


def test_volume_and_mass_of_same_ingredient_stay_separate():
    lines = build_shopping_list([S(R("A", I("flour", F(2), "cup"), I("flour", F(200), "g")))])
    assert [(l.key, format_line(l), l.approximate) for l in lines] == [
        (("flour", "volume"), "flour — 2 cups", False),
        (("flour", "mass"), "flour — ≈ 7 oz", True)]


def test_metric_system_output_and_approximation_flag():
    sugar = build_shopping_list([S(R("A", I("sugar", F(500), "g"))),
                                 S(R("B", I("sugar", F(750), "g")))], system="metric")
    assert [format_line(l) for l in sugar] == ["sugar — 1.25 kg"] and not sugar[0].approximate
    oil = build_shopping_list([S(R("A", I("olive oil", F(3), "tbsp")))], system="metric")
    assert [format_line(l) for l in oil] == ["olive oil — ≈ 44 ml"]
    assert oil[0].approximate and oil[0].key == ("olive oil", "volume")


def test_unknown_units_never_convert_or_reduce():
    lines = build_shopping_list([S(R("A", I("garlic", F(4), "clove")))], system="metric")
    assert [format_line(l) for l in lines] == ["garlic — 4 clove"]
    assert not lines[0].approximate and lines[0].key == ("garlic", "clove")


def test_to_taste_prefers_mass_over_counted():
    lines = build_shopping_list([
        S(R("A", I("egg", F(1), None), I("egg", F(2), "oz"))),
        S(R("B", I("egg", None, None)))])
    by_key = {l.key: l for l in lines}
    assert by_key[("egg", "mass")].sources == ("A", "B")
    assert by_key[("egg", None)].sources == ("A",)


def test_to_taste_prefers_counted_over_unknown_unit():
    lines = build_shopping_list([
        S(R("A", I("garlic", F(2), None), I("garlic", F(1), "clove"))),
        S(R("B", I("garlic", None, None)))])
    by_key = {l.key: l for l in lines}
    assert by_key[("garlic", None)].sources == ("A", "B")
    assert by_key[("garlic", "clove")].sources == ("A",)


def test_invalid_system_raises():
    with pytest.raises(ValueError):
        build_shopping_list([], system="imperial")


@pytest.mark.parametrize("line,text", [
    (L("milk", F(1), "cup", True), "milk — ≈ 1 cup"),
    (L("milk", F(5, 4), "cup", True), "milk — ≈ 1¼ cups"),
    (L("olive oil", F(44), "ml", True), "olive oil — ≈ 44 ml"),
    (L("sugar", F(5, 4), "kg"), "sugar — 1.25 kg"),
    (L("water", F(2), "l"), "water — 2 l"),
])
def test_format_line_metric_and_approximate(line, text):
    assert format_line(line) == text
```

- [ ] **Step 2: Run to verify failure.**

Run: `.venv/bin/pytest tests/core/test_shopping.py -q`
Expected: FAIL for the new tests and updated assertions (e.g. `assert ['milk — 1 cup', 'milk — 4 tbsp'] == ['milk — 1¼ cups']`, `ShoppingLine` has no field `approximate`).

- [ ] **Step 3: Implement the new `build_shopping_list` and `format_line` in `shopping_list/core/shopping.py`.**

Signatures and rules:
- `ShoppingLine` appends `approximate: bool = False`. `build_shopping_list(selections: list[Selection], system: str = "us") -> list[ShoppingLine]`; raise `ValueError` if `system not in SYSTEMS`.
- Ingredient with `quantity is None` → to-taste entry unchanged. Otherwise classify via `canonical_unit(ing.unit)` (blank/None means counted):
  - **counted** (`canon is None`, known True): group key `(nk, None)`; add `ing.quantity * factor` to the exact total.
  - **known unit** (`known` True): `info = UNIT_INFO[canon]`; group key `(nk, info.dimension)`; add `ing.quantity * factor * info.factor` to the base total; mark the group approximate if `info.system != system`.
  - **unknown unit** (`known` False): `shown = normalize_unit_text(canon)`; group key `(nk, shown.lower())`; store the first `shown` for display; add `ing.quantity * factor` unscaled by any unit factor.
- Each group keeps: total, kind (`known`/`unknown`/`counted`), first display unit for unknown, entries, and `approximate` flag. `entries` stay `(recipe index, position, ingredient name, recipe name)`.
- To-taste absorption: if any quantified group shares `nk`, pick the target by kind preference rank — known volume (0), known mass (1), counted (2), unknown (3) — and among equal-rank unknown-unit groups by the existing sort key `(first entry's ingredient name.casefold(), shown unit.casefold())`; otherwise create a to-taste-only line keyed `(nk, None)` with both quantities `None`. Final line ordering is computed from the finished line's display name and displayed unit with the existing `_sort_key`.
- Build each group into a `ShoppingLine`:
  - known: `quantity, unit = reduce_for(total, dimension, system, approximate)`; `exact_quantity = quantity`; `approximate` from the group.
  - unknown: `quantity = exact_quantity = total`; `unit = shown`; `approximate = False`.
  - counted: `exact_quantity = total`; `quantity = Fraction(ceil(total))`; `unit = None`; `approximate = False`.
  - to-taste-only: `quantity = exact_quantity = None`, `unit = None`, `approximate = False`.
- `display_name` is `entries[0][2]` after sorting entries by `(recipe index, position)` and `sources` is the deduped recipe-name tuple in that order, as today. Final lines sort by `_sort_key(line.display_name, line.unit)`.
- `format_line`: for `line.unit in METRIC_OUTPUT_UNITS` use `format_decimal(line.quantity)`, otherwise `format_quantity(line.quantity)`; decide the plural suffix from that un-prefixed string (existing rule: `PLURAL_UNITS`, `quantity > 1`, and un-prefixed amount `!= "1"`), then prefix the amount with `"≈ "` when `line.approximate`; keep the existing `f"{line.display_name} — {shown}"` and un-prefixed plural check.

- [ ] **Step 4: Run tests to verify they pass.**

Run: `.venv/bin/pytest tests/core -q` then `.venv/bin/pytest -q`
Expected: all tests PASS (UI tests still pass with the default `system="us"`).

- [ ] **Step 5: Commit.**

```bash
git add shopping_list/core/shopping.py tests/core/test_shopping.py
git commit -m "feat: merge shopping lines by dimension and reduce to clean units"
```

---

### Task 3: Settings storage and migration 2

**Files:**
- Modify: `shopping_list/storage/db.py`
- Create: `shopping_list/storage/settings.py`
- Test: `tests/storage/test_settings.py` (new)

**Interfaces:**
- Consumes: `MIGRATIONS`, `connect` from `storage/db.py`.
- Produces:
  - Migration index 1 (version 2) creating `settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)`.
  - `SettingsRepository(conn: sqlite3.Connection)` with `get(key: str, default: str | None = None) -> str | None` and `set(key: str, value: str) -> None` (upsert via `INSERT ... ON CONFLICT(key) DO UPDATE SET value = excluded.value`).

- [ ] **Step 1: Write the failing tests.**

Create `tests/storage/test_settings.py`:

```python
import sqlite3
from shopping_list.storage.db import MIGRATIONS, connect
from shopping_list.storage.settings import SettingsRepository


def test_get_returns_default_when_missing():
    s = SettingsRepository(connect(":memory:"))
    assert s.get("units.system", "us") == "us"
    assert s.get("missing") is None


def test_set_then_get_and_overwrite():
    s = SettingsRepository(connect(":memory:"))
    s.set("units.system", "metric")
    assert s.get("units.system", "us") == "metric"
    s.set("units.system", "us")
    assert s.get("units.system", "us") == "us"


def test_fresh_database_has_settings_table():
    conn = connect(":memory:")
    assert conn.execute("PRAGMA user_version").fetchone()[0] == len(MIGRATIONS) == 2
    SettingsRepository(conn).set("k", "v")
    assert SettingsRepository(conn).get("k") == "v"


def test_migration_2_upgrades_existing_prd1_database(tmp_path):
    path = tmp_path / "recipes.db"
    old = sqlite3.connect(str(path), isolation_level=None)
    old.executescript(f"BEGIN;\n{MIGRATIONS[0]}\nPRAGMA user_version = 1;\nCOMMIT;")
    old.execute("INSERT INTO recipes (name, servings, created_at) VALUES ('Toast', 2, 'x')")
    old.close()
    conn = connect(path)
    assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    assert conn.execute("SELECT name FROM recipes").fetchone() == ("Toast",)
    SettingsRepository(conn).set("units.system", "metric")
    assert SettingsRepository(conn).get("units.system") == "metric"
    conn.close()
```

- [ ] **Step 2: Run to verify failure.**

Run: `.venv/bin/pytest tests/storage/test_settings.py -q`
Expected: FAIL/collection error for missing `shopping_list.storage.settings`.

- [ ] **Step 3: Implement migration 2 and `SettingsRepository`.**

Append the settings table migration as the second entry of `MIGRATIONS` in `storage/db.py`:

```sql
CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
```

Create `storage/settings.py` with `SettingsRepository` as specified in Interfaces (simple `SELECT value FROM settings WHERE key = ?`, returning `default` when no row).

- [ ] **Step 4: Run tests to verify they pass.**

Run: `.venv/bin/pytest tests/storage -q` then `.venv/bin/pytest -q`
Expected: all tests PASS (existing storage tests compare against `len(MIGRATIONS)`, so they follow the new count).

- [ ] **Step 5: Commit.**

```bash
git add shopping_list/storage/db.py shopping_list/storage/settings.py tests/storage/test_settings.py
git commit -m "feat: add settings table and repository"
```

---

### Task 4: Preferences dialog, menu action and system-aware shopping view

**Files:**
- Create: `shopping_list/ui/preferences_dialog.py`
- Modify: `shopping_list/ui/main_window.py`
- Modify: `shopping_list/ui/shopping_view.py`
- Test: `tests/ui/test_preferences.py` (new)

**Interfaces:**
- Consumes: `SettingsRepository` (Task 3), `SYSTEMS`, `DEFAULT_SYSTEM`, `SYSTEM_SETTING_KEY` (Task 1), `build_shopping_list(..., system=...)` (Task 2).
- Produces:
  - `PreferencesDialog(settings: SettingsRepository, parent=None)` — QDialog titled `Preferences`; attributes `us_radio` (`"US"`), `metric_radio` (`"Metric"`), signal `system_changed = Signal(str)`; toggling a radio persists `units.system` (only when it differs) and emits the new system; Close button closes the dialog.
  - `MainWindow(repo)` — creates `self.settings = SettingsRepository(repo.conn)`, builds `self.shopping = ShoppingView(repo, self.settings)`, a menu bar menu titled `"App"` on macOS (`sys.platform == "darwin"`) else `"Edit"`, exposed as `self.preferences_menu`, containing `self.preferences_action` (`QAction("Preferences…")`). Triggering the action runs `open_preferences()`, which creates a fresh dialog, stores it in `self.preferences_dialog`, connects `system_changed` to `self.shopping.set_system`, and shows it.
  - `ShoppingView(repo, settings: SettingsRepository | None = None, parent=None)` — reads `units.system` from settings (default `"us"` when missing or invalid) at construction and when `settings` is omitted builds one from `repo.conn`; `ShoppingView.set_system(system: str) -> None` ignores unknown systems, switches when different, and calls `_recompute(keep_checked=True)`; `_recompute` and `copy_list` pass `system=self._system` to `build_shopping_list`.

- [ ] **Step 1: Write the failing tests.**

Create `tests/ui/test_preferences.py`:

```python
import sys
from fractions import Fraction as F
from PySide6.QtCore import Qt
from shopping_list.core.models import Ingredient as I, Recipe
from shopping_list.core.units import SYSTEM_SETTING_KEY
from shopping_list.storage.db import connect
from shopping_list.storage.recipes import RecipeRepository
from shopping_list.storage.settings import SettingsRepository
from shopping_list.ui.main_window import MainWindow
from shopping_list.ui.preferences_dialog import PreferencesDialog
from shopping_list.ui.shopping_view import ShoppingView


def seeded(qtbot):
    repo = RecipeRepository(connect(":memory:"))
    with repo.transaction():
        milk = repo.add(Recipe("Milk", 1, [I("milk", F(1), "cup")]))
    return repo, SettingsRepository(repo.conn), milk


def texts(v):
    return [v.list_widget.item(i).text() for i in range(v.list_widget.count())]


def item(v, text):
    return v.list_widget.findItems(text, Qt.MatchExactly)[0]


def test_dialog_reflects_saved_system_and_saves_changes(qtbot):
    _, settings, _ = seeded(qtbot)
    d = PreferencesDialog(settings); qtbot.addWidget(d)
    assert d.us_radio.isChecked() and not d.metric_radio.isChecked()
    with qtbot.waitSignal(d.system_changed) as sig:
        d.metric_radio.setChecked(True)
    assert sig.args == ["metric"] and settings.get(SYSTEM_SETTING_KEY) == "metric"
    d.us_radio.setChecked(True)
    assert settings.get(SYSTEM_SETTING_KEY) == "us"


def test_preferences_action_opens_dialog_from_platform_menu(qtbot):
    repo, _, _ = seeded(qtbot)
    w = MainWindow(repo); qtbot.addWidget(w); w.show()
    assert w.preferences_menu.title() == ("App" if sys.platform == "darwin" else "Edit")
    assert w.preferences_action.text() == "Preferences…"
    assert w.preferences_action in w.preferences_menu.actions()
    w.preferences_action.trigger()
    assert isinstance(w.preferences_dialog, PreferencesDialog)
    assert w.preferences_dialog.isVisible()


def test_switching_to_metric_updates_open_list_and_keeps_checks(qtbot):
    repo, _, milk = seeded(qtbot)
    w = MainWindow(repo); qtbot.addWidget(w); w.show()
    w.shopping.add_recipe(milk)
    item(w.shopping, "milk — 1 cup").setCheckState(Qt.Checked)
    w.preferences_action.trigger()
    w.preferences_dialog.metric_radio.setChecked(True)
    row = item(w.shopping, "milk — ≈ 237 ml")
    assert row.checkState() == Qt.Checked and row.font().strikeOut()
    assert w.settings.get(SYSTEM_SETTING_KEY) == "metric"


def test_new_view_starts_in_saved_system(qtbot):
    repo, settings, milk = seeded(qtbot)
    settings.set(SYSTEM_SETTING_KEY, "metric")
    v = ShoppingView(repo, settings); qtbot.addWidget(v)
    v.add_recipe(milk)
    assert texts(v) == ["milk — ≈ 237 ml"]


def test_view_without_explicit_settings_reads_saved_system(qtbot):
    repo, settings, milk = seeded(qtbot)
    settings.set(SYSTEM_SETTING_KEY, "metric")
    v = ShoppingView(repo); qtbot.addWidget(v)
    v.add_recipe(milk)
    assert texts(v) == ["milk — ≈ 237 ml"]
```

- [ ] **Step 2: Run to verify failure.**

Run: `.venv/bin/pytest tests/ui/test_preferences.py -q`
Expected: FAIL with `ModuleNotFoundError` for `shopping_list.ui.preferences_dialog`.

- [ ] **Step 3: Implement the dialog, window wiring and view changes.**

`ui/preferences_dialog.py`:
- `class PreferencesDialog(QDialog)` with `system_changed = Signal(str)`.
- Build `self.us_radio = QRadioButton("US")`, `self.metric_radio = QRadioButton("Metric")`, put both in an exclusive `QButtonGroup(self)`; check the saved system (`settings.get(SYSTEM_SETTING_KEY, DEFAULT_SYSTEM) == "metric"` → metric, else US) **before** connecting signals; add a `QDialogButtonBox(QDialogButtonBox.StandardButton.Close)` whose `rejected` connects to `self.reject`.
- Connect both radios' `toggled` to `_on_toggled(checked)`: ignore `not checked`; `system = "metric" if self.metric_radio.isChecked() else "us"`; if `settings.get(SYSTEM_SETTING_KEY, DEFAULT_SYSTEM) != system`: `settings.set(SYSTEM_SETTING_KEY, system)`; emit `system_changed.emit(system)`.
- Vertical layout: radios, button box; window title `"Preferences"`.

`ui/main_window.py`:
- Import `sys`, `QAction` from `PySide6.QtGui`, `SettingsRepository`, `PreferencesDialog`.
- In `__init__`: after creating `self.library`, create `self.settings = SettingsRepository(repo.conn)` and pass it to `ShoppingView(repo, self.settings)`; initialize `self.preferences_dialog = None`; add the platform menu (`"App"` if `sys.platform == "darwin"` else `"Edit"`) via `self.menuBar().addMenu(...)` stored as `self.preferences_menu`, add `self.preferences_action = QAction("Preferences…", self)` connected to `self.open_preferences`.
- `open_preferences(self)`: create `PreferencesDialog(self.settings, self)`, connect `system_changed` to `self.shopping.set_system`, store on `self.preferences_dialog`, call `show()`.

`ui/shopping_view.py`:
- Imports: `DEFAULT_SYSTEM`, `SYSTEMS`, `SYSTEM_SETTING_KEY` from `units`; `SettingsRepository` from `storage.settings`.
- Constructor signature `def __init__(self, repo: RecipeRepository, settings: SettingsRepository | None = None, parent=None):`; store `self._settings = settings if settings is not None else SettingsRepository(repo.conn)`; `saved = self._settings.get(SYSTEM_SETTING_KEY, DEFAULT_SYSTEM)`; `self._system = saved if saved in SYSTEMS else DEFAULT_SYSTEM`.
- `set_system(self, system: str) -> None`: if `system not in SYSTEMS` or `system == self._system`: return; set `self._system = system`; `self._recompute(keep_checked=True)`.
- Pass `system=self._system` in both `build_shopping_list` calls (`_recompute`, `copy_list`).

- [ ] **Step 4: Run tests to verify they pass.**

Run: `.venv/bin/pytest tests/ui -q` then `.venv/bin/pytest -q`
Expected: all tests PASS.

- [ ] **Step 5: Commit.**

```bash
git add shopping_list/ui/preferences_dialog.py shopping_list/ui/main_window.py shopping_list/ui/shopping_view.py tests/ui/test_preferences.py
git commit -m "feat: preferences dialog and system-aware shopping list"
```
