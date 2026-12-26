/** @odoo-module **/

import { Component, onWillDestroy, onWillStart, useEffect, useRef, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { _t } from "@web/core/l10n/translation";

const units = { pcs: "Stk.", m: "m", kg: "kg", min: "min", h: "h", flat: "pauschal" };
const displayQty = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 3, useGrouping: false });

// Odoo reconstructs a client action from router state on a hard reload.
// An order's active_id is never a substitute for the selected cabinet IDs.
export function technicalCabinetIds(params = {}) {
    const raw = params.bom_ids ?? params.sab_boms;
    const text = Array.isArray(raw) ? raw.join(",") : String(raw ?? "");
    if (!/^[1-9]\d*(?:,[1-9]\d*)*$/.test(text)) {
        return [];
    }
    const ids = text.split(",").map(Number);
    return ids.every(Number.isSafeInteger) && new Set(ids).size === ids.length ? ids : [];
}

export function parseTechnicalQuantity(text) {
    const value = text.trim();
    if (!value) {
        return 0;
    }
    if (!/^\d+(?:[,.]\d{1,3})?$/.test(value)) {
        return null;
    }
    const number = Number(value.replace(",", "."));
    return Number.isSafeInteger(Math.round(number * 1000)) ? number : null;
}

function prepareRow(row, columns) {
    const cells = columns.map((column) => {
        const entries = row.cells?.[column.id] || [];
        const editable = column.editable && (entries.length > 0 || row.can_add !== false);
        const lines = (entries.length ? entries : [{ id: 0, qty: 0 }]).map((line) => ({
            ...line, value: line.qty, text: line.id ? displayQty.format(line.qty) : "",
        }));
        return { column, editable, lines };
    });
    return { ...row, cells };
}

// Keep keystrokes local to the row, even on a large order with many cabinets.
class TechnicalRow extends Component {
    static template = "sab_project.TechnicalRow";
    static props = ["row", "onEdit", "busy"];
    units = units;

    sum(cells) {
        let total = 0;
        for (const cell of cells) {
            for (const line of cell.lines) {
                if (line.value === null) {
                    return "–";
                }
                total += Math.round(line.value * 1000);
            }
        }
        return displayQty.format(total / 1000);
    }

    input(cell, line, ev) {
        line.text = ev.target.value;
        line.value = parseTechnicalQuantity(line.text);
        this.props.onEdit(this.props.row.key, cell.column.id, line);
    }

    nextRow(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            const td = ev.target.closest("td");
            const next = td.parentElement.nextElementSibling?.cells[td.cellIndex];
            next?.querySelector("summary, input:not(:disabled)")?.focus();
        }
    }
}

export class TechnicalMatrix extends Component {
    static template = "sab_project.TechnicalMatrix";
    static components = { TechnicalRow };
    static props = ["action", "*"];
    units = units;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.ids = technicalCabinetIds(this.props.action.params);
        if (this.ids.length) {
            this.props.updateActionState?.({ sab_boms: this.ids.join(",") });
        }
        this.grid = useRef("grid");
        this.state = useState({
            columns: [], rows: [], edits: {}, busy: false, orderName: "",
            query: "", matches: [], searching: false, focusKey: null,
            review: null, selected: [], acknowledge: false,
        });
        useSetupAction({
            beforeLeave: () => !this.state.busy && (!this.dirty ||
                window.confirm(_t("Ungespeicherte Mengenänderungen verwerfen?"))),
            beforeUnload: (ev) => {
                if (this.dirty || this.state.busy) {
                    ev.preventDefault();
                    ev.returnValue = "";
                }
            },
        });
        useEffect(() => {
            if (this.state.focusKey && this.grid.el) {
                const row = Array.from(this.grid.el.rows).find((tr) =>
                    tr.dataset.rowKey === this.state.focusKey);
                const input = row?.querySelector("summary, input:not(:disabled)");
                input?.scrollIntoView({ block: "center", inline: "nearest" });
                input?.focus();
                this.state.focusKey = null;
            }
        }, () => [this.state.focusKey]);
        onWillDestroy(() => clearTimeout(this.timer));
        onWillStart(async () => {
            if (this.ids.length) {
                this.setGrid(await this.rpc("grid"));
            }
        });
    }

    rpc(method, ...args) {
        return this.orm.call("sab.project.bom", "action_sab_technical_" + method, [this.ids, ...args]);
    }

    setGrid(grid) {
        this.version = grid.version;
        this.state.orderName = grid.order_name;
        this.state.columns = grid.columns;
        this.state.rows = grid.rows.map((row) => prepareRow(row, grid.columns));
        this.state.edits = {};
        this.state.review = null;
        this.search("");
    }

    get editable() {
        return this.state.columns.some((column) => column.editable);
    }

    get dirty() {
        return Object.keys(this.state.edits).length > 0;
    }

    onEdit(key, bomId, line) {
        const id = JSON.stringify([key, bomId, line.id]);
        if (line.value === line.qty) {
            delete this.state.edits[id];
        } else {
            this.state.edits[id] = { key, bom_id: bomId, line_id: line.id, qty: line.value };
        }
    }

    search(text) {
        clearTimeout(this.timer);
        this.state.query = text;
        this.state.matches = [];
        const query = text.trim();
        this.state.searching = Boolean(query);
        if (!query) {
            return;
        }
        this.timer = setTimeout(async () => {
            try {
                const rows = await this.rpc("search", query);
                if (text === this.state.query) {
                    this.state.matches = rows;
                }
            } finally {
                if (text === this.state.query) {
                    this.state.searching = false;
                }
            }
        }, 250);
    }

    onSearchKey(ev) {
        if (ev.key === "Escape") {
            this.search("");
        } else if (ev.key === "Enter" && this.state.matches.length === 1) {
            ev.preventDefault();
            this.add(this.state.matches[0]);
        } else if (ev.key === "ArrowDown" && this.state.matches.length) {
            ev.preventDefault();
            ev.currentTarget.closest("footer").querySelector("button")?.focus();
        }
    }

    add(row) {
        if (!this.state.rows.some((item) => item.key === row.key)) {
            this.state.rows.push(prepareRow(row, this.state.columns));
        } else {
            this.notification.add(_t("Artikel bereits vorhanden. Mengen in der vorhandenen Zeile bearbeiten."), { type: "info" });
        }
        this.state.focusKey = row.key;
        this.search("");
    }

    async save(review = false) {
        if (this.state.busy) {
            return;
        }
        const changes = Object.values(this.state.edits);
        if (changes.some((change) => change.qty === null)) {
            this.notification.add(_t("Bitte die markierten Mengen korrigieren. Erlaubt sind positive Zahlen mit bis zu drei Nachkommastellen und 0 zum Entfernen."), { type: "warning" });
            return;
        }
        const removed = changes.filter((change) => change.line_id && change.qty === 0);
        if (removed.length && !window.confirm(_t(
            "%s Zuordnungen mit Menge 0 oder leerem Feld aus den Einzelstücklisten entfernen?", removed.length
        ))) {
            return;
        }
        this.state.busy = true;
        try {
            if (changes.length) {
                this.setGrid(await this.rpc("save", this.version, changes));
                this.notification.add(_t("Einzelstücklisten als Entwurf gespeichert."), { type: "success" });
            }
            if (review) {
                const data = await this.rpc("review", this.version);
                this.currency = new Intl.NumberFormat("de-DE", { style: "currency", currency: data.currency });
                this.state.selected = [];
                this.state.acknowledge = false;
                this.state.review = data;
            }
        } finally {
            // RPC errors are shown by Odoo. Do not lose edits on a failed save.
            this.state.busy = false;
        }
    }

    money(value) {
        return Number.isFinite(value) ? this.currency.format(value) : _t("unbekannt");
    }

    qty(value) {
        return Number.isFinite(value) ? displayQty.format(value) : "–";
    }

    get reviewTotal() {
        const cabinets = this.state.review.cabinets;
        const sum = (field) => cabinets.every((c) => Number.isFinite(c[field]))
            ? cabinets.reduce((total, c) => total + c[field], 0) : null;
        return { offer: sum("offer"), current: sum("current"), delta: sum("delta") };
    }

    toggle(id) {
        const ids = this.state.selected;
        this.state.selected = ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id];
        this.state.acknowledge = false;
    }

    get needsConfirmation() {
        return this.state.review.cabinets.some((c) => c.unknown && this.state.selected.includes(c.id));
    }

    async release() {
        if (this.state.busy || !this.state.selected.length ||
            (this.needsConfirmation && !this.state.acknowledge)) {
            return;
        }
        this.state.busy = true;
        try {
            const grid = await this.rpc("release", this.version, this.state.selected,
                this.state.acknowledge, this.state.review.review_ids);
            this.setGrid(grid);
            this.notification.add(_t("Technisch geprüft. Unter Technik wartet die Gesamtstückliste auf die Freigabe an den Einkauf."), { type: "success" });
        } finally {
            this.state.busy = false;
        }
    }

    openLists() {
        return this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Einzelstücklisten"),
            res_model: "sab.project.bom",
            views: [[false, "list"], [false, "form"]],
            domain: [["id", "in", this.ids]],
            target: "current",
        });
    }
}

registry.category("actions").add("sab_project.technical_matrix", TechnicalMatrix);
