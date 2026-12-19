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
