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
    "not_delivered", "partial", "completed", "cancelled", "late", "missing", "group_supplier"];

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
