"""Stage 9: tables, lists and combos filled from the design and the mock backend (ADR-014)."""

from __future__ import annotations

from pathlib import Path

import pytest

from penpot2fx import ir
from penpot2fx.analyzer import analyze
from penpot2fx.analyzer.core import Analysis
from penpot2fx.cli import main
from penpot2fx.config import parse_config
from penpot2fx.errors import ExitCode
from penpot2fx.javatypes import JavaType
from penpot2fx.reader import read_package
from penpot_factory import (
    BLUE,
    DATA_ALERTS,
    DATA_ORDERS,
    DATA_YAML,
    LIVE_YAML,
    DesignBuilder,
    build_data,
    text_content,
)
from test_java_build import _run, jdk  # noqa: F401
from test_layout import _generate_and_build

ORDER_YAML = (
    DATA_YAML
    + """\
types:
  Order: { customer: String, total: BigDecimal, status: String }
screens:
  Orders:
    collections:
      orders: { item: Order }
"""
)


def _analysis(builder: DesignBuilder, tmp_path: Path, yaml: str = DATA_YAML) -> Analysis:
    return analyze(read_package(builder.write_v1(tmp_path / "d.penpot")), parse_config(yaml))


def _field(analysis: Analysis, name: str, screen: str = "Orders") -> ir.FieldSpec:
    found = analysis.design.screen(screen)
    assert found is not None
    return next(f for f in found.fields if f.java_name == name)


def _collection(spec: ir.FieldSpec) -> ir.Collection:
    assert spec.collection is not None
    return spec.collection


def test_a_table_takes_its_columns_and_rows_from_the_design(tmp_path: Path) -> None:
    builder, ids = build_data()
    analysis = _analysis(builder, tmp_path)
    orders = _field(analysis, "orders")
    table = _collection(orders)
    assert [(c.field, c.title) for c in table.columns] == [
        ("musteri", "Müşteri"),
        ("tutar", "Tutar"),
        ("durum", "Durum"),
    ]
    assert [c.width for c in table.columns] == [160, 120, 108]  # to the next title, the edge
    assert table.samples == DATA_ORDERS
    assert table.header_id == ids["header"]
    assert table.row_ids == (ids["row0"], ids["row1"], ids["row2"])
    # no item type in p2fx.yaml: a row type of strings, filled by an implicit load
    assert orders.type == JavaType("OrdersRow", user=True)
    row_type = next(t for t in analysis.design.types if t.name == "OrdersRow")
    assert [f.name for f in row_type.fields] == ["musteri", "tutar", "durum"]
    assert table.source == "orders"
    screen = analysis.design.screen("Orders")
    assert screen is not None
    assert [(d.name, d.type.render()) for d in screen.load] == [
        ("orders", "List<OrdersRow>"),
        ("alerts", "List<AlertsRow>"),
        ("city", "List<String>"),
    ]


def test_a_list_draws_its_first_row_for_every_item(tmp_path: Path) -> None:
    builder, ids = build_data()
    alerts = _collection(_field(_analysis(builder, tmp_path), "alerts"))
    assert alerts.template_id == ids["card0"]
    assert [c.field for c in alerts.columns] == ["title", "detail"]  # label: names
    assert alerts.samples == DATA_ALERTS


def test_combos_have_fixed_or_loaded_items(tmp_path: Path) -> None:
    builder, _ = build_data()
    analysis = _analysis(builder, tmp_path)
    mode = _collection(_field(analysis, "mode"))
    assert (mode.fixed, mode.samples, mode.selected, mode.source) == (
        True,
        (("Otomatik",), ("Manuel",)),
        "Otomatik",  # the designed value is selected at first
        None,
    )
    city = _collection(_field(analysis, "city"))
    assert (city.fixed, city.samples, city.selected, city.source) == (
        False,
        (("Ankara",),),
        None,
        "city",
    )
    # a combo's selection is an input of the screen's actions
    screen = analysis.design.screen("Orders")
    assert screen is not None
    apply = next(a for a in screen.actions if a.java_name == "apply")
    assert [(d.name, d.type.render()) for d in apply.request] == [
        ("mode", "String"),
        ("city", "String"),
    ]


def test_a_yaml_item_type_takes_the_columns_in_order(tmp_path: Path) -> None:
    builder, _ = build_data()
    analysis = _analysis(builder, tmp_path, ORDER_YAML)
    orders = _field(analysis, "orders")
    assert orders.type == JavaType("Order", user=True)
    # the titles are not member names: matched by position
    assert [c.field for c in _collection(orders).columns] == ["customer", "total", "status"]
    assert not any(t.name == "OrdersRow" for t in analysis.design.types)


def test_an_explicit_load_names_the_source(tmp_path: Path) -> None:
    builder, _ = build_data()
    yaml = ORDER_YAML.replace(
        "      orders: { item: Order }",
        "      orders: { item: Order, source: rows }\n"
        "    load:\n"
        '      response: { rows: "List<Order>", total: BigDecimal }',
    )
    analysis = _analysis(builder, tmp_path, yaml)
    assert _collection(_field(analysis, "orders")).source == "rows"
    # the other lists are not in the user's load: reported, filled by the user's code
    unfilled = [d.message for d in analysis.diagnostics.items if d.code == "collection-unfilled"]
    assert len(unfilled) == 2
    wrong = yaml.replace("source: rows", "source: missing")
    errors = [
        d.message
        for d in _analysis(builder, tmp_path, wrong).diagnostics.items
        if d.code == "config-reference"
    ]
    assert errors == ["Orders.collections.orders.source: load cevabında 'missing' yok"]


def test_controls_inside_rows_are_drawn_not_bound(tmp_path: Path) -> None:
    builder, ids = build_data()
    page = builder.files[0].pages[0]
    builder.add(page, "frame", "button:remove", ids["card0"], x=620, y=26, w=24, h=24,
                fills=BLUE)  # fmt: skip
    analysis = _analysis(builder, tmp_path)
    assert [d.code for d in analysis.diagnostics.items if d.code == "row-control"] == [
        "row-control"
    ]
    screen = analysis.design.screen("Orders")
    assert screen is not None
    assert "remove" not in {a.java_name for a in screen.actions}


def test_a_table_drawn_as_columns_and_a_list_of_texts(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Shapes")
    page = b.page(f, "Screens")
    screen = b.add(page, "frame", "screen:Main", w=400, h=300)
    table = b.add(page, "frame", "table:people", screen, x=0, y=0, w=200, h=90)
    for index, values in enumerate((("Ad", "Ece", "Ali"), ("Yaş", "30", "41"))):
        column = b.add(page, "frame", "column", table, x=100 * index, y=0, w=100, h=90)
        for row, value in enumerate(values):
            b.add(page, "text", value, column, x=100 * index + 4, y=30 * row + 6, w=90, h=18,
                  content=text_content(value))  # fmt: skip
    names = b.add(page, "frame", "list:names", screen, x=220, y=0, w=150, h=90)
    for row, value in enumerate(("Kuzey", "Güney", "Doğu")):
        b.add(page, "text", value, names, x=224, y=30 * row + 6, w=140, h=18,
              content=text_content(value))  # fmt: skip
    analysis = _analysis(b, tmp_path, "project:\n  package: com.example.shapes\n")
    people = _collection(_field(analysis, "people", "Main"))
    assert [(c.field, c.title, c.width) for c in people.columns] == [
        ("ad", "Ad", 100),
        ("yas", "Yaş", 100),
    ]
    assert people.samples == (("Ece", "30"), ("Ali", "41"))
    plain = _field(analysis, "names", "Main")
    assert plain.type == JavaType("String")
    assert _collection(plain).samples == (("Kuzey",), ("Güney",), ("Doğu",))
    assert _collection(plain).template_id is None


@pytest.fixture
def generated(tmp_path: Path) -> Path:
    builder, _ = build_data()
    design = builder.write_v1(tmp_path / "data.penpot")
    out = tmp_path / "data"
    out.mkdir()
    (out / "p2fx.yaml").write_text(ORDER_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    return out


def test_generated_code_fills_and_draws_the_rows(generated: Path) -> None:
    resources = generated / "frontend/src/main/generated-resources/com/example/data/frontend"
    fxml = (resources / "orders/OrdersView.fxml").read_text(encoding="utf-8")
    assert '<TableColumn fx:id="ordersCustomerColumn" text="%orders.orders.customer.title"' in fxml
    row = (resources / "orders/OrdersAlertsRow.fxml").read_text(encoding="utf-8")
    assert '<Label fx:id="title"' in row
    assert '<Label fx:id="detail"' in row
    messages = (resources / "messages.properties").read_text(encoding="utf-8")
    assert "orders.orders.customer.title=Müşteri" in messages  # UTF-8 (SPEC 4.3)
    frontend = generated / "frontend/src/main/generated/com/example/data/frontend/orders"
    view = (frontend / "OrdersViewBase.java").read_text(encoding="utf-8")
    assert "protected TableColumn<Order, Object> ordersCustomerColumn;" in view
    assert "ordersTotalColumn.setCellValueFactory(ViewSupport.cell(row -> row.getTotal()));" in view
    assert 'ViewSupport.setText(row.get("detail"), item.getDetail());' in view
    assert "mode.valueProperty().bindBidirectional(viewModel.modeSelectionProperty());" in view
    vm = (frontend / "OrdersViewModelBase.java").read_text(encoding="utf-8")
    assert 'FXCollections.observableArrayList("Otomatik", "Manuel");' in vm
    assert "orders.setAll(rows(data.getOrders()));" in vm
    assert "javafx.scene" not in vm
    mock = (
        generated / "mock-backend/src/main/generated/com/example/data/mock/MockOrdersApi.java"
    ).read_text(encoding="utf-8")
    # the design's rows, typed: '€1,250.50' -> 1250.50
    assert (
        'new Order("Ay\\u015fe Y\\u0131lmaz", new BigDecimal("1250.50"), "A\\u00e7\\u0131k")'
        in (mock)
    )
    assert 'new AlertsRow("Stok uyar\\u0131s\\u0131", "Vana 3 d\\u00fc\\u015f\\u00fck")' in mock
    assert main(["diff", str(generated.parent / "data.penpot"), "--out", str(generated)]) == 0


# the default 400 ms can pass before a busy machine looks at the loading state
SLOW_MOCK = "-Dapp.mock.delay=2000"


@pytest.mark.java
@pytest.mark.slow
def test_the_mock_fills_the_table_and_the_list(tmp_path: Path, jdk: Path) -> None:  # noqa: F811
    builder, _ = build_data()
    design = builder.write_v1(tmp_path / "data.penpot")
    classpath = _generate_and_build(
        jdk, design, tmp_path / "data", DATA_YAML, extra=("DataCheck.java",)
    )
    out = _run(jdk, classpath, "DataCheck", str(tmp_path / "data.png"), props=(SLOW_MOCK,))
    lines = [line for line in out.splitlines() if line.split(" ")[0].isupper()]
    assert lines == [
        "LOADING true",  # the mock answers after a delay
        "TABLE 3 | Müşteri | Tutar | Durum",
        "ROW Ayşe Yılmaz | €1,250.50 | Açık",
        "ROW Mehmet Demir | €980 | Kapalı",
        "ROW Can Öz | €12,400 | Açık",
        "LIST 2 | 0:Satış uyarısı,Hedefin %75'i / 1:Stok uyarısı,Vana 3 düşük",
        "COMBO mode Otomatik|Manuel = Otomatik",
        "COMBO city Ankara = null",
        "REQUEST Manuel Ankara",
        "SELECTED 1",
    ]


def test_loading_empty_and_failed_states_are_generated(generated: Path) -> None:
    frontend = generated / "frontend/src/main/generated/com/example/data/frontend/orders"
    vm = (frontend / "OrdersViewModelBase.java").read_text(encoding="utf-8")
    assert "public final ReadOnlyStringProperty loadErrorProperty()" in vm
    assert "public final void reload()" in vm
    view = (frontend / "OrdersViewBase.java").read_text(encoding="utf-8")
    assert (
        "ViewSupport.placeholder(orders, viewModel.loadRunningProperty(), "
        "viewModel.loadErrorProperty(), resources);"
    ) in view
    resources = generated / "frontend/src/main/generated-resources/com/example/data/frontend"
    messages = (resources / "messages.properties").read_text(encoding="utf-8")
    assert "rows.empty=Kayıt yok" in messages
    assert "#orders .p2fx-placeholder" in (resources / "orders/orders.css").read_text("utf-8")
    mock = (
        generated / "mock-backend/src/main/generated/com/example/data/mock/MockOrdersApi.java"
    ).read_text(encoding="utf-8")
    assert 'MockSupport.rows("Orders", "load", Arrays.asList(' in mock


@pytest.mark.java
@pytest.mark.slow
def test_every_state_shows_without_a_backend(tmp_path: Path, jdk: Path) -> None:  # noqa: F811
    builder, _ = build_data()
    design = builder.write_v1(tmp_path / "data.penpot")
    classpath = _generate_and_build(
        jdk, design, tmp_path / "data", DATA_YAML, extra=("DataCheck.java",)
    )

    def run(prop: str) -> list[str]:
        out = _run(
            jdk, classpath, "DataCheck", str(tmp_path / "s.png"), "states", props=(prop, SLOW_MOCK)
        )
        return [line for line in out.splitlines() if line.split(" ")[0].isupper()]

    loading = [
        "PLACEHOLDER orders Yükleniyor… [loading] shown=true",
        "PLACEHOLDER alerts Yükleniyor… [loading] shown=true",
    ]
    assert run("-Dapp.mock.empty=load") == [
        *loading,
        "PLACEHOLDER orders Kayıt yok [] shown=true",
        "PLACEHOLDER alerts Kayıt yok [] shown=true",
        "ERROR ",
        "RELOADED 3 2 error=true",
    ]
    failure = "Mock failure: Orders.load (-Dapp.mock.fail)"
    assert run("-Dapp.mock.fail=load") == [
        *loading,
        f"PLACEHOLDER orders Yüklenemedi: {failure} [failed] shown=true",
        f"PLACEHOLDER alerts Yüklenemedi: {failure} [failed] shown=true",
        f"ERROR {failure}",
        "RELOADED 3 2 error=true",  # reload() after the failure
    ]


def test_a_live_list_takes_row_changes_from_the_backend(tmp_path: Path) -> None:
    builder, _ = build_data()
    design = builder.write_v1(tmp_path / "data.penpot")
    out = tmp_path / "live"
    out.mkdir()
    (out / "p2fx.yaml").write_text(LIVE_YAML, encoding="utf-8")
    assert main(["generate", str(design), "--out", str(out)]) == ExitCode.OK
    contract = out / "contract/src/main/generated/com/example/data/contract"
    listener = (contract / "orders/OrdersListener.java").read_text(encoding="utf-8")
    assert "default void onAlerts(ListChange<AlertsRow> change) {" in listener
    assert (contract / "ListChange.java").is_file()
    frontend = out / "frontend/src/main/generated/com/example/data/frontend"
    assert "import javafx.scene" not in (frontend / "ListFeed.java").read_text(encoding="utf-8")
    vm = (frontend / "orders/OrdersViewModelBase.java").read_text(encoding="utf-8")
    assert "this.alertsFeed = new ListFeed<>(ui, scheduler, 10, alerts);" in vm
    assert "alertsFeed.offer(change);" in vm
    assert "alertsFeed.clear();" in vm  # changes not applied yet are dropped on leaving
    mock = (
        out / "mock-backend/src/main/generated/com/example/data/mock/MockOrdersApi.java"
    ).read_text(encoding="utf-8")
    assert "listener.onAlerts(ListChange.set(index, row));" in mock
    assert "ListChange.replaceAll" not in mock  # the load brings the first rows
    report = (out / "p2fx-report.md").read_text(encoding="utf-8")
    assert "`onAlerts(ListChange<AlertsRow>)` (satırlar, sırayla, en fazla 10 Hz)" in report


@pytest.mark.java
@pytest.mark.slow
def test_live_rows_change_in_the_application(tmp_path: Path, jdk: Path) -> None:  # noqa: F811
    builder, _ = build_data()
    design = builder.write_v1(tmp_path / "data.penpot")
    classpath = _generate_and_build(
        jdk, design, tmp_path / "data", LIVE_YAML, extra=("DataCheck.java",)
    )
    out = _run(jdk, classpath, "DataCheck", str(tmp_path / "s.png"), "live")
    assert [line for line in out.splitlines() if line.split(" ")[0].isupper()] == [
        "LIVE changed=true rate=true size=2",
        # replaceAll, 1000 adds, remove, set, insert, an index past the end: in order
        "FEED 1002 [B, x, r0] r999 handovers=true",
    ]


def test_table_cells_without_row_boards_are_reported(tmp_path: Path) -> None:
    b = DesignBuilder()
    f = b.file("Loose")
    page = b.page(f, "Screens")
    screen = b.add(page, "frame", "screen:Main", w=400, h=300)
    loose = b.add(page, "frame", "table:loose", screen, x=0, y=0, w=200, h=90)
    b.add(page, "text", "Title", loose, x=4, y=0, w=190, h=18, content=text_content("Title"))
    rowed = b.add(page, "frame", "table:rowed", screen, x=0, y=100, w=200, h=90)
    for row, values in enumerate((("Ad", "Yaş"), ("Ece", "30"))):
        board = b.add(page, "frame", "row", rowed, x=0, y=100 + 30 * row, w=200, h=30)
        for col, value in enumerate(values):
            b.add(page, "text", value, loose, x=100 * col + 4, y=30 * row + 26, w=90, h=18,
                  content=text_content(value))  # fmt: skip
            b.add(page, "text", value, board, x=100 * col + 4, y=106 + 30 * row, w=90, h=18,
                  content=text_content(value))  # fmt: skip
    analysis = _analysis(b, tmp_path, "project:\n  package: com.example.loose\n")
    found = [d for d in analysis.diagnostics if d.code == "cells-without-row"]
    assert len(found) == 1
    assert "table:loose" in found[0].message
