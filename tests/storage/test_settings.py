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
