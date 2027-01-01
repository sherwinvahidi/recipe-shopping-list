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
