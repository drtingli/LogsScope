"""Clipboard payloads for copied log rows."""

from __future__ import annotations

import html
import os
from collections.abc import Iterable

from PySide6.QtCore import QMimeData
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QTableView


def rows_text(rows: Iterable[str], eol: str | None = None) -> str:
    """Return one platform-terminated line for every logical row."""
    separator = os.linesep if eol is None else eol
    return "".join(str(row).rstrip("\r\n") + separator for row in rows)


def _css_colour(value, fallback: str = "") -> str:
    color = value if isinstance(value, QColor) else QColor(value)
    return color.name().lower() if color.isValid() else fallback


def _font_css(font: QFont) -> str:
    family = font.family().replace("\\", "\\\\").replace("'", "\\'")
    size = font.pointSizeF()
    parts = [f"font-family:'{family}'"]
    if size > 0:
        parts.append(f"font-size:{size:g}pt")
    return ";".join(parts)


def _spanned_html(text: str, spans: list[tuple[int, int, str, str]]) -> str:
    parts: list[str] = []
    cursor = 0
    for start, end, fg, bg in spans:
        start, end = max(0, int(start)), min(len(text), int(end))
        if start < cursor or end <= start:
            continue
        parts.append(html.escape(text[cursor:start]))
        parts.append(
            f'<span style="color:{_css_colour(fg, "#000000")};'
            f'background-color:{_css_colour(bg, "#ffffff")}">'
            f"{html.escape(text[start:end])}</span>"
        )
        cursor = end
    parts.append(html.escape(text[cursor:]))
    return "".join(parts)


def rows_html(
    table: QTableView,
    styled_rows: list[tuple[str, str, str, str, list[tuple[int, int, str, str]]]],
    with_bookmarks: bool = False,
) -> str:
    """Render copied rows as an HTML fragment with the table's current font and row colours."""
    palette = table.palette()
    default_fg = _css_colour(palette.color(QPalette.ColorRole.Text))
    default_bg = _css_colour(palette.color(QPalette.ColorRole.Base))
    font_style = _font_css(table.font())
    rows = []
    for bookmark, text, fg, bg, spans in styled_rows:
        message_style = (
            f"{font_style};color:{_css_colour(fg, default_fg)};"
            f"background-color:{_css_colour(bg, default_bg)};"
            "white-space:pre;margin:0"
        )
        message = _spanned_html(text, spans)
        if with_bookmarks:
            bookmark_style = (
                f"{font_style};color:{default_fg};background-color:{default_bg};"
                "white-space:pre;text-align:center;vertical-align:top;padding-right:0.5em"
            )
            rows.append(
                f'<tr><td style="{bookmark_style}">{html.escape(bookmark)}</td>'
                f'<td style="{message_style}">{message}</td></tr>'
            )
        else:
            rows.append(f'<div style="{message_style}">{message}</div>')
    if with_bookmarks:
        return f'<table style="border-collapse:collapse;table-layout:auto">{"".join(rows)}</table>'
    return "".join(rows)


def make_mime_data(
    table: QTableView,
    styled_rows: list[tuple[str, str, str, str, list[tuple[int, int, str, str]]]],
    with_styles: bool,
    with_bookmarks: bool = False,
) -> QMimeData:
    """Build the multi-format clipboard payload for logical log rows."""
    data = QMimeData()
    if with_bookmarks:
        text_rows = (f"{bookmark}\t{text}" for bookmark, text, _fg, _bg, _spans in styled_rows)
    else:
        text_rows = (text for _bookmark, text, _fg, _bg, _spans in styled_rows)
    data.setText(rows_text(text_rows))
    if with_styles:
        data.setHtml(rows_html(table, styled_rows, with_bookmarks))
    return data
