/** Production controller callbacks with framework/services mocked; no browser test. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../static/src/js/supplier_assignment_form.js", import.meta.url), "utf8")
    .replace(/^import .*;\n/gm, "");
const framework = `
export const registrations = new Map();
const registry = { category(name) {
    if (name !== "views") throw new Error("Unexpected registry");
    return { add(key, value) { registrations.set(key, value); } };
} };
let current;
export class FormController {
    setup() { current = this; this.baseSetup = true; this.effects = []; this.unmounts = []; }
    async beforeExecuteActionButton(params) { this.delegated.push(params); return "base-result"; }
}
const formView = { Controller: FormController, Model: "odoo-model", Renderer: "odoo-renderer", props: "odoo-props" };
export class SelectCreateDialog {}
const _t = (text, ...values) => text.replace(/%s/g, () => values.shift());
const useEffect = (callback, dependencies) => current.effects.push({ callback, dependencies });
const onWillUnmount = callback => current.unmounts.push(callback);
const useService = name => {
    if (name !== "notification") throw new Error("Unexpected service " + name);
    return current.notifications;
};
const useOwnedDialogs = () => {
    const owner = current;
    const closers = [];
    onWillUnmount(() => closers.forEach(close => close()));
    return (...args) => {
        const close = owner.dialogs.add(...args);
        closers.push(close);
        return close;
    };
};
`;
const ui = await import("data:text/javascript;base64," + Buffer.from(framework + source).toString("base64"));
const Controller = ui.SabSupplierAssignmentFormController;
const wizardModel = "sab.supplier.assignment.wizard";
const lineModel = `${wizardModel}.line`;
let count = 0;
async function test(name, fn) { await fn(); count++; console.log(`OK ${name}`); }

function line(id = 101, data = {}) {
    return {
        resModel: lineModel, resId: id,
        data: { odoo_product_id: { id: id + 100, display_name: `Material ${id}` },
            unit: "m", supplier_id: false, existing_supplier_product_id: false,
            supplier_article_number: "Manual-SKU", purchase_price: 0, ...data },
        updates: [],
        async update(values, options) {
            assert.equal(options, undefined, "Selection must not request save");
            this.updates.push(values);
            Object.assign(this.data, values);
        },
    };
}

function controller({ state = "assign", lines = [line()], company = { id: 4, display_name: "Source company" },
    resId = 51, resModel = wizardModel, readonly = false, isInEdition = true } = {}) {
    const c = new Controller();
    const record = {
        resModel, resId, isNew: false, isInEdition,
        context: { lang: "de_DE", tz: "Europe/Berlin", allowed_company_ids: [4, 8] },
        data: { state, company_id: company, line_ids: { records: lines, count: lines.length } },
        async save() { throw new Error("Picker must not save the wizard"); },
    };
    const opened = [];
    const notifications = [];
    Object.assign(c, {
        model: { root: record }, props: { readonly }, delegated: [], readCalls: [],
        dialogs: { opened, add(type, props, options) {
            const dialog = { type, props, options, closed: false,
                close() { if (!this.closed) { this.closed = true; options.onClose(); } } };
            opened.push(dialog);
            return dialog.close.bind(dialog);
        } },
        notifications: { items: notifications, add(message, options) { notifications.push({ message, options }); } },
    });
    c.orm = { async searchRead(model, domain, fields, options) {
        c.readCalls.push({ model, domain, fields, options });
        assert.equal(model, "sab.supplier");
        return [{ id: domain[0][2], display_name: "Selected supplier" }];
    } };
    c.setup();
    c.mount = () => c.effects.forEach(effect => effect.callback());
    c.unmount = () => c.unmounts.forEach(callback => callback());
    return c;
}

function pendingRead(c) {
    let resolve;
    c.orm.searchRead = () => new Promise(done => { resolve = done; });
    return value => resolve(value);
}

await test("only the named form view substitutes the controller", () => {
    const view = ui.registrations.get("sab_supplier_assignment_form");
    assert.equal(view.Controller, Controller);
    assert.equal(view.Model, "odoo-model");
    assert.equal(view.Renderer, "odoo-renderer");
    assert.equal(view.props, "odoo-props");
    assert.equal(ui.registrations.size, 1);
});

await test("saved assign wizard opens a real supplier list on mount without typing or row activation", () => {
    const c = controller();
    assert.equal(c.baseSetup, true);
    assert.equal(c.model.root.isNew, false);
    c.mount();
    const dialog = c.dialogs.opened[0];
    assert.equal(dialog.type, ui.SelectCreateDialog);
    assert.equal(dialog.props.resModel, "sab.supplier");
    assert.equal(dialog.props.title, "Lieferant auswählen: Material 101");
    assert.equal(dialog.props.noCreate, true);
    assert.equal(dialog.props.multiSelect, false);
    assert.equal(c.readCalls.length, 0, "List loading belongs to the standard Odoo dialog");
    assert.equal(c.model.root.data.line_ids.records[0].updates.length, 0);
});

await test("confirm, done, unsaved, readonly and unrelated forms never open automatically", () => {
    for (const options of [{ state: "confirm" }, { state: "done" }, { resId: false }, { resId: 0 },
        { readonly: true }, { isInEdition: false }, { resModel: "sale.order" }, { company: false }]) {
        const c = controller(options);
        c.mount();
        assert.equal(c.dialogs.opened.length, 0, JSON.stringify(options));
    }
});

await test("confirm to assign and delayed line loading trigger the selector once", () => {
    const c = controller({ state: "confirm", lines: [] });
    c.mount();
    assert.equal(c.dialogs.opened.length, 0);
    c.model.root.data.state = "assign";
    c.mount();
    assert.equal(c.dialogs.opened.length, 0);
    c.model.root.data.line_ids.records.push(line());
    c.mount();
    c.mount();
    assert.equal(c.dialogs.opened.length, 1);
});

await test("set suppliers and existing supplier articles are skipped", () => {
    const c = controller({ lines: [
        line(1, { supplier_id: { id: 10, display_name: "Already selected" } }),
        line(2, { existing_supplier_product_id: [20, "Existing supplier article"] }),
        line(3), line(4),
    ] });
    c.mount();
    assert.equal(c.dialogs.opened[0].props.title, "Lieferant auswählen: Material 3");
});

await test("company object and legacy pair produce the same restricted active-contact domain", () => {
    for (const company of [{ id: 4, display_name: "Source" }, [4, "Source"]]) {
        const c = controller({ company });
        c.mount();
        assert.deepEqual(c.dialogs.opened[0].props.domain, [
            ["active", "=", true], ["partner_id", "!=", false], ["partner_id.active", "=", true],
            ["partner_id.company_id", "in", [false, 4]],
        ]);
        assert.deepEqual(c.dialogs.opened[0].props.context.allowed_company_ids, [4]);
        assert.equal(c.dialogs.opened[0].props.context.lang, "de_DE");
        assert.deepEqual(c.model.root.context.allowed_company_ids, [4, 8]);
    }
});

await test("selection changes only the intended line supplier, preserving explicit zero, SKU and identity", async () => {
    const first = line(1), other = line(2);
    const before = { ...first.data };
    const c = controller({ lines: [first, other] });
    c.mount();
    const dialog = c.dialogs.opened[0];
    // Reordering a page must not redirect the pending selection to another article.
    c.model.root.data.line_ids.records.reverse();
    await dialog.props.onSelected([7]);
    assert.deepEqual(first.data, { ...before, supplier_id: { id: 7, display_name: "Selected supplier" } });
    assert.deepEqual(first.updates, [{ supplier_id: { id: 7, display_name: "Selected supplier" } }]);
    assert.equal(other.updates.length, 0);
    assert.equal(c.readCalls.length, 1);
    assert.deepEqual(c.readCalls[0].fields, ["display_name"]);
    assert.deepEqual(c.readCalls[0].domain, [["id", "=", 7], ...dialog.props.domain]);
    assert.equal(c.delegated.length, 0);
});

await test("cancel leaves values untouched and does not reopen on rerender; manual button opens exactly once", async () => {
    const c = controller();
    const before = JSON.stringify(c.model.root.data);
    c.mount();
    c.dialogs.opened[0].close();
    c.mount();
    c.mount();
    assert.equal(c.dialogs.opened.length, 1);
    assert.equal(JSON.stringify(c.model.root.data), before);
    assert.equal(await c.beforeExecuteActionButton({ name: "action_start_assignment" }), false);
    assert.equal(c.dialogs.opened.length, 2);
    assert.equal(await c.beforeExecuteActionButton({ name: "action_start_assignment" }), false);
    assert.equal(c.dialogs.opened.length, 2);
    assert.equal(c.delegated.length, 0);
});

await test("next supplier uses unsaved row values and never saves incomplete supplier article numbers", async () => {
    const first = line(1, { supplier_article_number: "" }), second = line(2);
    const c = controller({ lines: [first, second] });
    c.mount();
    await c.dialogs.opened[0].props.onSelected([7]);
    c.dialogs.opened[0].close();
    c.mount();
    assert.equal(c.dialogs.opened.length, 1, "No forced next modal while entering SKU/price");
    await c.beforeExecuteActionButton({ name: "action_start_assignment" });
    assert.equal(c.dialogs.opened[1].props.title, "Lieferant auswählen: Material 2");
    assert.equal(first.data.supplier_article_number, "");
    await c.dialogs.opened[1].props.onSelected([8]);
    assert.equal(first.data.supplier_id.id, 7);
    assert.equal(second.data.supplier_id.id, 8);
});

await test("complete current page gives a pagination-aware notice without claiming all records are complete", async () => {
    const c = controller({ lines: [line(1, { supplier_id: [7, "Vendor"] })] });
    c.model.root.data.line_ids.count = 80;
    c.mount();
    assert.equal(c.dialogs.opened.length, 0);
    await c.beforeExecuteActionButton({ name: "action_start_assignment" });
    assert.equal(c.notifications.items.length, 1);
    assert.match(c.notifications.items[0].message, /dieser Tabellenseite/);
    assert.match(c.notifications.items[0].message, /nächsten Seite/);
    assert.equal(c.readCalls.length, 0);
    c.model.root.data.line_ids.records = [line(41)];
    c.mount();
    assert.equal(c.dialogs.opened.length, 0, "Page switch does not force another modal");
    await c.beforeExecuteActionButton({ name: "action_start_assignment" });
    assert.equal(c.dialogs.opened[0].props.title, "Lieferant auswählen: Material 41");
});

await test("confirmation, explicit apply and cancellation keep standard form action handling", async () => {
    const c = controller({ state: "confirm" });
    assert.equal(await c.beforeExecuteActionButton({ name: "action_start_assignment" }), "base-result");
    c.model.root.data.state = "assign";
    assert.equal(await c.beforeExecuteActionButton({ name: "action_apply" }), "base-result");
    assert.equal(await c.beforeExecuteActionButton({ special: "cancel" }), "base-result");
    assert.equal(c.delegated.length, 3);
    assert.equal(c.dialogs.opened.length, 0);
});

await test("invalid selection cardinality or IDs issue no read or update", async () => {
    const c = controller(); c.mount();
    for (const ids of [[], [7, 8], ["7"], [false], [0], [-1], [1.5]]) {
        await c.dialogs.opened[0].props.onSelected(ids);
    }
    assert.equal(c.readCalls.length, 0);
    assert.equal(c.model.root.data.line_ids.records[0].updates.length, 0);
});

await test("changed wizard or row identity and subsequently assigned alternatives reject a stale selection", async () => {
    const mutations = [
        c => { c.model.root.data.state = "done"; },
        c => { c.model.root.data.company_id = { id: 8 }; },
        c => { c.model.root.resId = 99; },
        c => { c.model.root.data.line_ids.records[0].resId = 99; },
        c => { c.model.root.data.line_ids.records[0].data.odoo_product_id = { id: 99 }; },
        c => { c.model.root.data.line_ids.records[0].data.unit = "kg"; },
        c => { c.model.root.data.line_ids.records[0].data.supplier_id = { id: 99 }; },
        c => { c.model.root.data.line_ids.records[0].data.existing_supplier_product_id = { id: 99 }; },
        c => { c.model.root.data.line_ids.records = []; },
        c => { c.model.root = { ...c.model.root }; },
    ];
    for (const change of mutations) {
        const target = line(); const c = controller({ lines: [target] }); c.mount();
        change(c);
        await c.dialogs.opened[0].props.onSelected([7]);
        assert.equal(c.readCalls.length, 0);
        assert.equal(target.updates.length, 0);
    }
});

await test("late asynchronous read after close, unmount or company/source change cannot update a row", async () => {
    for (const change of [
        c => c.dialogs.opened[0].close(),
        c => c.unmount(),
        c => { c.model.root.data.company_id = { id: 8 }; },
        c => { c.model.root.data.line_ids.records = []; },
        c => { c.model.root.data.line_ids.records[0].data.supplier_id = { id: 8 }; },
    ]) {
        const target = line(); const c = controller({ lines: [target] }); c.mount();
        const complete = pendingRead(c);
        const result = c.dialogs.opened[0].props.onSelected([7]);
        change(c);
        complete([{ id: 7, display_name: "Late supplier" }]);
        await result;
        assert.equal(target.updates.length, 0);
    }
});

await test("late response from cancelled dialog cannot affect its replacement", async () => {
    const target = line(); const c = controller({ lines: [target] }); c.mount();
    const complete = pendingRead(c);
    const result = c.dialogs.opened[0].props.onSelected([7]);
    c.dialogs.opened[0].close();
    await c.beforeExecuteActionButton({ name: "action_start_assignment" });
    complete([{ id: 7, display_name: "Cancelled selection" }]);
    await result;
    assert.equal(c.dialogs.opened.length, 2);
    assert.equal(c._supplierPickerOpen, true);
    assert.equal(target.updates.length, 0);
});

await test("archived, inaccessible or changed-company supplier is not applied from stale results", async () => {
    for (const suppliers of [[], [{ id: 8, display_name: "Different result" }]]) {
        const target = line(); const c = controller({ lines: [target] }); c.mount();
        c.orm.searchRead = async () => suppliers;
        await c.dialogs.opened[0].props.onSelected([7]);
        assert.equal(target.updates.length, 0);
        assert.equal(c.notifications.items[0].options.type, "warning");
    }
});

await test("ORM access failure propagates and makes no edit or privilege escalation", async () => {
    const target = line(); const c = controller({ lines: [target] }); c.mount();
    const accessError = new Error("Access denied by ordinary user ORM");
    c.orm.searchRead = async () => { throw accessError; };
    await assert.rejects(() => c.dialogs.opened[0].props.onSelected([7]), error => error === accessError);
    assert.equal(target.updates.length, 0);
});

await test("owned dialog closes on unmount and later callbacks remain inert", async () => {
    const c = controller(); c.mount();
    c.unmount();
    assert.equal(c.dialogs.opened[0].closed, true);
    c.mount();
    await c.dialogs.opened[0].props.onSelected([7]);
    assert.equal(c.dialogs.opened.length, 1);
    assert.equal(c.readCalls.length, 0);
    assert.equal(c.model.root.data.line_ids.records[0].updates.length, 0);
});

console.log(`${count} isolated supplier assignment frontend checks passed; no live Odoo browser claimed.`);
