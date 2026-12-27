"""Stage 9: what a designed combo, list or table holds (ADR-014).

A table is drawn as rows: the first is the header, its texts are the column titles, the
others are sample rows. A table drawn as columns (each child a column: title, then cells)
is read the same way. A list's first row is its template: every item is drawn like it;
the texts in it are the item's values, named by their `label:` role or by position. The
texts of every row are sample data for the mock backend.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import pairwise

from penpot2fx import ir
from penpot2fx.identifiers import camel_case
from penpot2fx.naming import Role


@dataclass(frozen=True, slots=True)
class _Text:
    node: ir.Node
    x: float  # absolute
    y: float

    @property
    def value(self) -> str:
        return self.node.text.plain.strip() if self.node.text else ""


@dataclass
class Rows:
    columns: list[ir.Column] = field(default_factory=list)
    template_id: str | None = None
    header_id: str | None = None
    row_ids: list[str] = field(default_factory=list)
    samples: list[tuple[str, ...]] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)  # Turkish, for the report
    loose_cells: bool = False  # cells drawn straight in the table, without row boards


def _texts(node: ir.Node, x0: float = 0.0, y0: float = 0.0) -> list[_Text]:
    """Visible texts under `node` with absolute positions (node at x0, y0)."""
    out: list[_Text] = []
    for child in node.children:
        if child.style.hidden:
            continue
        x, y = x0 + child.rect.x, y0 + child.rect.y
        if child.text is not None:
            out.append(_Text(child, x, y))
        out.extend(_texts(child, x, y))
    return out


def _rows(node: ir.Node) -> list[ir.Node]:
    visible = [c for c in node.children if not c.style.hidden]
    return [c for c in visible if c.text is not None or _texts(c)]


def _side_by_side(rows: list[ir.Node]) -> bool:
    """Children drawn left to right, overlapping vertically: a table drawn as columns."""
    if len(rows) < 2:
        return False
    ordered = sorted(rows, key=lambda r: r.rect.x)
    return all(
        b.rect.x >= a.rect.x + a.rect.width - 0.5
        and b.rect.y < a.rect.y + a.rect.height
        and a.rect.y < b.rect.y + b.rect.height
        for a, b in pairwise(ordered)
    )


def _loose_cells(rows: list[ir.Node]) -> bool:
    """Whether two texts right under the table stand side by side: a row without a board."""
    texts = sorted((r.rect for r in rows if r.text is not None), key=lambda r: (r.y, r.x))
    return any(
        b.y < a.y + a.height / 2 and (b.x >= a.x + a.width - 0.5 or a.x >= b.x + b.width - 0.5)
        for a, b in pairwise(texts)
    )


def _cell_texts(row: ir.Node) -> list[_Text]:
    if row.text is not None:
        return [_Text(row, row.rect.x, row.rect.y)]
    return sorted(_texts(row, row.rect.x, row.rect.y), key=lambda t: (t.x, t.y))


def _field_names(titles: list[str]) -> list[str]:
    names: list[str] = []
    for index, title in enumerate(titles):
        base = camel_case(title, fallback="") if title else ""
        if not base or not base[0].isalpha():
            base = f"column{index + 1}"
        name, n = base, 2
        while name in names:
            name, n = f"{base}{n}", n + 1
        names.append(name)
    return names


def table(node: ir.Node) -> Rows:
    out = Rows()
    rows = _rows(node)
    if _side_by_side(rows):
        return _table_by_columns(node, sorted(rows, key=lambda r: r.rect.x))
    out.loose_cells = _loose_cells(rows)
    rows.sort(key=lambda r: (r.rect.y, r.rect.x))
    if not rows:
        out.notes.append("tabloda başlık satırı yok; tek kolon üretildi")
        return out
    header, data = rows[0], rows[1:]
    heads = _cell_texts(header)
    titles = [t.value for t in heads]
    names = _field_names(titles)
    for index, (text, name) in enumerate(zip(heads, names, strict=True)):
        end = heads[index + 1].x if index + 1 < len(heads) else node.rect.width
        out.columns.append(ir.Column(name, text.value, text.node.id, max(1.0, end - text.x)))
    out.header_id = header.id
    out.row_ids = [r.id for r in data]
    for row in data:
        cells = [""] * len(heads)
        for text in _cell_texts(row):
            # the column whose title starts nearest to the cell
            index = min(range(len(heads)), key=lambda i: abs(heads[i].x - text.x))
            cells[index] = (cells[index] + " " + text.value).strip()
        out.samples.append(tuple(cells))
    if not data:
        out.notes.append("tabloda örnek satır yok; sahte backend örnek değer üretecek")
    return out


def _table_by_columns(node: ir.Node, columns: list[ir.Node]) -> Rows:
    out = Rows()
    cells_per_column = [
        sorted(_cell_texts(c), key=lambda t: (t.y, t.x)) if c.text is None else _cell_texts(c)
        for c in columns
    ]
    titles = [cells[0].value if cells else "" for cells in cells_per_column]
    names = _field_names(titles)
    for column, cells, name, title in zip(columns, cells_per_column, names, titles, strict=True):
        out.columns.append(
            ir.Column(name, title, cells[0].node.id if cells else column.id, column.rect.width)
        )
    depth = max((len(c) - 1 for c in cells_per_column), default=0)
    for row in range(depth):
        out.samples.append(
            tuple(c[row + 1].value if row + 1 < len(c) else "" for c in cells_per_column)
        )
    out.notes.append("kolonlar hâlinde çizilmiş tablo satırlara çevrildi")
    return out


def listing(node: ir.Node) -> Rows:
    out = Rows()
    rows = _rows(node)
    layout = node.layout
    if isinstance(layout, ir.FlexLayout) and layout.direction == "row":
        rows.sort(key=lambda r: (r.rect.x, r.rect.y))
    else:
        rows.sort(key=lambda r: (r.rect.y, r.rect.x))
    if not rows:
        return out
    template = rows[0]
    texts = sorted(_cell_texts(template), key=lambda t: (t.y, t.x))
    named = [t for t in texts if t.node.role is Role.LABEL and t.node.java_name]
    if len(texts) == 1 and not named:
        # plain strings: each row is one text
        out.samples = [(_cell_texts(r)[0].value,) for r in rows if _cell_texts(r)]
        if template.text is None:
            out.template_id = template.id
            out.columns = [ir.Column("", "", texts[0].node.id)]  # the item itself
        return out
    out.template_id = template.id
    if named:
        out.columns = [ir.Column(str(t.node.java_name), "", t.node.id) for t in named]
    else:
        out.columns = [ir.Column(f"text{i + 1}", "", t.node.id) for i, t in enumerate(texts)]
        out.notes.append(
            "liste satırındaki metinler sırayla text1, text2... adını aldı; "
            "'label:ad' ile adlandırın"
        )
    fields = [c.field for c in out.columns]
    for row in rows:
        row_texts = sorted(_cell_texts(row), key=lambda t: (t.y, t.x))
        if named:
            by_name = {
                str(t.node.java_name): t.value for t in row_texts if t.node.role is Role.LABEL
            }
            out.samples.append(tuple(by_name.get(f, "") for f in fields))
        else:
            values = [t.value for t in row_texts]
            out.samples.append(tuple((values + [""] * len(fields))[: len(fields)]))
    return out


def combo(node: ir.Node) -> Rows:
    """The combo's visible text (its current value) is one sample."""
    out = Rows()
    texts = [t for t in _cell_texts(node) if t.value]
    if node.text is None and texts:
        out.samples = [(texts[0].value,)]
    return out
