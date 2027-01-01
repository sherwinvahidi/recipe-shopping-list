"""Main window: hosts the Library and Shopping tabs."""
from __future__ import annotations

import sys

from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMainWindow, QTabWidget

from shopping_list.storage.recipes import RecipeRepository
from shopping_list.storage.settings import SettingsRepository
from shopping_list.ui.library_view import LibraryView
from shopping_list.ui.preferences_dialog import PreferencesDialog
from shopping_list.ui.shopping_view import ShoppingView


class MainWindow(QMainWindow):
    def __init__(self, repo: RecipeRepository):
        super().__init__()
        self.setWindowTitle("Recipe Shopping List")
        self.library = LibraryView(repo)
        self.settings = SettingsRepository(repo.conn)
        self.shopping = ShoppingView(repo, self.settings)
        self.tabs = QTabWidget()
        self.tabs.addTab(self.library, "Library")
        self.tabs.addTab(self.shopping, "Shopping")
        self.library.recipes_replaced.connect(self.shopping.follow_replacements)
        self.library.recipes_changed.connect(self.shopping.refresh_library)
        self.shopping.status_message.connect(
            lambda msg: self.statusBar().showMessage(msg, 5000))
        self.preferences_dialog = None
        self.preferences_menu = self.menuBar().addMenu(
            "App" if sys.platform == "darwin" else "Edit")
        self.preferences_action = QAction("Preferences…", self)
        self.preferences_action.triggered.connect(self.open_preferences)
        self.preferences_menu.addAction(self.preferences_action)
        self.setCentralWidget(self.tabs)
        self.resize(900, 600)

    def open_preferences(self) -> None:
        self.preferences_dialog = PreferencesDialog(self.settings, self)
        self.preferences_dialog.system_changed.connect(self.shopping.set_system)
        self.preferences_dialog.show()
