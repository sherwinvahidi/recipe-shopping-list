"""Preferences dialog: choose US or metric units for the shopping list."""
from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox,
                               QRadioButton, QVBoxLayout)

from shopping_list.core.units import DEFAULT_SYSTEM, SYSTEM_SETTING_KEY
from shopping_list.storage.settings import SettingsRepository


class PreferencesDialog(QDialog):
    system_changed = Signal(str)

    def __init__(self, settings: SettingsRepository, parent=None):
        super().__init__(parent)
        self._settings = settings
        self.setWindowTitle("Preferences")
        self.us_radio = QRadioButton("US")
        self.metric_radio = QRadioButton("Metric")
        group = QButtonGroup(self)
        group.addButton(self.us_radio)
        group.addButton(self.metric_radio)
        saved = settings.get(SYSTEM_SETTING_KEY, DEFAULT_SYSTEM)
        if saved == "metric":
            self.metric_radio.setChecked(True)
        else:
            self.us_radio.setChecked(True)
        self.us_radio.toggled.connect(self._on_toggled)
        self.metric_radio.toggled.connect(self._on_toggled)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        layout = QVBoxLayout(self)
        layout.addWidget(self.us_radio)
        layout.addWidget(self.metric_radio)
        layout.addWidget(buttons)

    def _on_toggled(self, checked: bool) -> None:
        if not checked:
            return
        system = "metric" if self.metric_radio.isChecked() else "us"
        if self._settings.get(SYSTEM_SETTING_KEY, DEFAULT_SYSTEM) != system:
            self._settings.set(SYSTEM_SETTING_KEY, system)
            self.system_changed.emit(system)
