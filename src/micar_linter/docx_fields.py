"""The numbered fields of Implementing Regulation (EU) 2024/2984 in a Word (.docx) draft.

A white paper drawn up on Tables 2, 3 or 4 and saved as .docx often keeps each field in a table row:
the number in the first cell, the template's name in the next, the answer in the last. Those cells keep
one answer apart from the next, so the point rules and the field-only template rules can read them, as
they read a numbered-field XHTML draft (ADR 0005). A Word draft that prints the numbers in paragraphs
rather than in table cells is read by the same line reader as a PDF (pdf_fields.py): the sections fill,
and the field-level checks stay off, because a paragraph does not keep one answer apart from the next.

The module is imported only from the DOCX branch of the loader, so the playground's JSON path does not
load python-docx, numbered_fields.py or lxml through it.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from micar_linter.document import parse_docx
from micar_linter.numbered_fields import (
    _FIELD_ID,
    NumberedField,
    _field_id,
    is_numbered_layout,
)
from micar_linter.pdf_fields import is_field_layout, read_pdf, table_regime
from micar_linter.whitepaper import WhitepaperType

DOCX_TABLE_FIELDS_NOTE = (
    "This Word draft uses the numbered fields of Implementing Regulation (EU) 2024/2984 in table cells, "
    "so its sections and the field-level checks were read from those cells."
)
DOCX_PRINTED_FIELDS_NOTE = (
    "This Word draft prints the field numbers of Implementing Regulation (EU) 2024/2984, so its sections "
    "were read from its numbered fields. The field-level checks stay off: the numbers are not in table "
    "cells that keep one answer apart from the next."
)


def _cell_text(cell) -> str:
    return "\n".join(paragraph.text.strip() for paragraph in cell.paragraphs if paragraph.text.strip())


def _iter_tables(doc) -> Iterator:
    from docx.oxml.ns import qn
    from docx.table import Table

    def walk(parent, container):
        for child in parent.iterchildren():
            if child.tag == qn("w:tbl"):
                table = Table(child, container)
                yield table
                seen: set[int] = set()
                for row in table.rows:
                    for cell in row.cells:
                        marker = id(cell._tc)
                        if marker in seen:
                            continue
                        seen.add(marker)
                        yield from walk(cell._tc, cell)

    yield from walk(doc.element.body, doc)


def _row_cells(row) -> list[str]:
    seen: set[int] = set()
    cells: list[str] = []
    for cell in row.cells:
        marker = id(cell._tc)
        if marker in seen:
            continue
        seen.add(marker)
        cells.append(_cell_text(cell))
    return cells


def _field_from_cells(cells: list[str]) -> NumberedField | None:
    filled = [cell for cell in cells if cell]
    if len(filled) < 2:
        if len(cells) >= 2 and cells[0]:
            filled = cells
        else:
            return None
    match = _FIELD_ID.match(filled[0].replace("\n", " "))
    if not match:
        return None
    rest = (match.group("rest") or "").strip()
    field_id = _field_id(match)
    if rest and len(filled) == 2:
        return NumberedField(field_id, rest, filled[1])
    if rest:
        return NumberedField(field_id, rest, filled[-1] if filled[-1] != filled[0] else "")
    if len(filled) == 2:
        return NumberedField(field_id, "", filled[1])
    return NumberedField(field_id, filled[1], filled[-1])


def extract_docx_table_fields(path: Path) -> list[NumberedField]:
    """The numbered fields a DOCX holds in table rows, in document order."""
    import docx

    doc = docx.Document(path)
    fields: list[NumberedField] = []
    seen: set[str] = set()
    for table in _iter_tables(doc):
        for row in table.rows:
            field = _field_from_cells(_row_cells(row))
            if field is None:
                continue
            fields.append(field)
            seen.add(field.field_id)
    return fields


def read_docx_fields(path: Path) -> tuple[list[NumberedField], bool, WhitepaperType | None]:
    """The numbered fields of a DOCX, whether they came from table cells, and the regime of the table.

    Table cells win where they give the numbered-field layout (three parts with content). Otherwise the
    lines of the draft are read as a PDF is read. The regime is that of the table whose names the fields
    carry, or None.
    """
    table_fields = extract_docx_table_fields(path)
    if is_numbered_layout(table_fields):
        return table_fields, True, table_regime(table_fields)
    parsed = parse_docx(path)
    printed = read_pdf(parsed.lines)
    return printed.fields, False, table_regime(printed.fields)


def printed_field_layout(fields: list[NumberedField], regime: WhitepaperType) -> bool:
    return is_field_layout(fields, regime)
