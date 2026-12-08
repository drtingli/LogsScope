import tempfile
import unittest
from pathlib import Path

from PySide6.QtWidgets import QApplication, QLineEdit
from PySide6.QtCore import QCoreApplication, QEvent, Qt

from logscope.core.column_highlight import ColumnHighlightEngine, merge_spans, sanitize_rules, validate_pattern
from logscope.core.highlight import HighlightEngine, HighlightRule
from logscope.core.settings import Settings
from logscope.ui.columnhighlightdialog import ColumnHighlightDialog
from logscope.ui.dialogs import C_ON, HighlightDialog
from logscope.ui.models import GUTTER, SPANS_ROLE, LogTableModel


class Reader:
    def __init__(self, text):
        self.text = text

    def get_line(self, _row):
        return self.text


class View:
    @staticmethod
    def line_number(row):
        return row


class TwoColumnizer:
    name = "Two fields"

    @staticmethod
    def column_names():
        return ["Level", "Message"]

    @staticmethod
    def split_at(_row, _text):
        return ["ERROR", "token in message"]


class ColumnHighlightCoreTests(unittest.TestCase):
    def test_rules_sanitize_and_validate_regex(self):
        rules = sanitize_rules([
            {"pattern": "ERROR", "fg": "#AABBCC", "case_sensitive": True},
            {"pattern": "(", "fg": "#ffffff"},
            {"pattern": "", "fg": "#000000"},
            3,
        ])
        self.assertEqual(len(rules), 1)
        self.assertEqual(rules[0]["fg"], "#aabbcc")
        self.assertTrue(rules[0]["case_sensitive"])
        self.assertIsNone(validate_pattern("ERROR|FATAL"))
        self.assertIsNotNone(validate_pattern("("))

    def test_engine_respects_case_enabled_and_rule_priority(self):
        engine = ColumnHighlightEngine([
            {"pattern": "error", "fg": "#ffffff", "bg": "#cc0000", "enabled": True},
            {"pattern": "token", "fg": "#000000", "bg": "#ffff00", "enabled": False},
        ])
        self.assertEqual(engine.spans("ERROR token"), [(0, 5, "#ffffff", "#cc0000")])
        self.assertEqual(ColumnHighlightEngine([{
            "pattern": "error", "case_sensitive": True,
        }]).spans("ERROR"), [])

    def test_column_spans_override_global_overlaps(self):
        global_spans = [(0, 5, "#000000", "#cccccc")]
        column_spans = [(2, 4, "#ffffff", "#cc0000")]
        self.assertEqual(merge_spans(column_spans, global_spans),
                         [(2, 4, "#ffffff", "#cc0000")])


class ColumnHighlightModelTests(unittest.TestCase):
    def test_rules_apply_only_to_named_column(self):
        model = LogTableModel(
            Reader("ERROR | token in message"),
            View(),
            TwoColumnizer(),
            HighlightEngine([HighlightRule("token", False, False, "#000000", "#ffff00", False)]),
            {},
            initial_rows=1,
        )
        model.set_column_highlights({
            "Level": [{"pattern": "ERROR", "fg": "#ffffff", "bg": "#cc0000"}],
        })

        level = model.data(model.index(0, GUTTER), SPANS_ROLE)
        message = model.data(model.index(0, GUTTER + 1), SPANS_ROLE)

        self.assertEqual(level, [(0, 5, "#ffffff", "#cc0000")])
        self.assertEqual(message, [(0, 5, "#000000", "#ffff00")])

    def test_settings_roundtrip_by_columnizer_and_column(self):
        with tempfile.TemporaryDirectory() as folder:
            settings = Settings(Path(folder))
            rules = [{"pattern": "ERROR", "fg": "#ffffff", "bg": "#cc0000"}]
            settings.set_column_highlight_rules("Two fields", "Level", rules)
            restored = Settings(Path(folder))

            self.assertEqual(restored.column_highlight_rules("Two fields", "Level"), sanitize_rules(rules))
            self.assertEqual(restored.column_highlight_rules("Two fields", "Message"), [])


class ColumnHighlightDialogTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication(["logscope-test", "-platform", "offscreen"])

    @classmethod
    def tearDownClass(cls):
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        cls.app.processEvents()

    def test_dialog_returns_editable_regex_rules(self):
        dialog = ColumnHighlightDialog(
            "Two fields",
            "Level",
            [{"pattern": "ERROR", "case_sensitive": True,
              "fg": "#ffffff", "bg": "#cc0000", "enabled": True}],
        )
        pattern = dialog.table.cellWidget(0, 1)
        self.assertIsInstance(pattern, QLineEdit)
        pattern.setText("WARN|ERROR")
        dialog._add_rule()
        dialog.table.cellWidget(1, 1).setText("FATAL")

        rules = dialog.rules()

        self.assertEqual([rule["pattern"] for rule in rules], ["WARN|ERROR", "FATAL"])
        self.assertTrue(rules[0]["case_sensitive"])
        dialog.close()
        dialog.deleteLater()

    def test_general_highlight_dialog_preserves_enabled_state(self):
        rule = HighlightRule("ERROR", enabled=False)
        dialog = HighlightDialog({"Default": [rule]}, "Default")

        self.assertEqual(dialog.table.item(0, C_ON).checkState(), Qt.CheckState.Unchecked)
        dialog.table.item(0, C_ON).setCheckState(Qt.CheckState.Checked)
        edited = dialog.rules()[0]

        self.assertTrue(edited.enabled)
        dialog.close()
        dialog.deleteLater()


if __name__ == "__main__":
    unittest.main()
