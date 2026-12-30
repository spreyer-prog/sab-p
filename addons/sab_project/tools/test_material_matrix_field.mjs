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
vm.runInNewContext(source + "\nthis.parse = parseMatrixLink; this.Widget = SabMaterialMatrixField; this.matches = matrixRowMatches; this.filter = filterMatrixTables;", scope);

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

test("handover navigation closes the wizard without reloading the outgoing order", async () => {
    const { widget, record } = fixture();
    let closed = false;
    widget.action.doAction = async (action, opts) => {
        assert.equal(action.target, "new");
        record.model.load = () => assert.fail("tried to reload an unmounted order");
        await opts.onClose({ noReload: true });
        closed = true;
    };
    await widget.onClick(event("#sab-matrix/handover/3"));
    assert.ok(closed);
    assert.equal(widget.pending, false);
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

const base={Artikel:'Schütz',Artikelnummer:'1SL1920A00',Gesamtmenge:'4',Lieferant:'ABB',Fehlmenge:'2','Aktueller EK':'100.00 EUR','Artikel-Ampel':'Gelb – Bestellgrenze 5 pcs',BMK:'-K1',Bestellung:'P00130','LV / NTG':'1.1'};
test('multi-token search and clearing preserves reference rows',()=>{assert.equal(scope.matches(base,'1sl1920a00 abb -k1','all'),true);assert.equal(scope.matches(base,'1sl1921','all'),false);assert.equal(scope.matches({...base,Gesamtmenge:'0'},'','active'),false);assert.equal(scope.matches({...base,Gesamtmenge:'0'},'','all'),true);});
test('quantity and unknown shortages are distinct',()=>{for(const [v,a,b] of [['1.5',true,false],['1,5',true,false],['0',false,false],['Nicht erfasst',false,true],['Mengenprüfung erforderlich',false,true],['Nicht disponiert',false,false]]){assert.equal(scope.matches({...base,Fehlmenge:v},'','shortage'),a);assert.equal(scope.matches({...base,Fehlmenge:v},'','unclear'),b);}});
test('unresolved supplier and signal are visible without inferring approval',()=>{assert.equal(scope.matches(base,'','supplier'),false);for(const v of ['Nicht zugeordnet','ABB\nLieferant nicht auswählbar – prüfen','Gültigkeit nicht erfasst','–'])assert.equal(scope.matches({...base,Lieferant:v},'','supplier'),true);for(const v of ['Rot','Gelb – Bestellgrenze 5 pcs','Nicht erfasst'])assert.equal(scope.matches({...base,'Artikel-Ampel':v},'','signal'),true);assert.equal(scope.matches({...base,'Artikel-Ampel':'Grün'},'','signal'),false);assert.equal(scope.matches({...base,'Aktueller EK':'Nicht erfasst'},'','cost'),true);});
test('only actual matrix rows are hidden, fixed header identity and filter reset',()=>{const headings=['Pos.','Artikel','LV / NTG','Optional','Einheit','Gesamtmenge','Angebots-EK','Aktueller EK','Δ Angebot','Technik-EK','Δ Technik','Bemerkung','Artikelnummer','Lieferant','Voraussichtlicher Liefertermin','Fehlmenge','Bestellung','Artikel-Ampel','Angebotsmenge','Ø Angebots-EK/Einheit','Ø aktueller EK/Einheit','Technikmenge','Ø Technik-EK/Einheit','Δ Angebot (%)','Δ Technik (%)','BMK','Artikel'];const row=(values)=>({cells:headings.map((h,i)=>({textContent:i===26?'Fake Cabinet':values[h]??''})),hidden:false});const rows=[row(base),row({...base,Artikel:'Sicherung',Artikelnummer:'ABC',Fehlmenge:'0'})];const table={querySelectorAll:s=>s.includes('thead')?headings.map(textContent=>({textContent})):rows};const root={querySelectorAll:s=>{assert.equal(s,'.sab_material_matrix_table');return [table];}};assert.equal(scope.filter(root,'','shortage').visible,1);assert.deepEqual(rows.map(r=>r.hidden),[false,true]);assert.equal(scope.filter(root,'fake cabinet','all').visible,0);assert.equal(scope.filter(root,'','all').visible,2);assert.deepEqual(rows.map(r=>r.hidden),[false,false]);});

test("project matrix add and supplier selectors dispatch to the exact project and cabinet", async () => {
    for (const [href, method, args] of [
        ["#sab-matrix/add/3", "action_sab_matrix_add_for_cabinet", [[7], 3]],
        ["#sab-matrix/supplier-cabinet/3/odoo:11:pcs:0", "action_sab_matrix_cell",
            [[7], "supplier-cabinet", 3, "odoo:11:pcs:0"]],
    ]) {
        const { widget, record, calls } = fixture();
        record.resModel = "project.project";
        await widget.onClick(event(href));
        assert.equal(JSON.stringify(calls), JSON.stringify([
            ["project.project", method, args], { target: "new" }, "reload"]));
        assert.equal(widget.pending, false);
        for (const model of ["sale.order", "sab.project.bom"]) {
            record.resModel = model;
            await widget.onClick(event(href));
            assert.equal(calls.length, 3);
        }
        const dirty = fixture(true);
        dirty.record.resModel = "project.project";
        await dirty.widget.onClick(event(href));
        assert.deepEqual(dirty.calls, ["warning"]);
    }
});

test("project matrix add and supplier selectors reject invalid identities", async () => {
    const { widget, record, calls } = fixture();
    record.resModel = "project.project";
    for (const href of ["#sab-matrix/add/0", "#sab-matrix/add/03",
        "#sab-matrix/add/9007199254740992", "#sab-matrix/supplier-cabinet/0/odoo:11:pcs:0",
        "#sab-matrix/supplier-cabinet/3/odoo:11:invalid:0"]) {
        await widget.onClick(event(href));
    }
    assert.deepEqual(calls, []);
});

test("project matrix routes article-level purchase actions but not technical-wide actions", async () => {
    for (const kind of ["purchase", "supplier", "purchase-details"]) {
        const {widget, record, calls} = fixture();
        record.resModel = "project.project";
        await widget.onClick(event("#sab-matrix/" + kind + "/0/odoo:11:pcs:0"));
        assert.equal(JSON.stringify(calls), JSON.stringify([
            ["project.project", "action_sab_matrix_cell", [[7], kind, 0, "odoo:11:pcs:0"]],
            {target: "new"}, "reload"]));
    }
    const {widget, record, calls} = fixture();
    record.resModel = "project.project";
    for (const kind of ["technical-all", "technical-replace-all", "technical-quantity-all"]) {
        await widget.onClick(event("#sab-matrix/" + kind + "/0/odoo:11:pcs:0"));
    }
    assert.deepEqual(calls, []);
});

function technicalComponent(extra = {}) {
    const js = ["hold_to_unlock", "technical_matrix"].map(name =>
        readFileSync(new URL("../static/src/js/" + name + ".js", import.meta.url), "utf8")
            .replace(/^import .*;$/gm, "").replace(/^export /gm, "")).join("\n");
    return vm.runInNewContext(js + "\nTechnicalMatrix", {
        ...scope, clearTimeout, ConfirmationDialog: class {}, window: { confirm: () => true }, ...extra,
    });
}

test("technical row removal and undo preserve allocations, draft edits and locked rows", () => {
    const Matrix = technicalComponent();
    const matrix = new Matrix();
    matrix.state = {};
    matrix.setGrid({
        columns: [{ id: 1, editable: true }, { id: 2, editable: true }, { id: 3, editable: false }],
        rows: [
            { key: "A", cells: { 1: [{ id: 11, qty: 2 }, { id: 12, qty: 3 }], 2: [{ id: 21, qty: 4 }] } },
            { key: "B", cells: { 1: [{ id: 13, qty: 5 }], 3: [{ id: 31, qty: 6 }] } },
        ],
    });
    const [row, locked] = matrix.state.rows;
    const edits = () => Object.values(matrix.state.edits).map(e => [e.bom_id, e.line_id, e.qty])
        .sort((a, b) => a[1] - b[1]);
    const widget = new Matrix.components.TechnicalRow();
    widget.props = { row, onEdit: matrix.onEdit.bind(matrix) };
    const cell = row.cells[0];
    widget.input(cell, cell.lines[1], { target: { value: "7,50" } });
    matrix.removeRow(row);
    assert.equal(widget.removing, true);
    assert.deepEqual(edits(), [[1, 11, 0], [1, 12, 0], [2, 21, 0]]);
    matrix.removeRow(row);
    assert.equal(widget.removing, false);
    assert.equal(cell.lines[1].text, "7,50");
    assert.deepEqual(edits(), [[1, 12, 7.5]]);
    matrix.removeRow(locked);
    assert.equal(locked.locked, true);
    assert.deepEqual(edits(), [[1, 12, 7.5]]);

    matrix.add({ key: "new" });
    const fresh = matrix.state.rows.at(-1);
    matrix.removeRow(fresh);
    assert.equal(matrix.state.rows.includes(fresh), false);
    assert.deepEqual(edits(), [[1, 12, 7.5]]);
    matrix.add({ key: "new" });
    widget.props.row = matrix.state.rows.at(-1);
    const added = widget.props.row.cells[1];
    widget.input(added, added.lines[0], { target: { value: "9" } });
    matrix.removeRow(widget.props.row);
    assert.deepEqual(edits(), [[1, 12, 7.5]]);
    matrix.removeRow(widget.props.row);
    assert.deepEqual(edits(), [[2, 0, 9], [1, 12, 7.5]]);
});

test("unlock requires confirmation and only opens the chosen cabinet until discard", () => {
    const Matrix = technicalComponent();
    let confirmation;
    const matrix = new Matrix();
    matrix.state = {};
    matrix.dialog = { add: (_, options) => { confirmation = options; } };
    matrix.setGrid({
        columns: [1, 2].map(id => ({ id, name: "UV" + id, editable: false, correctable: true })),
        rows: [{ key: "A", cells: { 1: [{ id: 11, qty: 2 }], 2: [{ id: 21, qty: 3 }] } }],
    });
    matrix.unlockRow(matrix.state.rows[0]);
    assert.equal(matrix.state.choices.length, 2);
    matrix.unlock(matrix.state.choices[1], matrix.state.choiceKey);
    assert.ok(matrix.state.rows[0].cells.every(c => !c.editable));
    confirmation.confirm();
    const [first, second] = matrix.state.rows[0].cells;
    assert.equal(first.editable, false);
    assert.equal(second.editable, true);
    const widget = new Matrix.components.TechnicalRow();
    widget.props = { row: matrix.state.rows[0], onEdit: matrix.onEdit.bind(matrix) };
    widget.input(second, second.lines[0], { target: { value: "5" } });
    assert.equal(Object.values(matrix.state.edits)[0].bom_id, 2);
    matrix.cancelCorrection();
    assert.ok(matrix.state.rows[0].cells.every(c => !c.editable));
    assert.equal(matrix.state.rows[0].cells[1].lines[0].value, 3);
    assert.equal(Object.keys(matrix.state.edits).length, 0);
});

test("technical lock requests one confirmation for tap, hold and keyboard activation", () => {
    let fire, requests = 0;
    const Matrix = technicalComponent({
        window: new EventTarget(), document: new EventTarget(), setTimeout(fn) { fire = fn; },
        clearTimeout() { fire = null; }, useService: () => ({}), useState: value => value,
        onWillUpdateProps() {}, onWillUnmount() {},
    });
    const lock = new Matrix.components.HoldToUnlock();
    lock.props = { label: "UV1", onUnlock: () => requests++ };
    lock.setup();
    const pointer = { isPrimary: true, button: 0, pointerId: 7, clientX: 30, clientY: 40,
        currentTarget: { setPointerCapture() {} } };
    for (const hold of [false, true]) {
        lock.pointerDown(pointer);
        if (hold) fire();
        lock.pointerEnd({ ...pointer, type: "pointerup" });
        lock.click({ detail: 1 });
        assert.equal(requests, hold ? 2 : 1);
    }
    const key = { key: "Enter", preventDefault() {} };
    lock.keyDown(key);
    lock.keyUp(key);
    assert.equal(requests, 3);
    lock.click({ detail: 0 });
    assert.equal(requests, 4);
    lock.props.disabled = true;
    lock.click({ detail: 0 });
    assert.equal(requests, 4);
});

test("technical review requires explicit choices only for selected cabinets and distinguishes quantity from NTG", async () => {
    const Matrix = technicalComponent();
    const matrix = new Matrix();
    const calls = [];
    const grid = { version: "v", columns: [], rows: [] };
    const addition = { decision_key: "new", decision_kind: "new" };
    const quantity = { decision_key: "line", decision_kind: "quantity" };
    const internal = { decision_key: "extra", decision_kind: "internal" };
    matrix.state = {};
    matrix.notification = { add() {} };
    matrix.rpc = async (...args) => {
        calls.push(args);
        if (args[0] === "review") return { currency: "EUR", review_ids: [4, 5], cabinets: [
            { id: 1, offer: 15, current: 30, delta: 15, changes: [addition] },
            { id: 2, offer: 40, current: 50, delta: 10, changes: [quantity, internal, {}] },
        ] };
        return grid;
    };
    matrix.setGrid(grid);
    await matrix.save(true);
    assert.equal(matrix.reviewTotal.delta, 25);
    matrix.toggle(1);
    matrix.toggle(2);
    assert.equal(matrix.missingDecisions, 3);
    addition.usage = "project_quantity";
    quantity.usage = internal.usage = "project_ntg";
    await matrix.release();
    assert.equal(calls.length, 1);
    assert.equal(matrix.missingDecisions, 3);
    addition.usage = "project_ntg";
    assert.equal(matrix.missingDecisions, 2);
    addition.usage = "";
    matrix.toggle(1);
    assert.equal(matrix.reviewTotal.delta, 10);
    quantity.usage = "project_quantity";
    internal.usage = "project_internal";
    await matrix.release();
    assert.deepEqual(JSON.parse(JSON.stringify(calls[1])), ["release", "v", [2], false, [4, 5], [
        { bom_id: 2, key: "line", usage: "project_quantity" },
        { bom_id: 2, key: "extra", usage: "project_internal" },
    ]]);
});

test("technical draft states the cost change and never treats a missing amount as zero", async () => {
    const Matrix = technicalComponent({ _t: (label, ...args) => label.replace(/%s/g, () => args.shift()) });
    const matrix = new Matrix();
    const grid = { columns: [], rows: [], cost_notice: { previous: 110, current: 130, delta: 20, currency: "EUR" } };
    const messages = [];
    matrix.state = {};
    matrix.notification = { add: text => messages.push(text) };
    matrix.rpc = async () => grid;
    matrix.setGrid(grid);
    matrix.state.edits = { x: { qty: 1 } };
    await matrix.save();
    assert.match(messages[0], /110,00.*130,00.*Mehrkosten von 20,00/);
    assert.match(matrix.costChange(-30), /Minderkosten von 30,00/);
    assert.match(matrix.costChange(null), /unvollständig/);
    assert.match(matrix.costChange(0), /unverändert/);
});

test("handed-over correction affects only the allowed cabinet and never requests a second handover", async () => {
    const Matrix = technicalComponent();
    const matrix = new Matrix();
    const calls = [], notices = [], dialogs = [];
    const grid = {
        version: "v1",
        columns: [1, 2].map(id => ({
            id, name: "UV" + id, editable: false, purchaseReleased: true, correctable: id === 2,
        })),
        rows: [{ key: "A", cells: { 1: [{ id: 11, qty: 2 }], 2: [{ id: 21, qty: 3 }] } }],
    };
    matrix.state = {};
    matrix.dialog = { add: (_, options) => dialogs.push(options) };
    matrix.notification = { add: text => notices.push(text) };
    matrix.rpc = async (...args) => {
        calls.push(args);
        return calls.length === 1 ? { token: "checked", currency: "EUR", cabinets: [{ id: 2,
            changes: [{ decision_key: "addition", decision_kind: "new" }], unknown: true }] }
            : { ...grid, version: "v2", updated_handover: true };
    };
    matrix.setGrid(grid);
    matrix.unlock(grid.columns[0]);
    assert.equal(dialogs.length, 0);
    matrix.unlockRow(matrix.state.rows[0]);
    assert.equal(dialogs.length, 1);
    assert.match(dialogs[0].body, /im Einkauf aktualisiert/);
    assert.equal(matrix.editable, false);
    dialogs[0].confirm();
    const row = matrix.state.rows[0];
    matrix.removeRow(row);
    assert.equal(row.cells[0].lines[0].value, 2);
    assert.equal(row.cells[1].lines[0].value, 0);
    matrix.removeRow(row);
    assert.equal(row.cells[1].lines[0].value, 3);
    assert.equal(matrix.dirty, false);
    const editor = new Matrix.components.TechnicalRow();
    editor.props = { row, onEdit: matrix.onEdit.bind(matrix) };
    editor.input(row.cells[1], row.cells[1].lines[0], { target: { value: "4" } });
    await matrix.save(true);
    assert.equal(matrix.missingDecisions, 1);
    matrix.state.review.cabinets[0].changes[0].usage = "project_ntg";
    await matrix.release();
    assert.equal(calls.length, 1);
    matrix.state.acknowledge = true;
    await matrix.release();
    const changes = [{ key: "A", bom_id: 2, line_id: 21, qty: 4 }];
    assert.deepEqual(JSON.parse(JSON.stringify(calls)), [
        ["correct", "v1", 2, changes, true],
        ["correct", "v1", 2, changes, true, "checked", true,
            [{ bom_id: 2, key: "addition", usage: "project_ntg" }]],
    ]);
    assert.match(notices[0], /im Einkauf wurde aktualisiert/);
    assert.equal(matrix.editable, false);
    assert.equal(matrix.dirty, false);
});

function buyerComponents() {
    const js = ["technical_matrix", "buyer_matrix"].map(name =>
        readFileSync(new URL("../static/src/js/" + name + ".js", import.meta.url), "utf8")
            .replace(/^import .*;$/gm, "").replace(/^export /gm, "")).join("\n");
    const { BuyerMatrix, TechnicalMatrix } = vm.runInNewContext(js + "\n({BuyerMatrix, TechnicalMatrix})", {
        ...scope, clearTimeout, HoldToUnlock: class {}, window: { confirm: () => true },
    });
    return { BuyerMatrix, TechnicalMatrix };
}

test("buyer actions from direct ORM calls provide views before Odoo maps them", async () => {
    const { BuyerMatrix } = buyerComponents();
    const matrix = new BuyerMatrix();
    matrix.state = { edits: {}, rows: [] };
    matrix.ids = [7];
    const dialog = { type: "ir.actions.act_window", view_mode: "form", target: "new", res_id: 3 };
    const opens = [];
    matrix.action = { doAction: (action, options) => opens.push([action.views.map(v => [...v]), options]) };
    matrix.orm = { call: async () => ({ ...dialog, view_id: [38, "SYN"] }) };
    await matrix.open("action_sab_review_order_costs");
    assert.deepEqual(JSON.parse(JSON.stringify(opens[0][0])), [[38, "form"]]);
    assert.equal(typeof opens[0][1].onClose, "function");
    matrix.orm.call = async () => ({ ...dialog, views: [[41, "form"]] });
    await matrix.open("action_sab_review_order_costs");
    assert.deepEqual(opens[1][0], [[41, "form"]]);
    matrix.orm.call = async () => ({ type: "ir.actions.act_window", view_mode: "list,form" });
    await matrix.open("action_open_procurement_workspace");
    assert.deepEqual(JSON.parse(JSON.stringify(opens[2][0])), [[false, "list"], [false, "form"]]);
});

test("purchasing reuses the technical grid and submits one reviewed cabinet with extra material", async () => {
    const { BuyerMatrix, TechnicalMatrix } = buyerComponents();
    assert.equal(BuyerMatrix.template, TechnicalMatrix.template);
    const grid = {
        version: "v1", currency: "EUR", columns: [1, 2].map(id =>
            ({ id, name: "UV" + id, editable: false, correctable: true, can_add: true })),
        rows: [{ key: "a", number: "AX", name: "Platte", can_add: false, offer_unit: 10, current: 60,
            cells: { 1: [{ id: 8, qty: 4, price: 10, editable: true }],
                     2: [{ id: 9, qty: 2, price: 10, editable: true }] } }],
    };
    const matrix = new BuyerMatrix();
    matrix.state = {};
    const calls = [];
    matrix.notification = { add: () => {} };
    matrix.rpc = async (...args) => {
        calls.push(args);
        return args[0] === "review" ? { token: "checked", cabinet: { id: 1, changes: [
            { decision_kind: "quantity", decision_key: "8", extra_qty: 1 }, { label: "Interne Mehrkosten" },
        ] } } : grid;
    };
    matrix.setGrid(grid);
    assert.equal(matrix.editable, false);
    assert.equal(matrix.state.rows[0].cells[0].editable, false);
    matrix.unlockRow(matrix.state.rows[0]);
    assert.equal(matrix.state.choices.length, 2);
    matrix.unlock(matrix.state.choices[0]);
    const row = matrix.state.rows[0];
    const cell = row.cells[0];
    assert.equal(cell.editable, true);
    assert.equal(row.cells[1].editable, false);
    const editor = new BuyerMatrix.components.TechnicalRow();
    editor.props = { row, onEdit: matrix.onEdit.bind(matrix), ...matrix.rowOptions(0) };
    const event = value => ({ target: { value } });
    editor.input(cell, cell.lines[0], event("5"));
    editor.priceInput(cell, cell.lines[0], event("12,5"));
    assert.equal(editor.currentCost, 82.5);
    assert.equal(editor.priceLabel, "je Verteiler");
    matrix.add({ article_id: 12, name: "Schiene", key: "b", unit: "pcs", price: 4.1234 });
    editor.props.row = matrix.state.rows[1];
    const extra = editor.props.row.cells[0];
    editor.input(extra, extra.lines[0], event("3"));
    await matrix.review();
    assert.equal(calls.length, 0);
    editor.usageInput(extra, extra.lines[0], event("project_internal"));
    await matrix.review();
    assert.equal(matrix.missingDecisions, 1);
    await matrix.apply();
    assert.equal(calls.length, 1);
    matrix.state.reason = "SYN Prüfung";
    matrix.state.acknowledge = true;
    await matrix.apply();
    assert.equal(calls.length, 1);
    const change = matrix.state.review.cabinet.changes[0];
    change.usage = "project_ntg";
    await matrix.apply();
    assert.equal(calls.length, 1);
    change.usage = "project_internal";
    assert.equal(matrix.missingDecisions, 0);
    change.usage = "project_quantity";
    await matrix.apply();
    assert.deepEqual(JSON.parse(JSON.stringify(calls[1])), ["apply", "v1", 1, [
        { key: "a", bom_id: 1, line_id: 8, qty: 5, price: 12.5 },
        { key: "b", bom_id: 1, line_id: 0, qty: 3, price: 4.1234, article_id: 12, usage: "project_internal" },
    ], "checked", "SYN Prüfung", true, [{ bom_id: 1, key: "8", usage: "project_quantity" }]]);
    assert.equal(matrix.editable, false);
    assert.equal(matrix.dirty, false);
});


// The real technical/buyer search implementation uses a debounce and asynchronous
// RPC. Same text does not mean the same request; a previous response can arrive late.
const technicalSource = readFileSync(new URL("../static/src/js/technical_matrix.js", import.meta.url), "utf8")
    .replace(/^import .*;$/gm, "").replace(/^export /gm, "");
function technicalSearchFixture() {
    const tasks = [], requests = [];
    const scope = {
        Component: class {}, HoldToUnlock: class {}, _t: x => x,
        registry: { category: () => ({ add: () => {} }) },
        setTimeout: fn => (tasks.push(fn), tasks.length),
        clearTimeout: () => {},
    };
    vm.runInNewContext(technicalSource + "\nthis.Matrix = TechnicalMatrix;", scope);
    const widget = new scope.Matrix();
    Object.assign(widget, {
        state: { query: "", matches: [], searching: false, focusKey: "previous", searchError: false },
        searchInput: { el: { value: "old" } },
        rpc(method, query) {
            assert.equal(method, "search");
            return new Promise((resolve, reject) => requests.push({ query, resolve, reject }));
        },
    });
    return { widget, tasks, requests };
}

test("technical search ignores earlier identical-query results after a new search", async () => {
    const {widget, tasks, requests} = technicalSearchFixture();
    widget.search("A"); const first = tasks.shift()();
    widget.search("B"); const middle = tasks.shift()();
    widget.search("A"); const last = tasks.shift()();
    requests[2].resolve(["new A"]); await last;
    requests[0].resolve(["old A"]); await first;
    requests[1].resolve(["B"]); await middle;
    assert.deepEqual([...widget.state.matches], ["new A"]);
});

test("old response cannot turn off the current search indicator", async () => {
    const {widget, tasks, requests} = technicalSearchFixture();
    widget.search("A"); const first = tasks.shift()();
    widget.search("A"); const last = tasks.shift()();
    requests[0].resolve(["old"]); await first;
    assert.equal(widget.state.searching, true);
    assert.deepEqual([...widget.state.matches], []);
    requests[1].resolve(["new"]); await last;
    assert.deepEqual([...widget.state.matches], ["new"]);
    assert.equal(widget.state.searching, false);
});

test("clearing search resets input immediately and a new search cancels row focus", () => {
    const {widget} = technicalSearchFixture();
    widget.search("");
    assert.equal(widget.searchInput.el.value, "");
    widget.search("D");
    assert.equal(widget.state.focusKey, null);
});

test("failed search has explicit retry state, not a false empty catalog", async () => {
    const {widget, tasks, requests} = technicalSearchFixture();
    widget.search("D"); const failed = tasks.shift()();
    requests[0].reject(new Error("synthetic")); await failed;
    assert.equal(widget.state.searchError, true);
    assert.equal(widget.state.searching, false);
    widget.search("D"); const retry = tasks.shift()();
    requests[1].resolve(["D"]); await retry;
    assert.equal(widget.state.searchError, false);
    assert.deepEqual([...widget.state.matches], ["D"]);
});

test("duplicate article selection in technical and buyer matrices leaves next search in control", () => {
    const Matrix = technicalComponent();
    const { BuyerMatrix } = buyerComponents();
    for (const Kind of [Matrix, BuyerMatrix]) {
        const matrix = new Kind();
        const line = { id: 7, value: 2 };
        const row = { key: "A", persisted: true, cells: [
            { column: { id: 1 }, editable: true, lines: [line] },
        ] };
        matrix.state = { rows: [row], correction: { id: 1, can_add: true }, focusKey: "previous" };
        const notices = [];
        matrix.notification = { add: (...args) => notices.push(args) };
        matrix.add({ key: "A" });
        assert.equal(matrix.state.focusKey, null);
        assert.equal(matrix.state.rows.length, 1);
        assert.equal(line.value, 2);
        assert.equal(notices.length, 1);
    }
});

test("deferred row focus cannot steal the search field before its input event", () => {
    const Matrix = technicalComponent();
    const matrix = new Matrix();
    const ownerDocument = {};
    const search = { ownerDocument };
    const quantity = { scrollIntoView() {}, focus() { ownerDocument.activeElement = quantity; } };
    matrix.searchInput = { el: search };
    matrix.grid = { el: { rows: [{ dataset: { rowKey: "A" }, querySelector: () => quantity }] } };
    matrix.state = { focusKey: "A", query: "" };
    ownerDocument.activeElement = search;
    matrix.applyPendingRowFocus();
    assert.equal(ownerDocument.activeElement, search);
    assert.equal(matrix.state.focusKey, null);
    matrix.state.focusKey = "A";
    matrix.cancelPendingRowFocus();
    matrix.applyPendingRowFocus();
    assert.equal(ownerDocument.activeElement, search);
    matrix.state.focusKey = "A";
    ownerDocument.activeElement = {};
    matrix.applyPendingRowFocus();
    assert.equal(ownerDocument.activeElement, quantity);
    assert.equal(matrix.state.focusKey, null);
});
