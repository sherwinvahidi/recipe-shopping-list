"""Aggregate selected recipes into a merged shopping list."""

from dataclasses import dataclass, field
from fractions import Fraction
from math import ceil

from shopping_list.core.models import Recipe
from shopping_list.core.names import name_key
from shopping_list.core.quantity import format_decimal, format_quantity
from shopping_list.core.reduce import reduce_for
from shopping_list.core.units import (METRIC_OUTPUT_UNITS, SYSTEMS, UNIT_INFO,
                                      canonical_unit, normalize_unit_text)

PLURAL_UNITS = frozenset({"cup", "pint", "quart", "gallon"})

_KNOWN, _UNKNOWN, _COUNTED = "known", "unknown", "counted"


@dataclass(frozen=True)
class Selection:
    recipe: Recipe
    target_servings: int


@dataclass(frozen=True)
class ShoppingLine:
    key: tuple[str, str | None]
    display_name: str
    quantity: Fraction | None
    unit: str | None
    sources: tuple[str, ...]
    exact_quantity: Fraction | None
    approximate: bool = False


# An entry is (recipe index, position, ingredient name, recipe name).
_Entry = tuple[int, int, str, str]


@dataclass
class _Group:
    total: Fraction
    kind: str
    shown: str | None
    entries: list[_Entry] = field(default_factory=list)
    approximate: bool = False


def _sort_key(display_name: str, unit: str | None) -> tuple[str, str]:
    return display_name.casefold(), "" if unit is None else unit.casefold()


def _kind_rank(key: tuple[str, str | None], group: _Group) -> int:
    if group.kind == _KNOWN:
        return 0 if key[1] == "volume" else 1
    if group.kind == _COUNTED:
        return 2
    return 3


def build_shopping_list(selections: list[Selection],
                        system: str = "us") -> list[ShoppingLine]:
    if system not in SYSTEMS:
        raise ValueError(f"unknown unit system: {system!r}")
    groups: dict[tuple[str, str | None], _Group] = {}
    to_taste: dict[str, list[_Entry]] = {}
    for r, sel in enumerate(selections):
        recipe = sel.recipe
        factor = Fraction(sel.target_servings, recipe.servings)
        for p, ing in enumerate(recipe.ingredients):
            nk = name_key(ing.name)
            entry: _Entry = (r, p, ing.name, recipe.name)
            if ing.quantity is None:
                to_taste.setdefault(nk, []).append(entry)
                continue
            canon, known = canonical_unit(ing.unit or "")
            if canon is None:
                key = (nk, None)
                kind = _COUNTED
                added = ing.quantity * factor
                approximate = False
                shown = None
            elif known:
                info = UNIT_INFO[canon]
                key = (nk, info.dimension)
                kind = _KNOWN
                added = ing.quantity * factor * info.factor
                approximate = info.system != system
                shown = None
            else:
                shown = normalize_unit_text(canon)
                key = (nk, shown.lower())
                kind = _UNKNOWN
                added = ing.quantity * factor
                approximate = False
            group = groups.get(key)
            if group is None:
                group = _Group(Fraction(0), kind, shown)
                groups[key] = group
            group.total += added
            if group.shown is None:
                group.shown = shown
            if approximate:
                group.approximate = True
            group.entries.append(entry)

    by_name: dict[str, list[tuple[str, str | None]]] = {}
    for key in groups:
        by_name.setdefault(key[0], []).append(key)

    def target_sort_key(key: tuple[str, str | None]) -> tuple[str, str]:
        group = groups[key]
        first = min(group.entries, key=lambda e: (e[0], e[1]))
        return _sort_key(first[2], group.shown)

    lines_input: list[tuple[tuple[str, str | None], _Group | None, list[_Entry]]] = []
    for nk, entries in to_taste.items():
        keys = by_name.get(nk)
        if keys:
            target = min(keys, key=lambda k: (_kind_rank(k, groups[k]),
                                              target_sort_key(k)))
            groups[target].entries.extend(entries)
        else:
            lines_input.append(((nk, None), None, list(entries)))
    for key, group in groups.items():
        lines_input.append((key, group, group.entries))

    lines: list[ShoppingLine] = []
    for key, group, entries in lines_input:
        entries = sorted(entries, key=lambda e: (e[0], e[1]))
        sources = tuple(dict.fromkeys(e[3] for e in entries))
        if group is None:
            lines.append(ShoppingLine(key, entries[0][2], None, None, sources, None))
            continue
        if group.kind == _KNOWN:
            quantity, unit = reduce_for(group.total, key[1], system,
                                        group.approximate)
            lines.append(ShoppingLine(key, entries[0][2], quantity, unit,
                                      sources, quantity, group.approximate))
        elif group.kind == _UNKNOWN:
            lines.append(ShoppingLine(key, entries[0][2], group.total,
                                      group.shown, sources, group.total))
        else:
            quantity = Fraction(ceil(group.total))
            lines.append(ShoppingLine(key, entries[0][2], quantity, None,
                                      sources, group.total))
    lines.sort(key=lambda l: _sort_key(l.display_name, l.unit))
    return lines


def format_line(line: ShoppingLine) -> str:
    if line.quantity is None:
        return line.display_name
    if line.unit in METRIC_OUTPUT_UNITS:
        shown = format_decimal(line.quantity)
    else:
        shown = format_quantity(line.quantity)
    amount = f"≈ {shown}" if line.approximate else shown
    text = f"{line.display_name} — {amount}"
    if line.unit:
        # Decide on the rounded number shown, so "1 cups" never appears.
        plural = "s" if line.unit in PLURAL_UNITS and line.quantity > 1 and shown != "1" else ""
        text += f" {line.unit}{plural}"
    return text
