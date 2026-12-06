import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAction, QKeyEvent, QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from logscope.core.columnizers import ColumnizerRegistry
from logscope.core.settings import Settings
from logscope.ui.main_window import MainWindow
from logscope.ui.shortcuts import (
    ShortcutDialog,
    ShortcutManager,
    matches_shortcut,
    normalize_shortcuts,
)


class ShortcutManagerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["logscope-test", "-platform", "offscreen"])

    def test_defaults_are_applied_and_custom_values_persist(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(Path(folder))
            manager = ShortcutManager(settings)
            action = QAction("Open")
            manager.define("open_file", "File", "Open", ("Ctrl+O",), action)

            self.assertEqual(
                [shortcut.toString(QKeySequence.SequenceFormat.PortableText) for shortcut in action.shortcuts()],
                ["Ctrl+O"],
            )
            manager.save({"open_file": ["Alt+O", "Ctrl+Shift+O"]})
            restored = ShortcutManager(Settings(Path(folder)))
            restored.define("open_file", "File", "Open", ("Ctrl+O",), action)

            self.assertEqual(restored.bindings("open_file"), ["Alt+O", "Ctrl+Shift+O"])
            self.assertEqual(
                [shortcut.toString(QKeySequence.SequenceFormat.PortableText) for shortcut in action.shortcuts()],
                ["Alt+O", "Ctrl+Shift+O"],
            )

    def test_conflicts_are_detected_and_duplicate_bindings_are_removed(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = ShortcutManager(Settings(Path(folder)))
            manager.define("first", "Search", "Find", ("Ctrl+F",))
            manager.define("second", "File", "Open", ("Ctrl+O",))

            conflicts = manager.conflicts({
                "first": ["Ctrl+F"],
                "second": ["Ctrl+F"],
            })

            self.assertEqual(conflicts, {"Ctrl+F": ["first", "second"]})
            self.assertEqual(normalize_shortcuts(["Ctrl+F", "Ctrl+F", ""]), ["Ctrl+F"])

    def test_event_shortcuts_use_current_settings(self):
        settings = {"shortcuts": {"copy_selected_lines": ["Alt+C"]}}
        custom = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_C,
            Qt.KeyboardModifier.AltModifier,
        )
        default = QKeyEvent(
            QEvent.Type.KeyPress,
            Qt.Key.Key_C,
            Qt.KeyboardModifier.ControlModifier,
        )

        self.assertTrue(matches_shortcut(settings, "copy_selected_lines", custom, ("Ctrl+C",)))
        self.assertFalse(matches_shortcut(settings, "copy_selected_lines", default, ("Ctrl+C",)))


class ShortcutDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["logscope-test", "-platform", "offscreen"])

    def test_search_restore_and_conflict_block_save(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(Path(folder))
            manager = ShortcutManager(settings)
            manager.define("find", "Search", "Find", ("Ctrl+F",))
            manager.define("open", "File", "Open", ("Ctrl+O",))
            dialog = ShortcutDialog(manager)
            try:
                dialog.search.setText("open")
                visible = []
                for row in range(dialog.table.rowCount()):
                    if not dialog.table.isRowHidden(row):
                        visible.append(dialog.table.item(row, 1).text())
                self.assertEqual(visible, ["Open"])

                open_edits = dialog._edits["open"]
                open_edits[0].setKeySequence(QKeySequence("Ctrl+F"))
                with patch("logscope.ui.shortcuts.QMessageBox.warning") as warning:
                    dialog._save()
                warning.assert_called_once()
                self.assertTrue(settings["shortcuts"] == {})

                dialog.table.selectRow(next(row for command, row in dialog._command_rows() if command == "open"))
                dialog._restore_selected()
                self.assertEqual(open_edits[0].keySequence().toString(), "Ctrl+O")
            finally:
                dialog.close()
                dialog.deleteLater()
                self.app.processEvents()

    def test_search_can_record_shortcut_and_bindings_clear_independently(self):
        with tempfile.TemporaryDirectory() as folder:
            manager = ShortcutManager(Settings(Path(folder)))
            manager.define("copy", "Log view", "Copy selected rows", ("Ctrl+C",))
            manager.define("open", "File", "Open", ("Ctrl+O",))
            dialog = ShortcutDialog(manager)
            try:
                dialog.search_shortcut.setChecked(True)
                self.assertTrue(dialog.search.record_mode)
                self.assertTrue(dialog.search_shortcut.isChecked())
                self.assertEqual(dialog.search_shortcut.text(), "Stop recording")
                QTest.keyClick(dialog.search, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
                self.assertEqual(dialog.search.text(), "Ctrl+C")
                visible = [
                    dialog.table.item(row, 1).text()
                    for row in range(dialog.table.rowCount())
                    if not dialog.table.isRowHidden(row)
                ]
                self.assertEqual(visible, ["Copy selected line(s)", "Copy selected rows"])

                primary, alternate = dialog._edits["copy"]
                alternate.setKeySequence(QKeySequence("Ctrl+Shift+C"))
                primary.edit.setFocus()
                QTest.keyClick(primary.edit, Qt.Key.Key_Escape)
                self.assertTrue(primary.keySequence().isEmpty())
                self.assertEqual(alternate.keySequence().toString(), "Ctrl+Shift+C")
                alternate.clear_button.click()
                self.assertTrue(alternate.keySequence().isEmpty())

                dialog.search_shortcut.click()
                self.assertFalse(dialog.search.record_mode)
                self.assertFalse(dialog.search_shortcut.isChecked())
                self.assertEqual(dialog.search_shortcut.text(), "Record shortcut")
            finally:
                dialog.close()
                dialog.deleteLater()
                self.app.processEvents()


class ShortcutIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["logscope-test", "-platform", "offscreen"])

    def test_main_window_registers_all_defaults_without_conflicts(self):
        with tempfile.TemporaryDirectory() as folder:
            window = MainWindow(Settings(Path(folder)), ColumnizerRegistry())
            try:
                manager = window.shortcut_manager
                bindings = {command: manager.bindings(command) for command in manager.commands}
                self.assertGreater(len(manager.commands), 50)
                self.assertEqual(manager.conflicts(bindings), {})
                self.assertEqual(manager.bindings("toggle_filter_panel"), ["F4", "Ctrl+Shift+F"])
                self.assertEqual(manager.bindings("copy_selected_lines"), ["Ctrl+C"])
            finally:
                window.close()
                window.deleteLater()
                self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
