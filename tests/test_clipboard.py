import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PySide6.QtCore import QItemSelectionModel, Qt
from PySide6.QtGui import QFont, QGuiApplication
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTableView

from logscope.core.bookmarks import Bookmark
from logscope.core.highlight import HighlightEngine, HighlightRule
from logscope.core.settings import Settings
from logscope.ui.clipboard import make_mime_data, rows_html, rows_text
from logscope.ui.contextmenu import _run_builtin
from logscope.ui.models import LogTableModel
from logscope.ui.tableview import LogTableView


class FakeReader:
    def __init__(self, lines):
        self.lines = lines

    def get_line(self, row):
        return self.lines[row]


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


class ClipboardPayloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["logscope-test", "-platform", "offscreen"])

    @classmethod
    def tearDownClass(cls):
        QGuiApplication.clipboard().clear()

    def test_rows_text_adds_one_platform_eol_per_row(self):
        self.assertEqual(rows_text(["one", "two"], "\r\n"), "one\r\ntwo\r\n")
        self.assertEqual(rows_text(["one\n", "two\r\n"], "\n"), "one\ntwo\n")
        self.assertEqual(rows_text([], "\n"), "")
        self.assertEqual(rows_text(["one", "two"]), f"one{os.linesep}two{os.linesep}")

    def test_styled_html_escapes_text_and_keeps_line_styles(self):
        table = QTableView()
        font = QFont("Consolas", 11)
        table.setFont(font)
        rows = [
            ("★", 'a <token> & "quoted"', "#ffffff", "#cc0000", [(2, 10, "#000000", "#ffff00")]),
            ("", "second", "", "", []),
        ]

        rendered = rows_html(table, rows)

        self.assertIn(">a <span", rendered)
        self.assertIn("&lt;token&gt;", rendered)
        self.assertIn("&amp; &quot;quoted&quot;", rendered)
        self.assertIn("font-family:'Consolas'", rendered)
        self.assertIn("color:#ffffff;background-color:#cc0000", rendered)
        self.assertIn("color:#000000;background-color:#ffff00", rendered)
        self.assertEqual(rendered.count("<div "), 2)

    def test_styled_html_uses_aligned_bookmark_column(self):
        table = QTableView()
        rows = [
            ("★", "bookmarked", "", "", []),
            ("", "plain", "", "", []),
        ]

        rendered = rows_html(table, rows, with_bookmarks=True)

        self.assertTrue(rendered.startswith("<table "))
        self.assertEqual(rendered.count("<tr>"), 2)
        self.assertIn("<td ", rendered)
        self.assertIn(">★</td>", rendered)
        self.assertIn('padding-right:0.5em"></td>', rendered)

    def test_mime_data_plain_is_always_present_and_html_is_optional(self):
        table = QTableView()
        rows = [("", "one", "", "", []), ("★", "two", "", "", [])]

        plain = make_mime_data(table, rows, False)
        styled = make_mime_data(table, rows, True)
        bookmarks = make_mime_data(table, rows, False, True)

        self.assertEqual(plain.text(), rows_text(["one", "two"]))
        self.assertFalse(plain.hasHtml())
        self.assertEqual(styled.text(), plain.text())
        self.assertTrue(styled.hasHtml())
        self.assertIn("text/plain", plain.formats())
        self.assertIn("text/html", styled.formats())
        self.assertEqual(bookmarks.text(), rows_text(["\tone", "★\ttwo"]))


class ModelCopyStyleTests(unittest.TestCase):
    def test_model_reports_whole_line_and_word_styles(self):
        view = FakeView()
        highlight = HighlightEngine([
            HighlightRule("ERROR", False, False, "#ffffff", "#cc0000"),
            HighlightRule("token", False, False, "#000000", "#ffff00", False),
        ])
        model = LogTableModel(
            FakeReader(["ERROR token <&>"]),
            view,
            FakeColumnizer(),
            highlight,
            {0: Bookmark(marker="!")},
            initial_rows=1,
        )

        text, fg, bg, spans = model.copy_line_style(0)

        self.assertEqual((text, fg, bg), ("ERROR token <&>", "#ffffff", "#cc0000"))
        self.assertEqual(spans, [(6, 11, "#000000", "#ffff00")])
        self.assertEqual(model.copy_bookmark(0), "!")


class ClipboardIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["logscope-test", "-platform", "offscreen"])

    @classmethod
    def tearDownClass(cls):
        QGuiApplication.clipboard().clear()

    def setUp(self):
        self.highlight = HighlightEngine([HighlightRule("ERROR", False, False, "#ffffff", "#cc0000")])
        self.model = LogTableModel(
            FakeReader(["first", "ERROR second"]), FakeView(), FakeColumnizer(), self.highlight,
            {}, initial_rows=2,
        )
        self.model.marker = "★"
        self.model.bookmarks[1] = Bookmark(marker="!")

    def _select_all_rows(self, table):
        for row in range(self.model.rowCount()):
            table.selectionModel().select(
                self.model.index(row, 0),
                QItemSelectionModel.SelectionFlag.Select | QItemSelectionModel.SelectionFlag.Rows,
            )

    def test_ctrl_c_uses_plain_and_styled_payload_from_setting(self):
        for with_styles, with_bookmarks in ((False, False), (True, False), (False, True), (True, True)):
            with self.subTest(with_styles=with_styles, with_bookmarks=with_bookmarks):
                settings = {
                    "copy_selected_with_styles": with_styles,
                    "copy_selected_with_bookmarks": with_bookmarks,
                }
                table = LogTableView(self.model, QFont("Consolas", 10), settings=settings)
                self._select_all_rows(table)
                table.show()
                self.app.processEvents()

                QTest.keyClick(table, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
                self.app.processEvents()
                mime = QGuiApplication.clipboard().mimeData()

                lines = ["\tfirst", "!\tERROR second"] if with_bookmarks else ["first", "ERROR second"]
                self.assertEqual(mime.text(), rows_text(lines))
                self.assertEqual(mime.hasHtml(), with_styles)
                if with_styles:
                    self.assertIn("color:#ffffff;background-color:#cc0000", mime.html())
                    self.assertEqual("<table " in mime.html(), with_bookmarks)
                table.close()
                table.deleteLater()
                self.app.processEvents()

    def test_copy_style_setting_defaults_off_and_persists(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(Path(folder))
            self.assertFalse(settings["copy_selected_with_styles"])
            self.assertFalse(settings["copy_selected_with_bookmarks"])
            settings["copy_selected_with_styles"] = True
            settings["copy_selected_with_bookmarks"] = True
            restored = Settings(Path(folder))
            self.assertTrue(restored["copy_selected_with_styles"])
            self.assertTrue(restored["copy_selected_with_bookmarks"])

    def test_numbered_context_copy_uses_platform_eol(self):
        messages = []
        tab = SimpleNamespace(
            reader=FakeReader(["first", "second", "third", "fourth"]),
            status_message=SimpleNamespace(emit=messages.append),
        )
        context = SimpleNamespace(lines=np.array([1, 3], dtype=np.int64))

        _run_builtin(tab, "copy_numbered", context)
        self.app.processEvents()

        self.assertEqual(
            QGuiApplication.clipboard().text(),
            rows_text(["2\tsecond", "4\tfourth"]),
        )
        self.assertEqual(len(messages), 1)


if __name__ == "__main__":
    unittest.main()
