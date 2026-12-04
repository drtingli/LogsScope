"""Editor for the regex highlight rules of one log column."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPushButton, QTableWidget, QVBoxLayout,
)

from ..core.column_highlight import DEFAULT_BG, DEFAULT_FG, MAX_COLUMN_RULES, validate_pattern
from .appearance import ColorField


class ColumnHighlightDialog(QDialog):
    def __init__(self, columnizer: str, column: str, rules, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Column highlight rules — {column}")
        self.resize(900, 360)
        layout = QVBoxLayout(self)
        intro = QLabel(
            f"<b>{column}</b> · {columnizer}<br>"
            "Rules apply only to this column. The first matching rule wins for overlapping matches."
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["On", "Regular expression", "Case", "Text", "Background", ""])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.table.setAlternatingRowColors(True)
        layout.addWidget(self.table, 1)

        actions = QHBoxLayout()
        self.add_btn = QPushButton("Add rule")
        self.add_btn.clicked.connect(lambda: self._add_rule())
        actions.addWidget(self.add_btn)
        actions.addStretch(1)
        layout.addLayout(actions)

        self.error = QLabel("")
        self.error.setStyleSheet("color: #b91c1c;")
        self.error.setVisible(False)
        layout.addWidget(self.error)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        for rule in rules:
            self._add_rule(rule)
        if not rules:
            self._add_rule()

    def _add_rule(self, rule=None) -> None:
        if self.table.rowCount() >= MAX_COLUMN_RULES:
            return
        rule = rule or {}
        row = self.table.rowCount()
        self.table.insertRow(row)
        enabled = QCheckBox()
        enabled.setChecked(rule.get("enabled") is not False)
        pattern = QLineEdit(str(rule.get("pattern") or ""))
        pattern.setPlaceholderText("Regular expression, for example: ERROR|FATAL")
        case = QCheckBox()
        case.setChecked(bool(rule.get("case_sensitive")))
        fg = ColorField(str(rule.get("fg") or DEFAULT_FG), False)
        bg = ColorField(str(rule.get("bg") or DEFAULT_BG), False)
        remove = QPushButton("Remove")
        remove.clicked.connect(lambda: self._remove_rule(remove))
        for col, widget in enumerate((enabled, pattern, case, fg, bg, remove)):
            self.table.setCellWidget(row, col, widget)
        self.table.resizeRowsToContents()
        self.add_btn.setEnabled(self.table.rowCount() < MAX_COLUMN_RULES)
        pattern.setFocus()

    def _remove_rule(self, button) -> None:
        for row in range(self.table.rowCount()):
            if self.table.cellWidget(row, 5) is button:
                self.table.removeRow(row)
                break
        self.add_btn.setEnabled(True)

    def _show_error(self, row: int, text: str) -> None:
        self.error.setText(f"Row {row + 1}: {text}")
        self.error.setVisible(True)
        self.table.selectRow(row)
        self.table.cellWidget(row, 1).setFocus()

    def accept(self) -> None:
        rules = self.rules()
        if rules is None:
            return
        super().accept()

    def rules(self) -> list[dict] | None:
        rules = []
        for row in range(self.table.rowCount()):
            pattern = self.table.cellWidget(row, 1).text()
            if not pattern:
                continue
            error = validate_pattern(pattern)
            if error is not None:
                self._show_error(row, f"Invalid regular expression: {error}")
                return None
            rules.append({
                "enabled": self.table.cellWidget(row, 0).isChecked(),
                "pattern": pattern,
                "case_sensitive": self.table.cellWidget(row, 2).isChecked(),
                "fg": self.table.cellWidget(row, 3).value(),
                "bg": self.table.cellWidget(row, 4).value(),
            })
        self.error.setVisible(False)
        return rules
