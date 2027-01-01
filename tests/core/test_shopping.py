import pytest
from fractions import Fraction as F
from shopping_list.core.importer import parse_csv_text
from shopping_list.core.models import Ingredient as I, Recipe
from shopping_list.core.shopping import (Selection, ShoppingLine,
                                         build_shopping_list, format_line)
from shopping_list.core.template import TEMPLATE_CSV

def R(name, *ings): return Recipe(name, 2, list(ings))
def S(recipe, target=None):
    return Selection(recipe, recipe.servings if target is None else target)
def texts(recipes): return [format_line(l) for l in build_shopping_list([S(r) for r in recipes])]
def L(name, q, unit, approx=False): return ShoppingLine((name, unit), name, q, unit, ("A",), q, approx)

def test_template_pancakes_alone():
    pancakes = parse_csv_text(TEMPLATE_CSV).to_recipes()[0]
    assert texts([pancakes]) == ["baking powder — 3½ tsp", "egg — 1", "flour — 1½ cups",
                                 "milk — 1¼ cups", "salt", "sugar — 1 tbsp"]

def test_same_name_and_unit_merge_across_case_and_alias():
    lines = build_shopping_list([S(R("A", I("olive oil", F(2), "tbsp"))),
                                 S(R("B", I("Olive Oil", F(1), "tablespoon")))])
    assert [format_line(l) for l in lines] == ["olive oil — 3 tbsp"]
    assert lines[0].key == ("olive oil", "volume") and lines[0].sources == ("A", "B")

def test_plural_forms_merge_first_spelling_wins():
    assert texts([R("A", I("onions", F(2), None)), R("B", I("onion", F(1), None))]) == ["onions — 3"]

def test_more_specific_name_stays_separate():
    assert texts([R("A", I("yellow onion", F(1), None)), R("B", I("onion", F(1), None))]) == [
        "onion — 1", "yellow onion — 1"]

def test_different_units_same_dimension_merge():
    lines = build_shopping_list([S(R("A", I("milk", F(1), "cup"))),
                                 S(R("B", I("milk", F(4), "tbsp")))])
    assert [format_line(l) for l in lines] == ["milk — 1¼ cups"]
    assert lines[0].key == ("milk", "volume") and not lines[0].approximate

def test_counted_and_unit_never_merge():
    assert texts([R("A", I("garlic", F(2), None)), R("B", I("garlic", F(4), "clove"))]) == [
        "garlic — 2", "garlic — 4 clove"]

def test_to_taste_absorbed_into_quantified_line():
    lines = build_shopping_list([S(R("A", I("salt", None, None))), S(R("B", I("Salt", F(1), "tsp")))])
    assert [format_line(l) for l in lines] == ["salt — 1 tsp"]
    assert lines[0].key == ("salt", "volume") and lines[0].sources == ("A", "B")

def test_to_taste_prefers_volume_line_over_mass():
    lines = build_shopping_list([
        S(R("A", I("milk", F(4), "oz"), I("milk", F(1), "cup"))),
        S(R("B", I("milk", None, None)))])
    assert [(l.key, l.sources) for l in lines] == [
        (("milk", "volume"), ("A", "B")), (("milk", "mass"), ("A",))]

def test_to_taste_only_entries_become_one_line():
    lines = build_shopping_list([S(R("A", I("pepper", None, None))), S(R("B", I("Pepper", None, "pinch")))])
    assert lines == [ShoppingLine(("pepper", None), "pepper", None, None, ("A", "B"), None)]

def test_unknown_unit_groups_case_insensitively():
    lines = build_shopping_list([S(R("A", I("garlic", F(2), "Clove"))), S(R("B", I("garlic", F(1), "clove ")))])
    assert [(l.key, l.quantity, l.unit) for l in lines] == [(("garlic", "clove"), F(3), "Clove")]

def test_sorted_case_insensitively():
    assert texts([R("A", I("Zucchini", F(1), None), I("apple", F(2), None), I("Banana", F(3), None))]) == [
        "apple — 2", "Banana — 3", "Zucchini — 1"]

def test_sources_follow_selection_order_and_dedupe():
    lines = build_shopping_list([S(R("B", I("egg", F(1), None))),
                                 S(R("A", I("egg", F(2), None), I("eggs", F(1), None)))])
    assert len(lines) == 1 and lines[0].quantity == F(4) and lines[0].sources == ("B", "A")

def test_empty_selection():
    assert build_shopping_list([]) == []

@pytest.mark.parametrize("line,text", [
    (L("olive oil", F(5), "tbsp"), "olive oil — 5 tbsp"),
    (L("milk", F(3, 2), "cup"), "milk — 1½ cups"),
    (L("milk", F(1), "cup"), "milk — 1 cup"),
    (L("milk", F(1, 2), "cup"), "milk — ½ cup"),
    (L("egg", F(3), None), "egg — 3"),
    (L("salt", None, None), "salt"),
    (L("garlic", F(4), "clove"), "garlic — 4 clove"),
    (L("stock", F(2), "pint"), "stock — 2 pints"),
    (L("stock", F(3), "quart"), "stock — 3 quarts"),
    (L("water", F(2), "gallon"), "water — 2 gallons"),
    (L("cream", F(2), "fl oz"), "cream — 2 fl oz"),
    (L("beef", F(2), "lb"), "beef — 2 lb"),
    (L("flour", F(500), "g"), "flour — 500 g"),
    (L("sugar", F(2), "tsp"), "sugar — 2 tsp"),
    (L("milk", 1 + F(1, 250), "cup"), "milk — 1 cup"),
    (L("milk", F(199, 200), "cup"), "milk — 1 cup"),
    (L("milk", F(201, 200), "cup"), "milk — 1.01 cups"),
])
def test_format_line(line, text):
    assert format_line(line) == text


def test_unknown_unit_key_uses_unit_normalization():
    lines = build_shopping_list([S(R("A", I("tomatoes", F(1), "Can."))),
                                 S(R("B", I("tomatoes", F(2), "can")))])
    assert [format_line(l) for l in lines] == ["tomatoes — 3 Can"]

def test_unknown_unit_display_collapses_whitespace():
    assert texts([R("A", I("beans", F(1), "big  can"))]) == ["beans — 1 big can"]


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
    big = Recipe("Big", 999, [I("flour", F(1, 3), "scoop")])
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
    assert format_line(lines[0]) == "onion — 1"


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
    assert format_line(lines[0]) == "onion — 5"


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
