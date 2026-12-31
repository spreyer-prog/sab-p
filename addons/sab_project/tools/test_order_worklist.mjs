// Native SearchModel contract exercised with synthetic search items; no Odoo runtime.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../static/src/js/order_worklist.js", import.meta.url), "utf8")
    .replace(/^import .*;$/gm, "").replace(/^export /gm, "");
const scope = {
    Component: class {}, ListController: class { static components = {}; },
    listView: {}, registry: { category: () => ({ add() {} }) }, _t: value => value,
};
vm.runInNewContext(source + "\nthis.Select = selectOrderStatus; this.Worklist = SabProcurementWorklist;", scope);
const names = ["active_work", "drafts", "prepared", "pending", "failed", "open_orders",
    "not_delivered", "partial", "quantity_issue", "completed", "cancelled", "late", "missing", "group_supplier"];

function fixture(active) {
    const items = names.map((name, id) => ({ name, id, description: name,
        type: name === "group_supplier" ? "groupBy" : "filter", isActive: active.includes(name) }));
    const calls = [];
    return { items, calls,
        getSearchItems: predicate => items.filter(predicate).map(item => ({ ...item })),
        toggleSearchItem(id) { calls.push(id); items[id].isActive = !items[id].isActive; },
    };
}
const activeNames = model => model.items.filter(item => item.isActive).map(item => item.name).sort();

test("status shortcuts remove the default active filter before completed orders; preserve other filters", () => {
    const model = fixture(["active_work", "late"]);
    scope.Select(model, "completed");
    assert.deepEqual(activeNames(model), ["completed", "late"]);
});
test("all removes only status filters and preserves stock warnings and grouping", () => {
    const model = fixture(["active_work", "partial", "missing", "group_supplier"]);
    scope.Select(model, "all");
    assert.deepEqual(activeNames(model), ["group_supplier", "missing"]);
});
test("reselect is idempotent and an unknown target changes nothing", () => {
    const model = fixture(["drafts", "late"]);
    scope.Select(model, "drafts");
    scope.Select(model, "invalid");
    assert.deepEqual(model.calls, []);
    assert.deepEqual(activeNames(model), ["drafts", "late"]);
});
test("not delivered replaces a conflicting completed filter", () => {
    const model = fixture(["completed"]);
    scope.Select(model, "not_delivered");
    assert.deepEqual(activeNames(model), ["not_delivered"]);
});
test("native search tab state changes without touching the upper material queue", () => {
    const component = new scope.Worklist();
    component.env = { searchModel: fixture(["active_work", "late"]) };
    component.state = { statusRevision: 0, rows: [{ id: 7 }], offset: 20 };
    assert.equal(component.statusTabs.find(tab => tab.active).name, "active_work");
    component.selectStatus("completed");
    assert.equal(component.statusTabs.find(tab => tab.active).name, "completed");
    assert.equal(component.state.offset, 20);
    assert.deepEqual(component.state.rows, [{ id: 7 }]);
    component.selectStatus("all");
    assert.equal(component.statusTabs.find(tab => tab.active).name, "all");
    assert.deepEqual(activeNames(component.env.searchModel), ["late"]);
});

function worklistFixture() {
    const w = new scope.Worklist();
    w.active = true; w.generation = 0;
    w.props = { context: { allowed_company_ids: [1] } };
    w.state = { query: "", sort: "newest", queryInput: "  MA-123  ",
        sortInput: "oldest", offset: 20, rows: [{ id: 2 }], total: 40 };
    w.calls = [];
    w.orm = { call: async (...args) => {
        w.calls.push(args);
        return { rows: [{ id: 9 }], total: 1, offset: args[2][0] };
    } };
    return w;
}
test("upper search is server-side, resets pagination, and stays applied on refresh", async () => {
    const w = worklistFixture();
    await w.applyWorklistFilters();
    assert.deepEqual(Array.from(w.calls[0][2]), [0, "MA-123", "oldest"]);
    assert.equal(w.state.queryInput, "MA-123");
    assert.equal(w.state.rows[0].id, 9);
    await w.refresh(20, false);
    assert.deepEqual(Array.from(w.calls[1][2]), [20, "MA-123", "oldest"]);
    await w.resetWorklistFilters();
    assert.deepEqual(Array.from(w.calls[2][2]), [0, "", "newest"]);
});
test("unknown availability is not displayed as zero", () => {
    const w = worklistFixture();
    assert.equal(w.percentLabel(null), "–");
    assert.equal(w.percentLabel(false), "–");
    assert.equal(w.percentLabel(0), "0 %");
    assert.equal(w.percentLabel(65.8), "66 %");
});
test("old periodic worklist response cannot overwrite a new search", async () => {
    const w = worklistFixture();
    let release;
    w.orm.call = (...args) => args[2][1] === "" ?
        new Promise(resolve => { release = resolve; }) :
        Promise.resolve({ rows: [{ id: 9 }], total: 1, offset: 0 });
    const previous = w.refresh(20, false);
    await w.applyWorklistFilters();
    release({ rows: [{ id: 2 }], total: 40, offset: 20 });
    await previous;
    assert.equal(w.state.rows[0].id, 9);
    assert.equal(w.state.offset, 0);
});


test("open orders and prepared orders are directly selectable, advanced active status stays visible", () => {
    const component = new scope.Worklist();
    component.env = { searchModel: fixture(["pending"]) };
    component.state = { statusRevision: 0, rows: [{ id: 7 }], offset: 20 };
    assert.equal(component.statusTabs.find(tab => tab.active).name, "pending");
    assert.ok(component.statusTabs.some(tab => tab.name === "prepared"));
    assert.ok(component.statusTabs.some(tab => tab.name === "open_orders"));
    component.selectStatus("open_orders");
    assert.equal(component.statusTabs.find(tab => tab.active).name, "open_orders");
    assert.deepEqual(activeNames(component.env.searchModel), ["open_orders"]);
    assert.equal(component.state.offset, 20);
    assert.deepEqual(component.state.rows, [{ id: 7 }]);
});
test("additional delivery filters are visible and separately reversible", () => {
    const component = new scope.Worklist();
    component.env = { searchModel: fixture(["active_work", "late", "group_supplier"]) };
    component.state = { statusRevision: 0, rows: [{ id: 7 }], offset: 20 };
    component.selectStatus("open_orders");
    assert.equal(component.exceptionTabs.find(tab => tab.name === "late").isActive, true);
    assert.deepEqual(activeNames(component.env.searchModel), ["group_supplier", "late", "open_orders"]);
    component.toggleException("late");
    component.toggleException("missing");
    assert.deepEqual(activeNames(component.env.searchModel), ["group_supplier", "missing", "open_orders"]);
    component.selectStatus("all");
    assert.deepEqual(activeNames(component.env.searchModel), ["group_supplier", "missing"]);
    assert.equal(component.statusTabs.find(tab => tab.active).description, "Alle Bestellstatus");
    component.toggleException("missing");
    component.toggleException("group_supplier");
    assert.deepEqual(activeNames(component.env.searchModel), ["group_supplier"]);
    assert.equal(component.state.offset, 20);
    assert.deepEqual(component.state.rows, [{ id: 7 }]);
});


test("quantity clarification is a separate status and preserves additional delivery filters", () => {
    const component = new scope.Worklist();
    component.env = { searchModel: fixture(["partial", "late"]) };
    component.state = { statusRevision: 0, rows: [{ id: 7 }], offset: 20 };
    component.selectStatus("quantity_issue");
    assert.deepEqual(activeNames(component.env.searchModel), ["late", "quantity_issue"]);
    assert.equal(component.statusTabs.find(tab => tab.active).name, "quantity_issue");
    assert.ok(component.statusTabs.some(tab => tab.name === "failed"));
    assert.deepEqual(component.state.rows, [{ id: 7 }]);
});


test("combined refresh reloads real order model and preserves independent search filters", async () => {
    const w = worklistFixture();
    let loads = 0;
    w.env = { model: { load: async () => { loads++; } },
        searchModel: fixture(["active_work", "late"]) };
    await w.applyWorklistFilters();
    await w.refreshAll();
    assert.equal(loads, 1);
    assert.deepEqual(Array.from(w.calls[1][2]), [0, "MA-123", "oldest"]);
    assert.deepEqual(activeNames(w.env.searchModel), ["active_work", "late"]);
    assert.equal(w.state.ordersError, false);
    assert.equal(w.state.reloadingOrders, false);
});
test("failed order reload is visible without losing the updated upper queue; retry clears warning", async () => {
    const w = worklistFixture();
    w.env = { model: { load: async () => { throw Error("offline"); } } };
    await w.refreshAll();
    assert.equal(w.state.rows[0].id, 9);
    assert.equal(w.state.ordersError, true);
    assert.equal(w.state.reloadingOrders, false);
    w.env.model.load = async () => {};
    await w.refreshAll();
    assert.equal(w.state.ordersError, false);
});
test("combined refresh does not overlap another refresh or run after unmount", async () => {
    const w = worklistFixture();
    let loads = 0, release;
    w.env = { model: { load: () => { loads++; return new Promise(resolve => { release = resolve; }); } } };
    const pending = w.refreshAll();
    await w.refreshAll();
    assert.equal(loads, 1);
    release();
    await pending;
    w.active = false;
    await w.refreshAll();
    assert.equal(loads, 1);
});
test("returning from a worklist dialog reloads both real orders and independent upper queue", async () => {
    const w = worklistFixture();
    let close, loads = 0;
    w.env = { model: { load: async () => { loads++; } } };
    const original = w.orm.call;
    w.orm.call = async (...args) => args[0] === "sab.project.bom" ? { target: "new" } : original(...args);
    w.action = { doAction: async (_action, options) => { close = options.onClose; } };
    await w.openPackage(7);
    assert.equal(loads, 0);
    const previous = w.calls.length;
    await close();
    assert.equal(loads, 1);
    assert.equal(w.calls.length, previous + 1);
    await close({ noReload: true });
    assert.equal(loads, 1);
    w.active = false;
    await close();
    assert.equal(loads, 1);
});
