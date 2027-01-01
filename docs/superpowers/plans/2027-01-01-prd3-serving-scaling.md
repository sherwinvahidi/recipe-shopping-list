# PRD 3 — Serving Scaling Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let the user set a target servings count per selected recipe, scale ingredient amounts exactly, round counted items up to whole numbers, and show the exact pre-rounding amount in the line tooltip.

**Architecture:** `core/shopping.py` gains a `Selection` dataclass and a new `build_shopping_list(selections)` signature; `ShoppingLine` gains `exact_quantity`. `ui/shopping_view.py` stores `list[Selection]`, adds a 1–999 servings spin box to each selected recipe row, and recomputes immediately on change while keeping checked lines checked. No schema or storage changes; target servings live only in the view.

**Tech Stack:** Python 3.11+, PySide6 ≥ 6.6, stdlib `fractions`, pytest ≥ 8, pytest-qt ≥ 4.4.

**Spec:** `docs/superpowers/specs/2026-10-19-03-serving-scaling-design.md` (with `docs/superpowers/specs/2026-10-19-00-overview.md` for architecture). Builds on the PRD 2 code on `main`.

**Setup:** if the worktree has no `.venv`, run `python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"` first. Baseline on `main`: `.venv/bin/pytest -q` → `311 passed`.

## Global Constraints

- Quantities are exact `fractions.Fraction`, never `float`.
- `shopping_list/core/` must not import PySide6 or `sqlite3`.
- `target_servings` is an int in `1..999`.
- Do not change a recipe's stored base servings, and do not persist target servings.
- No unit conversion (PRD 4). `1 cup` and `4 tbsp` of milk still stay separate lines.
- Ingredient matching stays case/whitespace/plural only; no aliases, no fuzzy matching.
- Exact copy: base-servings label `"serves {n} by default"`; rounded tooltip `"Exact: {amount} · From: {sources}"`; unrounded tooltip `"From: {sources}"`; line separator ` — `; copy prefix `- `; status `"Copied {n} item(s)"` / `"Nothing left to copy"`.
- `ShoppingLine.key` stays `(name_key, unit_key)`.
- Check state rule outside serving changes stays as PRD 2: a line stays checked only while it still exists with the same quantity; a check is dropped when its amount changes. **Exception required by the PRD 3 acceptance criteria:** changing a target servings spin box keeps already-checked lines checked.

---

## File Structure

```
shopping_list/
  core/
    shopping.py        # Task 1: Selection, ShoppingLine.exact_quantity, scaled build_shopping_list
  ui/
    shopping_view.py   # Task 2: servings spin boxes, Selection state, keep-checks, exact tooltips
tests/
  core/test_shopping.py       # Task 1 (extend + migrate existing calls)
  ui/test_shopping_view.py    # Task 2 (extend + one assertion updates)
```

## Review Focus

1. **Tiny scaled counted amounts** (e.g. base 999 → 1 serving of ½ egg = 1/1998). It must round up to `1`, never display `0`. Test: Task 1 `test_tiny_counted_amount_rounds_up_to_one`.
2. **Rounding a counted total must happen after summing**, not per recipe: 1¼ + 1½ eggs → `3`, and ½ + ½ onion → `1`. Tests: Task 1 `test_counted_rounds_up_after_summing_fractional_total` and `test_counted_rounding_happens_after_summing`.
3. **Extreme servings (1–999) with awkward fractions.** Scaling must stay exact (⅓ cup for 3 servings scaled to 9 → `1 cup`; 1/3 cup over 999 servings → `Fraction(1, 2997)`). Tests: Task 1 `test_scale_factor_is_exact_fraction` and `test_extreme_target_servings_stay_exact`.
4. **No-quantity lines and unit-ed lines are never rounded or zeroed by scaling.** `salt` stays `None`; `1 cup` milk at 6 servings of a 4-serving recipe is `3/2 cups`; unknown unit `clove` stays `3/2 clove`. Tests: Task 1 `test_no_quantity_stays_none_when_scaled` and `test_unit_lines_are_never_rounded`.
5. **Target servings and check state across view refreshes.** Changing servings keeps a checked line checked even though its amount changes; removing and re-adding a recipe resets the spin to base servings; `refresh_library` preserves the chosen target; a fresh view starts at base servings. Tests: Task 2 `test_changing_servings_keeps_checked_lines`, `test_remove_and_readd_resets_servings`, `test_refresh_library_preserves_target_servings`, `test_fresh_view_starts_at_base_servings`.

---

### Task 1: Core scaling and counted-item rounding

**Files:**
- Modify: `shopping_list/core/shopping.py`
- Test: `tests/core/test_shopping.py`

**Interfaces:**
- Consumes: existing `name_key`, `canonical_unit`, `normalize_unit_text`, `format_quantity`, `Recipe`, `Ingredient`.
- Produces:
  - `shopping.Selection(recipe: Recipe, target_servings: int)` — frozen dataclass.
  - `shopping.ShoppingLine` gains a sixth field `exact_quantity: Fraction | None` after `sources`.
  - `shopping.build_shopping_list(selections: list[Selection]) -> list[ShoppingLine]`.
  - `ShoppingLine.quantity` is the rounded-up whole number for counted lines (`unit is None` and quantified), otherwise equal to `exact_quantity`; both are `None` for no-quantity lines.

- [ ] **Step 1: Migrate `tests/core/test_shopping.py` to the new API and add the failing tests.**

At the top of `tests/core/test_shopping.py`, change the import to include `Selection`:

```python
from shopping_list.core.shopping import (Selection, ShoppingLine,
                                         build_shopping_list, format_line)
```

Replace the helpers with:

```python
def R(name, *ings): return Recipe(name, 2, list(ings))
def S(recipe, target=None):
    return Selection(recipe, recipe.servings if target is None else target)
def texts(recipes): return [format_line(l) for l in build_shopping_list([S(r) for r in recipes])]
def L(name, q, unit): return ShoppingLine((name, unit), name, q, unit, ("A",), q)
```

Wrap the recipes passed directly to `build_shopping_list` in these existing tests with `S(...)`, and add the sixth `None` field to the directly constructed expected line:

- `test_same_name_and_unit_merge_across_case_and_alias`
- `test_to_taste_absorbed_into_quantified_line`
- `test_to_taste_absorbed_into_first_in_sort_order`
- `test_to_taste_only_entries_become_one_line` → expected `ShoppingLine(("pepper", None), "pepper", None, None, ("A", "B"), None)`
- `test_unknown_unit_groups_case_insensitively`
- `test_sources_follow_selection_order_and_dedupe`

Then append:

```python
def test_template_pancakes_scaled_to_six_servings():
    pancakes = parse_csv_text(TEMPLATE_CSV).to_recipes()[0]  # base 4 servings
    lines = build_shopping_list([S(pancakes, 6)])
    assert [format_line(l) for l in lines] == [
        "baking powder — 5¼ tsp", "egg — 2", "flour — 2¼ cups",
        "milk — 1⅞ cups", "salt", "sugar — 1½ tbsp"]
    egg = next(l for l in lines if l.display_name == "egg")
    assert egg.quantity == F(2) and egg.exact_quantity == F(3, 2)
    assert next(l for l in lines if l.display_name == "flour").quantity == F(9, 4)


def test_template_pancakes_scaled_to_two_servings():
    pancakes = parse_csv_text(TEMPLATE_CSV).to_recipes()[0]
    lines = build_shopping_list([S(pancakes, 2)])
    egg = next(l for l in lines if l.display_name == "egg")
    assert format_line(egg) == "egg — 1"
    assert egg.quantity == F(1) and egg.exact_quantity == F(1, 2)


def test_scale_factor_is_exact_fraction():
    r = Recipe("Oil", 3, [I("oil", F(1, 3), "cup")])
    lines = build_shopping_list([S(r, 9)])
    assert len(lines) == 1 and lines[0].quantity == F(1)
    assert lines[0].exact_quantity == F(1) and format_line(lines[0]) == "oil — 1 cup"


def test_extreme_target_servings_stay_exact():
    big = Recipe("Big", 999, [I("flour", F(1, 3), "cup")])
    single = Recipe("Single", 1, [I("egg", F(1), None)])
    assert build_shopping_list([S(big, 1)])[0].quantity == F(1, 2997)
    egg = build_shopping_list([S(single, 999)])[0]
    assert egg.quantity == F(999) and egg.exact_quantity == F(999)


def test_tiny_counted_amount_rounds_up_to_one():
    r = Recipe("Tiny", 999, [I("egg", F(1, 2), None)])
    line = build_shopping_list([S(r, 1)])[0]
    assert line.exact_quantity == F(1, 1998)
    assert line.quantity == F(1) and format_line(line) == "egg — 1"


def test_counted_rounding_happens_after_summing():
    a = Recipe("A", 2, [I("onion", F(1, 2), None)])
    b = Recipe("B", 2, [I("onions", F(1, 2), None)])
    lines = build_shopping_list([S(a), S(b)])
    assert len(lines) == 1
    assert lines[0].quantity == F(1) and lines[0].exact_quantity == F(1)
    assert format_line(lines[0]) == "onions — 1"


def test_counted_rounds_up_after_summing_fractional_total():
    a = Recipe("A", 4, [I("egg", F(5, 4), None)])
    b = Recipe("B", 4, [I("eggs", F(3, 2), None)])
    lines = build_shopping_list([S(a), S(b)])
    assert len(lines) == 1
    assert lines[0].quantity == F(3) and lines[0].exact_quantity == F(11, 4)
    assert format_line(lines[0]) == "egg — 3"


def test_two_scaled_whole_counted_totals_are_not_rounded():
    a = Recipe("A", 2, [I("onion", F(5, 4), None)])
    b = Recipe("B", 2, [I("onions", F(5, 4), None)])
    lines = build_shopping_list([S(a, 4), S(b, 4)])
    assert len(lines) == 1
    assert lines[0].quantity == F(5) and lines[0].exact_quantity == F(5)
    assert format_line(lines[0]) == "onions — 5"


def test_unit_lines_are_never_rounded():
    r = Recipe("A", 4, [I("milk", F(1), "cup"), I("garlic", F(1), "clove")])
    lines = {l.display_name: l for l in build_shopping_list([S(r, 6)])}
    assert lines["milk"].quantity == F(3, 2) and lines["milk"].exact_quantity == F(3, 2)
    assert lines["garlic"].quantity == F(3, 2) and lines["garlic"].exact_quantity == F(3, 2)


def test_no_quantity_stays_none_when_scaled():
    r = Recipe("A", 4, [I("salt", None, None)])
    line = build_shopping_list([S(r, 6)])[0]
    assert line.quantity is None and line.exact_quantity is None
    assert format_line(line) == "salt"


def test_scaled_recipe_to_taste_still_absorbs():
    a = Recipe("A", 2, [I("salt", None, None)])
    b = Recipe("B", 2, [I("Salt", F(1), "tsp")])
    lines = build_shopping_list([S(a), S(b, 4)])
    assert [format_line(l) for l in lines] == ["salt — 2 tsp"]
    assert lines[0].sources == ("A", "B")
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/pytest tests/core/test_shopping.py -v`
Expected: FAIL at collection with `ImportError: cannot import name 'Selection'`.

- [ ] **Step 3: Implement the scaling core in `shopping_list/core/shopping.py`.**

Add `from math import ceil`, then add the `Selection` dataclass and append `exact_quantity: Fraction | None` as the last field of `ShoppingLine`:

```python
@dataclass(frozen=True)
class Selection:
    recipe: Recipe
    target_servings: int
```

Rewrite `build_shopping_list(selections: list[Selection]) -> list[ShoppingLine]` keeping the existing grouping, to-taste absorption, source ordering, display spelling and sort logic, with these changes:

- Iterate `for r, sel in enumerate(selections):`, set `factor = Fraction(sel.target_servings, sel.recipe.servings)`, and iterate `sel.recipe.ingredients`; `_Entry` still uses `sel.recipe.name` for the recipe name.
- No-quantity entries still go to `to_taste` unchanged (`None` never becomes `0`).
- Quantified entries add `ing.quantity * factor` (exact `Fraction`) to the group total, keyed exactly as before.
- When building each line from a group, let `exact = total`. If the group's unit key is `None` (counted item) and `exact is not None`, set `quantity = Fraction(ceil(exact))`; otherwise `quantity = exact`. Set `exact_quantity = exact`.
- For to-taste-only lines set both `quantity` and `exact_quantity` to `None`.
- Keep grouping, sorting before absorption, `sources` order/dedupe, `format_line` unchanged.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/core -q`
Expected: all core tests PASS.

- [ ] **Step 5: Commit**

```bash
git add shopping_list/core/shopping.py tests/core/test_shopping.py
git commit -m "feat: scale recipes to target servings and round counted items up"
```

---

### Task 2: Shopping view servings controls, check persistence and exact tooltips

**Files:**
- Modify: `shopping_list/ui/shopping_view.py`
- Test: `tests/ui/test_shopping_view.py`

**Interfaces:**
- Consumes: `shopping.Selection`, `shopping.build_shopping_list(selections)`, `ShoppingLine.exact_quantity`, `quantity.format_quantity(q)`.
- Produces: `ShoppingView.servings_spin(recipe_id: int) -> QSpinBox`; selected recipe rows show a spin box (range 1–999, initial value = current target) with a `"serves {base} by default"` label and the existing Remove button.

- [ ] **Step 1: Update one existing test assertion and add the failing UI tests.**

In `tests/ui/test_shopping_view.py`, add `QLabel` to the PySide6 imports (`from PySide6.QtWidgets import QLabel`), and change `test_add_two_recipes_builds_list`'s last line to:

```python
    assert v.selected_list.item(0).text() == "Pancakes"
```

Append:

```python
def test_selected_row_has_servings_spin_box(qtbot):
    _, v, pancakes, _ = seeded(qtbot)
    v.add_recipe(pancakes)
    spin = v.servings_spin(pancakes)
    assert (spin.minimum(), spin.maximum(), spin.value()) == (1, 999, 4)
    row = v.selected_list.itemWidget(v.selected_list.item(0))
    assert "serves 4 by default" in [label.text() for label in row.findChildren(QLabel)]


def test_changing_servings_updates_list_and_tooltips(qtbot):
    _, v, pancakes, _ = seeded(qtbot)
    v.add_recipe(pancakes)
    v.servings_spin(pancakes).setValue(6)
    assert texts(v) == ["baking powder — 5¼ tsp", "egg — 2", "flour — 2¼ cups",
                        "milk — 1⅞ cups", "salt", "sugar — 1½ tbsp"]
    assert item(v, "egg — 2").toolTip() == "Exact: 1½ · From: Pancakes"
    assert item(v, "flour — 2¼ cups").toolTip() == "From: Pancakes"


def test_changing_servings_down_shows_exact_tooltip(qtbot):
    _, v, pancakes, _ = seeded(qtbot)
    v.add_recipe(pancakes)
    v.servings_spin(pancakes).setValue(2)
    assert item(v, "egg — 1").toolTip() == "Exact: ½ · From: Pancakes"


def test_copy_uses_rounded_quantity(qtbot):
    _, v, pancakes, _ = seeded(qtbot)
    v.add_recipe(pancakes)
    v.servings_spin(pancakes).setValue(6)
    for text in texts(v):
        if text != "egg — 2":
            item(v, text).setCheckState(Qt.Checked)
    v.copy_list()
    assert QGuiApplication.clipboard().text() == "- egg — 2"


def test_changing_servings_keeps_checked_lines(qtbot):
    _, v, pancakes, _ = seeded(qtbot)
    v.add_recipe(pancakes)
    item(v, "milk — 1¼ cups").setCheckState(Qt.Checked)
    v.servings_spin(pancakes).setValue(6)
    milk = item(v, "milk — 1⅞ cups")
    assert milk.checkState() == Qt.Checked and milk.font().strikeOut()


def test_remove_and_readd_resets_servings(qtbot):
    _, v, pancakes, _ = seeded(qtbot)
    v.add_recipe(pancakes)
    v.servings_spin(pancakes).setValue(6)
    v.remove_recipe(pancakes)
    v.add_recipe(pancakes)
    assert v.servings_spin(pancakes).value() == 4
    assert "egg — 1" in texts(v)


def test_refresh_library_preserves_target_servings(qtbot):
    _, v, pancakes, _ = seeded(qtbot)
    v.add_recipe(pancakes)
    v.servings_spin(pancakes).setValue(6)
    v.refresh_library()
    assert v.servings_spin(pancakes).value() == 6
    assert "milk — 1⅞ cups" in texts(v)


def test_fresh_view_starts_at_base_servings(qtbot):
    repo, v, pancakes, _ = seeded(qtbot)
    v.add_recipe(pancakes)
    v.servings_spin(pancakes).setValue(6)
    fresh = ShoppingView(repo)
    qtbot.addWidget(fresh)
    fresh.add_recipe(pancakes)
    assert fresh.servings_spin(pancakes).value() == 4


def test_counted_exact_tooltip_for_two_recipes(qtbot):
    repo, v, *_ = seeded(qtbot)
    with repo.transaction():
        a = repo.add(Recipe("A", 4, [I("egg", F(5, 4), None)]))
        b = repo.add(Recipe("B", 4, [I("eggs", F(3, 2), None)]))
    v.refresh_library(); v.add_recipe(a); v.add_recipe(b)
    assert item(v, "egg — 3").toolTip() == "Exact: 2¾ · From: A, B"


def test_whole_counted_total_has_no_exact_tooltip(qtbot):
    repo, v, *_ = seeded(qtbot)
    with repo.transaction():
        a = repo.add(Recipe("A", 2, [I("onion", F(5, 4), None)]))
        b = repo.add(Recipe("B", 2, [I("onions", F(5, 4), None)]))
    v.refresh_library(); v.add_recipe(a); v.add_recipe(b)
    v.servings_spin(a).setValue(4); v.servings_spin(b).setValue(4)
    onion = item(v, "onion — 5")
    assert onion.toolTip() == "From: A, B"
```

- [ ] **Step 2: Run to verify failure**

Run: `.venv/bin/pytest tests/ui/test_shopping_view.py -v`
Expected: FAIL with `AttributeError: 'ShoppingView' object has no attribute 'servings_spin'` and the changed selected-row text assertion.

- [ ] **Step 3: Implement the view changes in `shopping_list/ui/shopping_view.py`.**

Imports: add `QSpinBox` and `QLabel` to the Qt widget imports; import `format_quantity` from `shopping_list.core.quantity`; import `Selection` alongside `build_shopping_list`/`format_line`.

State and wiring:

- Change `self._selected` to `list[Selection]`; add `self._servings_spins: dict[int, QSpinBox] = {}`.
- `selected_ids()` → `[s.recipe.id for s in self._selected]`.
- `servings_spin(recipe_id: int) -> QSpinBox` returns `self._servings_spins[recipe_id]`.
- `add_recipe`: append `Selection(recipe, recipe.servings)` from `self._repo.get(recipe_id)`.
- `remove_recipe`: filter by `s.recipe.id != recipe_id`. `clear_selection`: empty list.
- `follow_replacements`: keep the existing id-remap and dedupe, building `Selection(s.recipe, s.target_servings)` after updating `s.recipe.id`; target is preserved.
- `refresh_library`: fetch `fresh = self._repo.get(s.recipe.id)`; keep `Selection(fresh, s.target_servings)` (default `fresh.servings` only if the target is outside 1–999), report removed names exactly as today, then rebuild/recompute.
- `_rebuild_selected`: item text is `s.recipe.name` (UserRole keeps `r.id`); reset both button and spin dicts. Build a row widget with: stretch, spin box (`setRange(1, 999)`, `setValue(s.target_servings)`, connected to `_set_servings(recipe_id, value)` — connect after setting the initial value), a `QLabel(f"serves {r.servings} by default")`, and the Remove button (existing `_remove_buttons[r.id]` wiring). Store the spin in `_servings_spins[r.id]`, set the item size hint to the row widget's size hint, and use `setItemWidget`.
- `_set_servings(recipe_id: int, value: int)`: replace that selection with `Selection(s.recipe, value)` and call `self._recompute(keep_checked=True)`. Do not rebuild the selected rows.
- `_recompute(self, keep_checked: bool = False)`: build lines from `self._selected`. When `keep_checked` is true, keep every existing `self._checked` key that appears in `lines`, updating its stored value to the line's new `quantity`; otherwise keep the current PRD 2 rule (`_is_checked` equality with the old quantity). Set each item tooltip to `"From: " + ", ".join(line.sources)`, prefixed with `f"Exact: {format_quantity(line.exact_quantity)} · "` when `line.quantity != line.exact_quantity`.
- `copy_list`: build from `self._selected` (copy text still uses the rounded `quantity` via `format_line`).

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/pytest tests/ui/test_shopping_view.py -q` then `.venv/bin/pytest -q`
Expected: all tests PASS (including the unchanged PRD 2 tests such as `test_check_dropped_when_quantity_changes`).

- [ ] **Step 5: Commit**

```bash
git add shopping_list/ui/shopping_view.py tests/ui/test_shopping_view.py
git commit -m "feat: target servings spin box with live scaling and exact tooltips"
```
