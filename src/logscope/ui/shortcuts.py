"""Central shortcut registry, persistence and conflict detection."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QAction, QKeyEvent, QKeySequence
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QMessageBox, QPushButton, QKeySequenceEdit, QTableWidget, QTableWidgetItem, QToolButton, QVBoxLayout,
    QWidget,
)

LOCAL_DEFAULTS = {
    "copy_selected_lines": ("Ctrl+C",),
    "scroll_columns_left": ("Left",),
    "scroll_columns_right": ("Right",),
    "close_panel_find": ("Esc",),
}

LOCAL_LABELS = {
    "copy_selected_lines": ("Log view", "Copy selected line(s)"),
    "scroll_columns_left": ("Log view", "Scroll columns left"),
    "scroll_columns_right": ("Log view", "Scroll columns right"),
    "close_panel_find": ("Find", "Close panel find bar"),
}


def clean_label(text: str) -> str:
    return text.replace("&", "").replace("…", "").strip()


def command_id(category: str, label: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "_", f"{clean_label(category)} {clean_label(label)}".lower()).strip("_")
    return text


def normalize_shortcut(value) -> str:
    if not isinstance(value, (str, QKeySequence)):
        return ""
    return QKeySequence(value).toString(QKeySequence.SequenceFormat.PortableText).strip()


def normalize_shortcuts(values) -> list[str]:
    out = []
    for value in values if isinstance(values, (list, tuple)) else [values]:
        key = normalize_shortcut(value)
        if key and key not in out:
            out.append(key)
        if len(out) == 2:
            break
    return out


def shortcut_bindings(settings, command: str, defaults=()) -> list[str]:
    saved = settings.get("shortcuts", {}) if isinstance(settings, dict) else settings["shortcuts"]
    values = saved.get(command, defaults) if isinstance(saved, dict) else defaults
    return normalize_shortcuts(values)


def matches_shortcut(settings, command: str, event: QKeyEvent, defaults=()) -> bool:
    pressed = normalize_shortcut(QKeySequence(event.keyCombination()))
    return bool(pressed) and pressed in shortcut_bindings(settings, command, defaults)


@dataclass
class ShortcutCommand:
    command: str
    category: str
    label: str
    defaults: list[str]
    actions: list[QAction] = field(default_factory=list)


class ShortcutManager:
    def __init__(self, settings) -> None:
        self.settings = settings
        self.commands: dict[str, ShortcutCommand] = {}
        for command, defaults in LOCAL_DEFAULTS.items():
            category, label = LOCAL_LABELS[command]
            self.define(command, category, label, defaults)

    def define(self, command: str, category: str, label: str, defaults=(), action: QAction | None = None) -> None:
        existing = self.commands.get(command)
        if existing is None:
            existing = self.commands[command] = ShortcutCommand(
                command, clean_label(category), clean_label(label), normalize_shortcuts(defaults)
            )
        if action is not None and action not in existing.actions:
            existing.actions.append(action)
        self.apply(command)

    def bindings(self, command: str) -> list[str]:
        spec = self.commands.get(command)
        return shortcut_bindings(self.settings, command, spec.defaults if spec else ())

    def apply(self, command: str | None = None) -> None:
        commands = [self.commands[command]] if command in self.commands else list(self.commands.values())
        for spec in commands:
            sequences = [QKeySequence(text) for text in self.bindings(spec.command)]
            for action in spec.actions:
                action.setShortcuts(sequences)

    def save(self, bindings: dict[str, list[str]]) -> None:
        value = {}
        for spec in self.commands.values():
            value[spec.command] = normalize_shortcuts(bindings.get(spec.command, self.bindings(spec.command)))
        self.settings["shortcuts"] = value
        self.apply()

    def conflicts(self, bindings: dict[str, list[str]]) -> dict[str, list[str]]:
        owners: dict[str, list[str]] = {}
        for command, values in bindings.items():
            for key in normalize_shortcuts(values):
                owners.setdefault(key, []).append(command)
        return {key: commands for key, commands in owners.items() if len(commands) > 1}


class ShortcutSearchLineEdit(QLineEdit):
    """Search normally, or capture a complete shortcut when record mode is enabled."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.record_mode = False

    def set_record_mode(self, on: bool) -> None:
        self.record_mode = bool(on)
        self.setPlaceholderText(
            "Press a shortcut to search…" if self.record_mode
            else "Search commands, categories, or shortcuts…"
        )
        if self.record_mode:
            self.clear()
        self.setFocus()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if self.record_mode and not (event.key() in (Qt.Key.Key_Shift, Qt.Key.Key_Control,
                                                    Qt.Key.Key_Alt, Qt.Key.Key_Meta)):
            sequence = normalize_shortcut(QKeySequence(event.keyCombination()))
            if sequence:
                self.setText(sequence)
                self.selectAll()
                event.accept()
                return
        super().keyPressEvent(event)


class ClearableKeySequenceEdit(QKeySequenceEdit):
    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and event.modifiers() == Qt.KeyboardModifier.NoModifier:
            self.clear()
            event.accept()
            return
        super().keyPressEvent(event)


class ShortcutCaptureWidget(QWidget):
    """A shortcut field with independent clearing by Esc or its clear button."""

    keySequenceChanged = Signal(QKeySequence)

    def __init__(self, sequence: QKeySequence, parent=None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        self.edit = ClearableKeySequenceEdit(sequence)
        self.edit.setMaximumSequenceLength(1)
        self.edit.setToolTip("Click and press a shortcut. Press Esc to clear this shortcut.")
        self.clear_button = QToolButton()
        self.clear_button.setText("×")
        self.clear_button.setToolTip("Clear this shortcut")
        self.clear_button.clicked.connect(self.clear)
        layout.addWidget(self.edit, 1)
        layout.addWidget(self.clear_button)
        self.edit.keySequenceChanged.connect(self.keySequenceChanged)

    def keySequence(self) -> QKeySequence:
        return self.edit.keySequence()

    def setKeySequence(self, sequence: QKeySequence) -> None:
        self.edit.setKeySequence(sequence)

    def clear(self) -> None:
        self.edit.clear()

class ShortcutDialog(QDialog):
    def __init__(self, manager: ShortcutManager, parent=None) -> None:
        super().__init__(parent)
        self.manager = manager
        self.setWindowTitle("Keyboard shortcuts")
        self.resize(920, 600)
        self.search = ShortcutSearchLineEdit()
        self.search.setPlaceholderText("Search commands, categories, or shortcuts…")
        self.search.textChanged.connect(self._filter_rows)
        self.search_shortcut = QToolButton()
        self.search_shortcut.setText("Record shortcut")
        self.search_shortcut.setCheckable(True)
        self.search_shortcut.setToolTip("Toggle shortcut-recording mode for the search box")
        self.search_shortcut.toggled.connect(self._set_shortcut_search_mode)

        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["Category", "Command", "Primary", "Alternate", "Status"])
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self._edits: dict[str, tuple] = {}
        self._fill_rows()

        clear = QPushButton("Clear both selected")
        clear.clicked.connect(self._clear_selected)
        restore = QPushButton("Restore selected defaults")
        restore.clicked.connect(self._restore_selected)
        restore_all = QPushButton("Restore all defaults")
        restore_all.clicked.connect(self._restore_all)
        hint = QLabel(
            "Click a shortcut field and press the desired key combination. "
            "Use Alt, Ctrl, Shift and a key where possible; duplicate shortcuts must be resolved before saving."
        )
        hint.setWordWrap(True)

        bar = QHBoxLayout()
        bar.addWidget(clear)
        bar.addWidget(restore)
        bar.addWidget(restore_all)
        bar.addStretch(1)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)

        lay = QVBoxLayout(self)
        search_row = QHBoxLayout()
        search_row.addWidget(self.search, 1)
        search_row.addWidget(self.search_shortcut)
        lay.addLayout(search_row)
        lay.addWidget(self.table, 1)
        lay.addWidget(hint)
        lay.addLayout(bar)
        lay.addWidget(buttons)

    def _set_shortcut_search_mode(self, on: bool) -> None:
        self.search.set_record_mode(on)
        self.search_shortcut.setText("Stop recording" if on else "Record shortcut")
        self.search_shortcut.setToolTip(
            "Shortcut recording is active; click to return to text search."
            if on else "Toggle shortcut-recording mode for the search box"
        )

    def _fill_rows(self) -> None:
        for spec in sorted(self.manager.commands.values(), key=lambda x: (x.category.lower(), x.label.lower())):
            row = self.table.rowCount()
            self.table.insertRow(row)
            category = QTableWidgetItem(spec.category)
            command = QTableWidgetItem(spec.label)
            category.setData(Qt.ItemDataRole.UserRole, spec.command)
            for col, item in ((0, category), (1, command)):
                item.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
                self.table.setItem(row, col, item)
            edits = []
            current = self.manager.bindings(spec.command)
            for index, col in enumerate((2, 3)):
                edit = ShortcutCaptureWidget(QKeySequence(current[index] if index < len(current) else ""))
                edit.keySequenceChanged.connect(self._check_conflicts)
                self.table.setCellWidget(row, col, edit)
                edits.append(edit)
            status = QTableWidgetItem("")
            status.setFlags(Qt.ItemFlag.ItemIsEnabled | Qt.ItemFlag.ItemIsSelectable)
            self.table.setItem(row, 4, status)
            self._edits[spec.command] = tuple(edits)
        self._check_conflicts()

    def _command_rows(self) -> list[tuple[str, int]]:
        out = []
        for row in range(self.table.rowCount()):
            out.append((self.table.item(row, 0).data(Qt.ItemDataRole.UserRole), row))
        return out

    def bindings(self) -> dict[str, list[str]]:
        return {
            command: normalize_shortcuts([primary.keySequence(), alternate.keySequence()])
            for command, (primary, alternate) in self._edits.items()
        }

    def _check_conflicts(self, *_args) -> None:
        bindings = self.bindings()
        conflicts = self.manager.conflicts(bindings)
        commands_by_key = {command: [] for command in bindings}
        for key, commands in conflicts.items():
            for command in commands:
                commands_by_key[command].append(key)
        for command, row in self._command_rows():
            item = self.table.item(row, 4)
            keys = commands_by_key.get(command) or []
            if keys:
                labels = [self.manager.commands[c].label for k in keys for c in conflicts[k] if c != command]
                item.setText("Conflict: " + ", ".join(dict.fromkeys(labels)))
                item.setForeground(Qt.GlobalColor.red)
            else:
                item.setText("")

    def _filter_rows(self, text: str) -> None:
        needle = text.strip().lower()
        for command, row in self._command_rows():
            spec = self.manager.commands[command]
            haystack = " ".join((spec.category, spec.label, *self.bindings()[command])).lower()
            self.table.setRowHidden(row, bool(needle and needle not in haystack))

    def _selected_commands(self) -> list[str]:
        commands = [self.table.item(row, 0).data(Qt.ItemDataRole.UserRole)
                    for row in {index.row() for index in self.table.selectedIndexes()}]
        return sorted(set(commands))

    def _clear_selected(self) -> None:
        for command in self._selected_commands():
            for edit in self._edits[command]:
                edit.clear()
        self._check_conflicts()

    def _restore_selected(self) -> None:
        for command in self._selected_commands():
            defaults = self.manager.commands[command].defaults
            for index, edit in enumerate(self._edits[command]):
                edit.setKeySequence(QKeySequence(defaults[index] if index < len(defaults) else ""))
        self._check_conflicts()

    def _restore_all(self) -> None:
        for command, edits in self._edits.items():
            defaults = self.manager.commands[command].defaults
            for index, edit in enumerate(edits):
                edit.setKeySequence(QKeySequence(defaults[index] if index < len(defaults) else ""))
        self._check_conflicts()

    def _save(self) -> None:
        bindings = self.bindings()
        conflicts = self.manager.conflicts(bindings)
        if conflicts:
            lines = []
            for key, commands in sorted(conflicts.items()):
                lines.append(f"{key}: " + ", ".join(self.manager.commands[c].label for c in commands))
            QMessageBox.warning(
                self, "Shortcut conflicts",
                "Each shortcut must be assigned to only one command. Resolve these conflicts first:\n\n"
                + "\n".join(lines),
            )
            return
        self.manager.save(bindings)
        self.accept()
