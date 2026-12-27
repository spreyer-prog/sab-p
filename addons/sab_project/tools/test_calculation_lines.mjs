/** Real renderer methods with framework stubs; not a live Odoo browser test. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../static/src/js/calculation_lines.js", import.meta.url), "utf8")
    .replace(/^import .*;\n/gm, "");
const framework = `
export const registrations = new Map();
const registry = { category(name) {
    if (name !== "fields") throw new Error("Unexpected registry");
    return { add(key, value) { registrations.set(key, value); } };
} };
export class ListRenderer {
    constructor(props = {}) { this.props = props; }
    getActiveColumns() { return this.allColumns.filter(col => !col.hidden); }
    getColumns() { return this.columns; }
    focusCell(column) { return this.columns.findIndex(col => col.name === column.name); }
    getRowClass() { return "existing-row"; }
    getCellClass() { return "existing-cell"; }
    isCellReadonly(column) { return !!column.readonly; }
    isRecordReadonly(record) { return !!record.readonly; }
    evalInvisible(value) { return !!value; }
}
const X2ManyField = class { static components = { ListRenderer, Other: "preserved" }; };
const x2ManyField = { component: X2ManyField, supportedTypes: ["one2many", "many2many"] };
`;
const ui = await import("data:text/javascript;base64," + Buffer.from(framework + source).toString("base64"));
const Renderer = ui.SabCalculationListRenderer;
const field = (name, values = {}) => ({ type: "field", name, ...values });
const row = (line_type, values = {}) => ({ data: { line_type }, ...values });
let count = 0;
function test(name, fn) { fn(); count++; console.log(`OK ${name}`); }

function quote(showText = false, showProduct = true) {
    const renderer = new Renderer();
    renderer.allColumns = [
        field("lv_position"), field("is_ntg"), field("calculation_item_id", { field: {} }),
        field("odoo_product_id", { hidden: !showProduct }), field("quantity"),
        field("description", { hidden: !showText }), field("recommended_net_price"),
        field("section_total"), field("cabinet_total"),
    ];
    renderer.columns = renderer.getActiveColumns();
    return renderer;
}

test("headings reuse article space with native text field, focus and totals", () => {
    for (const showText of [false, true]) {
        const renderer = quote(showText);
        const headers = renderer.columns;
        const article = headers.findIndex(col => col.name === "calculation_item_id");
        assert.ok(headers[article].field.listViewWidth[0] >= 360);
        for (const kind of ["cabinet", "section", "info"]) {
            renderer.editedRecord = row(kind);
            const cells = renderer.getColumns(renderer.editedRecord);
            assert.equal(cells.length, headers.length);
            assert.equal(cells.filter(c => c.name === "description").length, 1);
            assert.equal(cells[article].name, "description");
            if (kind === "cabinet") assert.equal(cells[article].attrs.placeholder, "Schaltschrankname");
            assert.equal(renderer.focusCell(cells[article]), article);
            assert.equal(renderer.columns, headers);
            if (kind !== "info") assert.equal(cells.at(-1).name, kind + "_total");
        }
        const cells = renderer.getColumns(row("item"));
        assert.equal(cells[article].name, "calculation_item_id");
        assert.equal(cells.some(c => c.name === "description"), showText);
        assert.equal(cells.at(-1).name, "recommended_net_price");
    }
});

test("direct product remains visible when the product selector is hidden in LV", () => {
    const renderer = quote(false, false);
    const product = row("item");
    Object.assign(product.data, { odoo_product_id: { id: 21 }, description: "Testprodukt" });
    assert.equal(renderer.getColumns(product)[2].name, "description");
    product.isInEdition = true;
    const editor = renderer.getColumns(product)[2];
    assert.equal(editor.name, "calculation_item_id");
    assert.equal(editor.attrs.placeholder, "Testprodukt");
    assert.equal(quote().getColumns(product)[3].name, "odoo_product_id");
});

test("cabinet exposes exactly its two inputs, including future optional columns", () => {
    const renderer = new Renderer();
    const columns = ["lv_position", "description", "quantity", "odoo_product_id", "calculation_item_id",
        "is_ntg", "schematic_reference", "note", "cabinet_total", "future_field"].map(name => field(name));
    assert.deepEqual(columns.filter(column => !renderer.isCellReadonly(column, row("cabinet")))
        .map(column => column.name), ["lv_position", "description"]);
    assert.ok(renderer.isCellReadonly(field("lv_position", { readonly: true }), row("cabinet")));
});

test("cabinet end never enables a data cell", () => {
    const renderer = new Renderer();
    for (const name of ["lv_position", "description", "quantity", "odoo_product_id", "sequence", "new_field"]) {
        assert.ok(renderer.isCellReadonly(field(name), row("cabinet_end")));
        assert.equal(renderer.getCellClass(field(name), row("cabinet_end")), "existing-cell");
    }
});

test("item, component and information rows keep ordinary field modifiers", () => {
    const renderer = new Renderer();
    for (const kind of ["item", "section", "section_end", "info"]) {
        assert.equal(renderer.isCellReadonly(field("quantity"), row(kind)), false);
        assert.equal(renderer.isCellReadonly(field("quantity", { readonly: true }), row(kind)), true);
    }
});

test("only visible editable data cells are gray, even before selecting a row", () => {
    const renderer = new Renderer();
    const inputClass = "existing-cell o_sab_calculation_input";
    for (const name of ["lv_position", "description"]) {
        assert.equal(renderer.getCellClass(field(name), row("cabinet")), inputClass);
    }
    assert.equal(renderer.getCellClass(field("quantity"), row("item")), inputClass);
    for (const column of [field("description", { invisible: true }), field("description", { readonly: true }),
        field("sequence", { widget: "handle" }),
        field("sab_position_choice", { widget: "sab_position_picker" }), { type: "button_group" }]) {
        assert.equal(renderer.getCellClass(column, row("cabinet")), "existing-cell");
    }
});

test("read-only order or record removes editing cues without changing values", () => {
    const cabinet = row("cabinet");
    const before = JSON.stringify(cabinet);
    assert.equal(new Renderer({ readonly: true }).getCellClass(field("description"), cabinet), "existing-cell");
    assert.equal(new Renderer().getCellClass(field("description"), row("cabinet", { readonly: true })), "existing-cell");
    assert.equal(JSON.stringify(cabinet), before);
});

test("row styles survive selected/read-only state and do not leak to other rows", () => {
    for (const readonly of [true, false]) {
        const renderer = new Renderer({ readonly });
        assert.equal(renderer.getRowClass(row("cabinet")), "existing-row o_sab_cabinet");
        assert.equal(renderer.getRowClass(row("cabinet_end")), "existing-row o_sab_cabinet_end");
        assert.equal(renderer.getRowClass(row("item")), "existing-row");
    }
});

test("widget substitutes only its own renderer and preserves x2many features", () => {
    const descriptor = ui.registrations.get("sab_calculation_lines");
    assert.equal(descriptor.component, ui.SabCalculationLinesField);
    assert.equal(descriptor.component.components.ListRenderer, Renderer);
    assert.equal(descriptor.component.components.Other, "preserved");
    assert.ok(descriptor.additionalClasses.includes("o_field_one2many"));
    assert.ok(descriptor.supportedTypes.includes("one2many"));
    assert.equal(new ui.ListRenderer().isCellReadonly(field("quantity"), row("cabinet")), false);
});

console.log(`${count} isolated calculation renderer checks passed; no live Odoo browser claimed.`);
