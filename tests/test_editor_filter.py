import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtGui import QFont, QTextCursor
from PySide6.QtWidgets import QApplication, QStyleOptionViewItem, QWidget

from logscope.core.columnizers import ColumnizerRegistry
from logscope.core.highlight import HighlightEngine
from logscope.core.settings import Settings
from logscope.ui.log_tab import LogTab
from logscope.ui.models import GUTTER, LogTableModel
from logscope.ui.tableview import LogTableView


class FakeReader:
    def __init__(self, text):
        self.text = text

    def get_line(self, _row):
        return self.text


class FakeView:
    @staticmethod
    def line_number(row):
        return row


class FakeColumnizer:
    @staticmethod
    def column_names():
        return ["Message"]

    @staticmethod
    def split_at(_row, text):
        return [text]


class EditorFilterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["logscope-test", "-platform", "offscreen"])

    def _editor(self, wrap):
        text = "first selected last"
        reader = FakeReader(text)
        model = LogTableModel(
            reader, FakeView(), FakeColumnizer(), HighlightEngine(), {}, initial_rows=1
        )
        table = LogTableView(model, QFont("Consolas", 10), settings={})
        table.wrap = wrap
        parent = QWidget()
        index = model.index(0, GUTTER)
        editor = table._delegate.createEditor(parent, QStyleOptionViewItem(), index)
        table._delegate.setEditorData(editor, index)
        self.app.processEvents()
        return text, table, parent, editor

    def test_editor_context_menu_adds_filter_only_for_selected_text(self):
        for wrap in (False, True):
            with self.subTest(wrap=wrap):
                text, table, parent, editor = self._editor(wrap)
                try:
                    filtered = []
                    table.filter_selected.connect(filtered.append)
                    cursor = editor.textCursor() if wrap else None
                    if wrap:
                        cursor.clearSelection()
                        editor.setTextCursor(cursor)
                    else:
                        editor.deselect()

                    standard = editor.createStandardContextMenu()
                    without_selection = editor.field_context_menu()
                    self.assertNotIn("Filter selected text", [a.text() for a in without_selection.actions()])
                    self.assertEqual(
                        [a.text() for a in standard.actions()],
                        [a.text() for a in without_selection.actions()],
                    )

                    if wrap:
                        cursor.setPosition(text.index("selected"))
                        cursor.setPosition(
                            text.index("selected") + len("selected"),
                            QTextCursor.MoveMode.KeepAnchor,
                        )
                        editor.setTextCursor(cursor)
                    else:
                        editor.setSelection(text.index("selected"), len("selected"))

                    standard = editor.createStandardContextMenu()
                    with_selection = editor.field_context_menu()
                    self.assertEqual(
                        [a.text() for a in standard.actions()],
                        [a.text() for a in with_selection.actions()[:len(standard.actions())]],
                    )
                    action = next(a for a in with_selection.actions()
                                  if a.text() == "Filter selected text")
                    action.trigger()
                    self.assertEqual(filtered, ["selected"])
                finally:
                    parent.deleteLater()
                    table.deleteLater()
                    self.app.processEvents()

    def test_log_tab_filters_selected_text_literally_case_sensitively(self):
        tab = SimpleNamespace(set_filter_spec=Mock(), show_filter=Mock())

        LogTab.filter_selected_text(tab, "a.*literal")

        tab.set_filter_spec.assert_called_once_with(
            {
                "text": "a.*literal",
                "regex": False,
                "case": True,
                "invert": False,
                "context": 0,
            },
            apply=True,
        )
        tab.show_filter.assert_called_once_with(True)

    def test_all_panel_and_sticky_editors_are_wired(self):
        calls = []
        column_calls = []

        def record(_self, text):
            calls.append(text)

        def record_column(_self, table, column):
            column_calls.append((table, column))

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "sample.log"
            path.write_text("selected\n", encoding="utf-8")
            with patch.object(LogTab, "filter_selected_text", record), \
                    patch.object(LogTab, "edit_column_highlights", record_column), \
                    patch("logscope.ui.log_tab.ReaderWorker.start"):
                tab = LogTab(
                    str(path),
                    Settings(Path(folder) / "settings"),
                    ColumnizerRegistry(),
                    HighlightEngine(),
                )
                try:
                    tables = (tab.table, tab.ftable, tab.stable, *(box.strip for box in tab.boxes))
                    for number, table in enumerate(tables):
                        table.filter_selected.emit(f"value-{number}")
                        table.column_highlight_requested.emit(GUTTER)
                    self.assertEqual(calls, [f"value-{number}" for number in range(6)])
                    self.assertEqual([column for _table, column in column_calls], [GUTTER] * 6)
                finally:
                    tab.shutdown()
                    tab.deleteLater()
                    self.app.processEvents()


if __name__ == "__main__":
    unittest.main()
