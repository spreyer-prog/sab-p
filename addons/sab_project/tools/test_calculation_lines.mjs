/** Real renderer methods with framework stubs; not a live Odoo browser test. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../static/src/js/calculation_lines.js", import.meta.url), "utf8")
    .replace(/^import .*;\n/gm, "");
const framework = `
export const registrations = new Map();
const Component = class {}, Dialog = class {}, standardFieldProps = {};
const useState = values => values;
const makeContext = contexts => Object.assign({}, ...contexts);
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
const X2ManyField = class {
    static components = { ListRenderer, Other: "preserved" };
    onAdd() { return "native"; }
};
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
        field("sab_free_position", { hidden: true, widget: "sab_free_editor" }),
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

test("quantity focus skips the product column and respects row changes and locks", () => {
    for (const showProduct of [false, true]) {
        const renderer = quote(false, showProduct);
        const record = renderer.editedRecord = row("item", { id: "virtual_1" });
        const calls = [];
        renderer.focusCell = column => calls.push(column.name);
        renderer.focusQuantity(record);
        renderer.focusQuantity(row("item", { id: "virtual_2" }));
        const quantity = renderer.columns.find(c => c.name === "quantity");
        quantity.invisible = true;
        renderer.focusQuantity(record);
        quantity.invisible = false;
        quantity.readonly = true;
        renderer.focusQuantity(record);
        assert.deepEqual(calls, ["quantity"]);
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

test("free positions use one wide cell even with optional quotation text", () => {
    const free = row("item");
    free.data.sab_free_position = true;
    for (const showText of [false, true]) {
        const renderer = quote(showText);
        const cells = renderer.getColumns(free);
        assert.equal(cells.length, renderer.columns.length);
        assert.equal(cells[2].widget, "sab_free_editor");
        assert.ok(!cells.some(c => c.name === "description" && !c.invisible));
        renderer.env = { canEditSabFree: () => false };
        assert.ok(renderer.isCellReadonly(field("quantity"), free));
        assert.ok(renderer.isCellReadonly(field("is_ntg"), free));
    }
});

const inputs = { description: "  Einbau  ", quantity: "1,5", sab_free_ek: "11,2356",
    sab_free_minutes: "3.25", sab_free_space: "0", sab_free_mode: "H2" };
test("honour the chosen single factor, comma decimals and production data", () => {
    assert.deepEqual(ui.freePositionValues(inputs, { H2: 1.18 }), {
        description: "Einbau", quantity: 1.5, sab_free_ek: 11.2356,
        sab_free_minutes: 3.25, sab_free_space: 0, sab_free_mode: "H2",
    });
    for (const invalid of [{ description: " " }, { quantity: "0" }, { sab_free_ek: "" },
        { sab_free_ek: "0.12345" }, { sab_free_mode: "H1" }, { sab_free_minutes: "-4" },
        { sab_free_space: "NaN" }]) {
        assert.throws(() => ui.freePositionValues({ ...inputs, ...invalid }, { H2: 1.18 }));
    }
    const dialog = new ui.SabFreePositionDialog();
    dialog.props = { initial: {}, factors: { H1: 1.25, H2: 1.18, H3: 0 } };
    dialog.setup();
    assert.equal(dialog.state.sab_free_mode, "standard");
    assert.ok(dialog.modes[2].label.includes("+18"));
    assert.ok(dialog.modes[3].disabled);
});

const freeChecks = async () => {
    const view = new ui.SabCalculationLinesField();
    const order = { state: "draft", sab_trade_factor_2: 1.18 };
    const record = { data: { sab_free_position: true }, update: async v => Object.assign(record.data, v) };
    const rows = [];
    let dialog;
    view.props = { record: { isInEdition: true, data: order } };
    view.activeActions = { write: true, edit: true };
    view.canCreate = true;
    view.list = {
        records: rows, leaveEditMode: async () => true,
        addNewRecord: async params => {
            assert.ok(params.context.default_sab_free_position);
            rows.push(record);
            return record;
        },
    };
    view.addDialog = (component, props, { onClose }) => { dialog = { ...props, onClose }; };
    const add = () => view.onAdd({ context: { default_sab_free_position: true } });
    assert.equal(view.onAdd({ context: { default_line_type: "item" } }), "native");
    await add();
    assert.equal(dialog.factors.H2, 1.18);
    dialog.onClose();
    assert.equal(rows.length, 0);
    await add();
    await dialog.apply(ui.freePositionValues(inputs, dialog.factors));
    dialog.onClose();
    assert.equal(record.data.sab_free_ek, 11.2356);
    await view.openFree(record);
    await dialog.apply({ sab_free_mode: "standard" });
    assert.equal(rows.length, 1);
    assert.equal(record.data.sab_free_mode, "standard");
    order.sab_offer_release_state = "released";
    await assert.rejects(dialog.apply({ quantity: 80 }));
    assert.equal(record.data.quantity, 1.5);
    order.sab_offer_release_state = "draft";
    order.sab_purchase_ntg_review = true;
    assert.ok(!view.canEditFree(record) && !view.canEditFree());
    order.sab_purchase_ntg_review = false;
    view.props.readonly = true;
    assert.ok(!view.canEditFree(record) && !view.canEditFree());
};
await freeChecks();
count++;
console.log("OK free dialog cancel, form-cache add, edit and release locks");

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
