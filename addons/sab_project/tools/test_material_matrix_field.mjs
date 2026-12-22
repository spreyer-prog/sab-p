// Exercise the actual widget's dispatch logic without claiming an Odoo GUI test.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import test from "node:test";

const source = readFileSync(new URL("../static/src/js/material_matrix_field.js", import.meta.url), "utf8")
    .replace(/^import .*;$/gm, "").replace(/^export /gm, "");
const scope = {
    Component: class {}, markup: x => x, standardFieldProps: {}, _t: x => x,
    registry: { category: () => ({ add: () => {} }) },
};
vm.runInNewContext(source + "\nthis.parse = parseMatrixLink; this.Widget = SabMaterialMatrixField;", scope);

function event(href) {
    return { prevented: false, stopped: false,
        target: { closest: () => href === null ? null : { getAttribute: () => href } },
        preventDefault() { this.prevented = true; }, stopPropagation() { this.stopped = true; } };
}
function fixture(dirty = false) {
    const calls = [];
    const record = { resId: 7, resModel: "sale.order", data: {}, isDirty: async () => dirty };
    record.model = { root: record, load: async () => calls.push("reload") };
    const widget = new scope.Widget();
    Object.assign(widget, { props: { record }, pending: false,
        orm: { call: async (...args) => { calls.push(args); return { target: "new" }; } },
        action: { doAction: async (action, opts) => { calls.push(action); await opts.onClose(); } },
        notification: { add: () => calls.push("warning") } });
    return { widget, record, calls };
}

test("strict typed selectors", () => {
    for (const [href, ok] of [
        ["#sab-matrix/technical/3/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-add/3/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-add/0/odoo:11:pcs:0", false],
        ["#sab-matrix/technical-all/0/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-all/3/odoo:11:pcs:0", false],
        ["#sab-matrix/technical-replace/3/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-replace/0/odoo:11:pcs:0", false],
        ["#sab-matrix/technical-replace/3/sab:11:pcs:0", false],
        ["#sab-matrix/technical-remove/3/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-remove/0/odoo:11:pcs:0", false],
        ["#sab-matrix/technical-remove/3/sab:11:pcs:0", false],
        ["#sab-matrix/technical-replace-all/0/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-replace-all/3/odoo:11:pcs:0", false],
        ["#sab-matrix/technical-replace-all/0/sab:11:pcs:0", false],
        ["#sab-matrix/technical-remove-all/0/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-remove-all/3/odoo:11:pcs:0", false],
        ["#sab-matrix/technical-remove-all/0/sab:11:pcs:0", false],
        ["#sab-matrix/technical-quantity/3/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-quantity/0/odoo:11:pcs:0", false],
        ["#sab-matrix/technical-quantity/3/sab:11:pcs:0", false],
        ["#sab-matrix/technical-quantity-all/0/odoo:11:pcs:0", true],
        ["#sab-matrix/technical-quantity-all/3/odoo:11:pcs:0", false],
        ["#sab-matrix/technical-quantity-all/0/sab:11:pcs:0", false],
        ["#sab-matrix/purchase/0/sab:11:m:1", true],
        ["#sab-matrix/supplier/0/odoo:1:kg:0", true],
        ["#sab-matrix/technical/0/odoo:1:kg:0", false],
        ["#sab-matrix/purchase/3/odoo:1:kg:0", false],
        ["#sab-matrix/purchase-details/0/odoo:1:kg:0", true],
        ["#sab-matrix/purchase-details/3/odoo:1:kg:0", false],
        ["#sab-matrix/purchase-cabinet/3/odoo:1:kg:0", true],
        ["#sab-matrix/purchase-cabinet/0/odoo:1:kg:0", false],
        ["javascript:alert(1)", false],
        ["#sab-matrix/technical/9007199254740992/odoo:1:kg:0", false],
        ["#sab-matrix/technical/1/odoo:1:x:0", false],
    ]) assert.equal(Boolean(scope.parse(href)), ok, href);
});

test("exact record and cabinet passed to native action; reload on close", async () => {
    const { widget, calls } = fixture();
    const click = event("#sab-matrix/technical/3/odoo:11:pcs:0");
    await widget.onClick(click);
    assert.equal(JSON.stringify(calls), JSON.stringify([
        ["sale.order", "action_sab_matrix_cell", [[7], "technical", 3, "odoo:11:pcs:0"]],
        { target: "new" }, "reload"]));
    assert.ok(click.prevented && click.stopped);
    assert.equal(widget.pending, false);
});

test("unsaved parent changes and pending actions are not overwritten", async () => {
    const { widget, calls } = fixture(true);
    await widget.onClick(event("#sab-matrix/technical/3/odoo:11:pcs:0"));
    assert.deepEqual(calls, ["warning"]);
    widget.pending = true;
    await widget.onClick(event("#sab-matrix/technical/3/odoo:11:pcs:0"));
    assert.deepEqual(calls, ["warning"]);
});

test("unknown links and ordinary text do not call the server", async () => {
    const { widget, calls } = fixture();
    for (const href of [null, "#other", "#sab-matrix/purchase/9/odoo:11:pcs:0"]) {
        const click = event(href);
        await widget.onClick(click);
        assert.equal(click.prevented, false);
    }
    assert.deepEqual(calls, []);
});

test("zero cell opens a distinct add action with exact target cabinet", async () => {
    const { widget, calls } = fixture();
    await widget.onClick(event("#sab-matrix/technical-add/3/odoo:11:pcs:0"));
    assert.equal(JSON.stringify(calls[0]), JSON.stringify([
        "sale.order", "action_sab_matrix_cell", [[7], "technical-add", 3, "odoo:11:pcs:0"]]));
    assert.equal(calls[2], "reload");
});

test("technical bulk action uses exact order and no implicit cabinet", async () => {
    const { widget, calls } = fixture();
    await widget.onClick(event("#sab-matrix/technical-all/0/odoo:11:pcs:0"));
    assert.equal(JSON.stringify(calls[0]), JSON.stringify([
        "sale.order", "action_sab_matrix_cell", [[7], "technical-all", 0, "odoo:11:pcs:0"]]));
    assert.equal(calls[2], "reload");
});

test("direct replacement sends one cabinet, reloads matrix and excludes purchasing form", async () => {
    const { widget, record, calls } = fixture();
    const href = "#sab-matrix/technical-replace/3/odoo:11:pcs:0";
    await widget.onClick(event(href));
    assert.equal(JSON.stringify(calls[0]), JSON.stringify([
        "sale.order", "action_sab_matrix_cell", [[7], "technical-replace", 3, "odoo:11:pcs:0"]]));
    assert.equal(calls[2], "reload");
    record.resModel = "sab.project.bom";
    await widget.onClick(event(href));
    assert.equal(calls.length, 3);
});

test("direct removal sends one cabinet, reloads matrix and excludes purchasing form", async () => {
    const { widget, record, calls } = fixture();
    const href = "#sab-matrix/technical-remove/3/odoo:11:pcs:0";
    await widget.onClick(event(href));
    assert.equal(JSON.stringify(calls[0]), JSON.stringify([
        "sale.order", "action_sab_matrix_cell", [[7], "technical-remove", 3, "odoo:11:pcs:0"]]));
    assert.equal(calls[2], "reload");
    record.resModel = "sab.project.bom";
    await widget.onClick(event(href));
    assert.equal(calls.length, 3);
});

test("direct all actions use explicit full scope and exclude the purchasing form", async () => {
    for (const kind of ["technical-replace-all", "technical-remove-all", "technical-quantity-all"]) {
        const { widget, record, calls } = fixture();
        const href = "#sab-matrix/" + kind + "/0/odoo:11:pcs:0";
        await widget.onClick(event(href));
        assert.equal(JSON.stringify(calls[0]), JSON.stringify([
            "sale.order", "action_sab_matrix_cell", [[7], kind, 0, "odoo:11:pcs:0"]]));
        assert.equal(calls[2], "reload");
        record.resModel = "sab.project.bom";
        await widget.onClick(event(href));
        assert.equal(calls.length, 3);
    }
});

test("direct quantity sends one cabinet and excludes purchasing form", async () => {
    const { widget, record, calls } = fixture();
    const href = "#sab-matrix/technical-quantity/3/odoo:11:pcs:0";
    await widget.onClick(event(href));
    assert.equal(JSON.stringify(calls[0]), JSON.stringify([
        "sale.order", "action_sab_matrix_cell", [[7], "technical-quantity", 3, "odoo:11:pcs:0"]]));
    assert.equal(calls[2], "reload");
    record.resModel = "sab.project.bom";
    await widget.onClick(event(href));
    assert.equal(calls.length, 3);
});

test("purchasing cabinet cell sends only the selected cabinet", async () => {
    const { widget, calls } = fixture();
    await widget.onClick(event("#sab-matrix/purchase-cabinet/3/odoo:11:pcs:0"));
    assert.equal(JSON.stringify(calls[0]), JSON.stringify([
        "sale.order", "action_sab_matrix_cell", [[7], "purchase-cabinet", 3, "odoo:11:pcs:0"]]));
    assert.equal(calls[2], "reload");
});

test("handover uses only the explicitly selected cabinet and order", async () => {
    const { widget, calls } = fixture();
    await widget.onClick(event("#sab-matrix/handover/3"));
    assert.equal(JSON.stringify(calls[0]), JSON.stringify([
        "sale.order", "action_sab_matrix_handover", [[7], 3]]));
    assert.equal(calls[2], "reload");
});

test("handover ignores invalid ids, other models and dirty forms", async () => {
    const { widget, record, calls } = fixture();
    for (const href of ["#sab-matrix/handover/0", "#sab-matrix/handover/03",
        "#sab-matrix/handover/9007199254740992", "#sab-matrix/handover/3/x"]) {
        await widget.onClick(event(href));
    }
    record.resModel = "sab.project.bom";
    await widget.onClick(event("#sab-matrix/handover/3"));
    assert.deepEqual(calls, []);
    const dirty = fixture(true);
    await dirty.widget.onClick(event("#sab-matrix/handover/3"));
    assert.deepEqual(dirty.calls, ["warning"]);
});
