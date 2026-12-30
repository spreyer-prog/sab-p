/** @odoo-module **/

import { Component, onWillDestroy, onWillStart, useEffect, useRef, useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { useSetupAction } from "@web/search/action_hook";
import { _t } from "@web/core/l10n/translation";
import { HoldToUnlock } from "./hold_to_unlock";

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

// A short tap and a completed hold both lead to the technical confirmation.
// The buyer keeps the original hold gesture and its own review workflow.
class TechnicalUnlock extends HoldToUnlock {
    get title() {
        return _t("Stückliste korrigieren · %s – Schloss antippen oder gedrückt halten.", this.props.label);
    }

    shortPress() {
        this.cancel();
        if (!this.props.disabled) {
            this.props.onUnlock();
        }
    }

    click(ev) {
        // Assistive devices can send activation without a pointer or keyboard sequence.
        if (ev.detail === 0 && !ev.pointerType && !this.press && !this.props.disabled) {
            this.props.onUnlock();
        }
    }
}

function prepareRow(row, columns, correction = null) {
    const cells = columns.map((column) => {
        const entries = row.cells?.[column.id] || [];
        const editable = column.editable && (entries.length > 0 || row.can_add !== false);
        const needsUsage = !entries.length && !row.optional && row.key.startsWith("odoo:") &&
            Array.isArray(column.quotedKeys) && !column.quotedKeys.includes(row.key);
        const lines = (entries.length ? entries : [{ id: 0, qty: 0, needs_usage: needsUsage }]).map((line) => ({
            ...line, value: line.qty, text: line.id ? displayQty.format(line.qty) : "",
            originalUsage: line.usage || "", usage: line.usage || "",
        }));
        return { column, editable, lines };
    });
    const assigned = cells.filter((cell) => cell.lines.some((line) => line.id));
    const locked = correction ? assigned.length > 0 && !assigned.some(cell => cell.editable)
        : assigned.some(cell => !cell.editable);
    return { ...row, cells, persisted: assigned.length > 0, locked, correction, previous: null };
}

function isEmpty(row, onlyEditable = false) {
    return row.cells.every((cell) => (onlyEditable && !cell.editable) || cell.lines.every((line) => line.value === 0));
}

// Keep keystrokes local to the row, even on a large order with many cabinets.
export class TechnicalRow extends Component {
    static template = "sab_project.TechnicalRow";
    static props = ["row", "onEdit", "onRemove", "onUnlock", "busy"];
    units = units;
    purchasing = false;

    get removing() {
        const row = this.props.row;
        return !row.locked && (row.persisted || Boolean(row.previous)) && isEmpty(row, true);
    }

    get unlockable() {
        return this.props.row.cells.some((c) => c.column.correctable && c.lines.some((l) => l.id));
    }

    get removalLabel() {
        const article = this.props.row.number || this.props.row.name;
        if (this.props.row.locked && this.unlockable) {
            return _t("%s in einer freigegebenen Stückliste korrigieren", article);
        }
        if (this.props.row.locked) {
            return _t("%s ist einem gesperrten Verteiler zugeordnet.", article);
        }
        if (this.props.row.correction) {
            return this.removing ? _t("Entfernen rückgängig machen für %s", article)
                : _t("%s nur aus %s entfernen", article, this.props.row.correction.name);
        }
        return this.removing ? _t("Entfernen rückgängig machen für %s", article)
            : _t("Zeile entfernen für %s in allen angezeigten Verteilern", article);
    }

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
        this.props.row.previous = null;
        line.text = ev.target.value;
        line.value = parseTechnicalQuantity(line.text);
        this.props.onEdit(this.props.row.key, cell.column.id, line);
    }

    usageInput(cell, line, ev) {
        line.usage = ev.target.value;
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
    static components = { TechnicalRow, HoldToUnlock: TechnicalUnlock };
    static props = ["action", "*"];
    units = units;
    purchasing = false;

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.dialog = useService("dialog");
        this.notification = useService("notification");
        this.ids = technicalCabinetIds(this.props.action.params);
        if (this.ids.length) {
            this.props.updateActionState?.({ sab_boms: this.ids.join(",") });
        }
        this.grid = useRef("grid");
        this.searchInput = useRef("searchInput");
        this.state = useState({
            columns: [], rows: [], edits: {}, busy: false, orderName: "",
            query: "", matches: [], searching: false, searchError: false, focusKey: null,
            review: null, selected: [], acknowledge: false, pending: [],
            correction: null, choices: [], choiceKey: null,
        });
        useSetupAction({
            beforeLeave: () => !this.state.busy && (!this.dirty ||
                window.confirm(_t("Ungespeicherte Änderungen verwerfen?"))),
            beforeUnload: (ev) => {
                if (this.dirty || this.state.busy) {
                    ev.preventDefault();
                    ev.returnValue = "";
                }
            },
        });
        useEffect(() => this.applyPendingRowFocus(), () => [this.state.focusKey]);
        onWillDestroy(() => {
            this.searchGeneration = (this.searchGeneration || 0) + 1;
            clearTimeout(this.timer);
        });
        onWillStart(async () => {
            if (this.ids.length) {
                this.setGrid(await this.rpc("grid"));
            }
        });
    }

    cancelPendingRowFocus() {
        this.state.focusKey = null;
    }

    applyPendingRowFocus() {
        const key = this.state.focusKey;
        this.cancelPendingRowFocus();
        const search = this.searchInput?.el;
        // Focusing the search field precedes the input event. Never redirect
        // that next keystroke into an editable quantity cell.
        if (!key || this.state.query || !this.grid.el ||
            (search && search.ownerDocument?.activeElement === search)) {
            return;
        }
        const row = Array.from(this.grid.el.rows).find(tr => tr.dataset.rowKey === key);
        const input = row?.querySelector("summary, input:not(:disabled)");
        input?.scrollIntoView({ block: "center", inline: "nearest" });
        input?.focus();
    }

    rpc(method, ...args) {
        return this.orm.call("sab.project.bom", "action_sab_technical_" + method, [this.ids, ...args]);
    }

    setGrid(grid, correction = null) {
        this.savedGrid = grid;
        this.state.pending = grid.pending_packages || [];
        this.state.correction = correction;
        this.state.choices = [];
        this.state.choiceKey = null;
        this.version = grid.version;
        this.state.orderName = grid.order_name;
        const columns = correction ? grid.columns.map((col) => ({
            ...col, editable: col.id === correction.id, correctable: false,
        })) : grid.columns;
        this.state.columns = columns;
        this.state.rows = grid.rows.map((row) => prepareRow(row, columns, this.purchasing ? null : correction));
        this.state.edits = {};
        this.state.review = null;
        this.search("");
    }

    rowOptions() {
        return {};
    }

    get editable() {
        return this.state.columns.some((column) => column.editable);
    }

    get dirty() {
        return Object.keys(this.state.edits).length > 0 || this.state.rows.some((row) => !row.persisted);
    }

    onEdit(key, bomId, line) {
        const id = JSON.stringify([key, bomId, line.id]);
        const choose = line.needs_usage && line.value > 0;
        if (line.value === line.qty && (!choose || line.usage === line.originalUsage)) {
            delete this.state.edits[id];
        } else {
            this.state.edits[id] = { key, bom_id: bomId, line_id: line.id, qty: line.value };
            if (choose && !this.state.correction) {
                this.state.edits[id].usage = line.usage;
            }
        }
    }

    removeRow(row) {
        if (this.state.busy || row.locked) {
            return;
        }
        const undo = isEmpty(row, true);
        if (undo && !row.persisted && !row.previous) {
            this.state.rows = this.state.rows.filter((item) => item.key !== row.key);
            return;
        }
        // Keep individual LV/BMK allocations and any unsaved edits for undo.
        const previous = row.previous;
        row.previous = undo ? null : row.cells.map((cell) => cell.lines.map((line) => line.text));
        row.cells.forEach((cell, i) => {
            if (!cell.editable) {
                return;
            }
            cell.lines.forEach((line, j) => {
                const original = line.id ? displayQty.format(line.qty) : "";
                line.text = undo ? (previous?.[i][j] ?? original) : "";
                line.value = parseTechnicalQuantity(line.text);
                this.onEdit(row.key, cell.column.id, line);
            });
        });
    }

    search(text) {
        clearTimeout(this.timer);
        const generation = this.searchGeneration = (this.searchGeneration || 0) + 1;
        this.state.query = text;
        this.state.matches = [];
        this.state.searchError = false;
        const query = text.trim();
        this.state.searching = Boolean(query);
        if (!query) {
            // A new keystroke must not race a deferred OWL input-value patch.
            if (!text && this.searchInput?.el) {
                this.searchInput.el.value = "";
            }
            return;
        }
        // A pending row-focus effect must not interrupt the next article search.
        this.state.focusKey = null;
        this.timer = setTimeout(async () => {
            try {
                const rows = await this.rpc("search", query);
                if (generation === this.searchGeneration) {
                    this.state.matches = rows;
                }
            } catch (error) {
                if (generation === this.searchGeneration) {
                    this.state.searchError = true;
                }
            } finally {
                if (generation === this.searchGeneration) {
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
        const existing = this.state.rows.find((item) => item.key === row.key);
        let focusKey = row.key;
        if (!existing) {
            this.state.rows.push(prepareRow(row, this.state.columns, this.purchasing ? null : this.state.correction));
        } else if ((existing.persisted || existing.previous) && isEmpty(existing, true)) {
            this.removeRow(existing);
        } else {
            this.notification.add(_t("Artikel bereits vorhanden. Mengen in der vorhandenen Zeile bearbeiten."), { type: "info" });
            focusKey = null;
        }
        this.state.focusKey = focusKey;
        this.search("");
    }

    unlockRow(row) {
        const choices = row.cells.filter((c) => c.column.correctable && c.lines.some((l) => l.id))
            .map((c) => c.column);
        if (choices.length === 1) {
            this.unlock(choices[0], row.key);
        } else {
            this.state.choices = choices;
            this.state.choiceKey = row.key;
        }
    }

    unlock(column, key = null) {
        if (!column.correctable || this.state.busy || this.state.correction) {
            return;
        }
        if (this.dirty) {
            this.notification.add(_t("Bitte zuerst den offenen Entwurf speichern."), { type: "warning" });
            return;
        }
        this.state.choices = [];
        this.dialog.add(ConfirmationDialog, {
            title: _t("Technisch freigegebene Stückliste öffnen?"),
            body: column.purchaseReleased
                ? _t("Möchten Sie %s wirklich korrigieren? Nur dieser Verteiler wird bearbeitbar. Mit der erneuten technischen Freigabe wird auch die Stückliste im Einkauf aktualisiert.", column.name)
                : _t("Möchten Sie %s wirklich korrigieren? Nur dieser Verteiler wird bearbeitbar. Die Änderung gilt erst nach erneuter Prüfung und Freigabe.", column.name),
            confirmLabel: _t("Zur Korrektur öffnen"),
            cancelLabel: _t("Abbrechen"),
            confirm: () => {
                this.setGrid(this.savedGrid, column);
                this.state.focusKey = key;
            },
        });
    }

    cancelCorrection() {
        if (!this.dirty || window.confirm(_t("Korrektur verwerfen und den freigegebenen Stand anzeigen?"))) {
            this.setGrid(this.savedGrid);
        }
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
        for (const row of this.state.rows) {
            const missing = row.cells.find(cell => cell.editable && cell.lines.some(line =>
                line.needs_usage && line.value > 0 && !line.usage));
            if (missing) {
                this.notification.add(_t("Bitte für %s in %s „Intern“ oder „Nachtrag“ auswählen.",
                    row.number || row.name, missing.column.name), { type: "warning" });
                const select = this.grid.el?.querySelector("select.sab_tm_usage[aria-invalid='true']");
                if (select) {
                    const details = select.closest("details");
                    if (details) details.open = true;
                    select.scrollIntoView({ block: "center", inline: "nearest" });
                    select.focus();
                }
                return;
            }
        }
        const removed = changes.filter((change) => change.line_id && change.qty === 0);
        if (removed.length) {
            const keys = new Set(removed.map((item) => item.key));
            const rows = this.state.rows.filter((row) => keys.has(row.key) && isEmpty(row));
            let message = _t("Zuordnungen mit Menge 0 oder leerem Feld entfernen? Anzahl: %s", removed.length);
            if (rows.length) {
                const names = rows.slice(0, 5).map((row) => row.number || row.name);
                message += "\n" + _t("Ganze Zeilen aus der Auswahl entfernen: %s", names.join(", ") + (rows.length > 5 ? " …" : ""));
            }
            if (!window.confirm(message)) {
                return;
            }
        }
        this.state.busy = true;
        try {
            if (this.state.correction) {
                if (changes.length) {
                    const data = await this.rpc("correct", this.version, this.state.correction.id, changes, true);
                    // New correction rows have temporary negative IDs. Match the
                    // reviewed product to the exact cabinet rather than row order.
                    const rows = new Map(this.state.rows.map(row => [row.key, row]));
                    for (const cab of data.cabinets) {
                        for (const item of cab.changes.filter(item => item.decision_kind === "new")) {
                            const cell = rows.get(item.material_key)?.cells.find(c => c.column.id === cab.id);
                            item.usage = cell?.lines.find(line => !line.id)?.usage || "";
                        }
                    }
                    this.currency = new Intl.NumberFormat("de-DE", { style: "currency", currency: data.currency });
                    this.state.acknowledge = false;
                    this.state.selected = [this.state.correction.id];
                    this.state.review = data;
                }
                return;
            }
            if (changes.length) {
                const grid = await this.rpc("save", this.version, changes);
                this.setGrid(grid);
                if (grid.cost_notice && (!review || grid.cost_notice.delta !== 0)) {
                    const { currency, previous, current, delta } = grid.cost_notice;
                    this.currency = new Intl.NumberFormat("de-DE", { style: "currency", currency });
                    this.notification.add(_t("Material-EK bisher %s, jetzt %s. %s",
                        this.money(previous), this.money(current), this.costChange(delta)), {
                        title: _t("Entwurf gespeichert"),
                        type: !Number.isFinite(delta) || delta > 0 ? "warning" : "info",
                    });
                } else if (!review) {
                    this.notification.add(_t("Einzelstücklisten als Entwurf gespeichert."), { type: "success" });
                }
            } else if (this.dirty) {
                // Empty search additions never had a server-side allocation.
                this.state.rows = this.state.rows.filter((row) => row.persisted);
                this.notification.add(_t("Zeilen ohne Menge entfernt."), { type: "info" });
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

    costChange(delta) {
        if (!Number.isFinite(delta)) return _t("Preisvergleich unvollständig");
        if (this.currency.format(Math.abs(delta)) === this.currency.format(0)) {
            return _t("Gesamtkosten unverändert");
        }
        return delta > 0 ? _t("Mehrkosten von %s", this.money(delta))
            : _t("Minderkosten von %s", this.money(-delta));
    }

    get reviewTotal() {
        const cabinets = this.state.review.cabinets.filter((c) =>
            !this.state.selected.length || this.state.selected.includes(c.id));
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

    chooseUsage(item, ev) {
        item.usage = ev.target.value;
    }

    get decisionRows() {
        // Only decisions in the selected cabinets reach the release service.
        return this.state.review.cabinets
            .filter((cab) => this.state.selected.includes(cab.id))
            .flatMap((cab) => (cab.changes || []).filter((item) => item.decision_key)
                .map((item) => ({ cab, item })));
    }

    get missingDecisions() {
        return this.decisionRows.filter(({ item }) => {
            if (item.usage === "project_internal") return false;
            if (item.decision_kind === "quantity") return item.usage !== "project_quantity";
            if (item.decision_kind === "new") return item.usage !== "project_ntg";
            return true;
        }).length;
    }

    get releaseBlocked() {
        return this.state.busy || !this.state.selected.length || this.missingDecisions > 0 ||
            (this.needsConfirmation && !this.state.acknowledge);
    }

    async release() {
        if (this.releaseBlocked) {
            return;
        }
        this.state.busy = true;
        try {
            const decisions = this.decisionRows.map(({ cab, item }) => ({
                bom_id: cab.id, key: item.decision_key, usage: item.usage,
            }));
            const extra = decisions.length ? [decisions] : [];
            const grid = this.state.correction
                ? await this.rpc("correct", this.version, this.state.correction.id,
                    Object.values(this.state.edits), true, this.state.review.token, this.state.acknowledge, ...extra)
                : await this.rpc("release", this.version, this.state.selected,
                    this.state.acknowledge, this.state.review.review_ids, ...extra);
            this.setGrid(grid);
            const pending = this.state.pending.find((p) => p.id === grid.released_package_id);
            if (grid.updated_handover) {
                this.notification.add(_t("Korrektur freigegeben. Die Stückliste im Einkauf wurde aktualisiert."), { type: "success" });
            } else if (pending) {
                await this.openHandover(pending);
            } else {
                this.notification.add(_t("Technisch freigegeben. Die Übergabe erfolgt über die vollständige Gesamtstückliste unter Technik → Stücklistenübersicht."), { type: "success" });
            }
        } finally {
            this.state.busy = false;
        }
    }

    selectHandover(ev) {
        const pending = this.state.pending.find((p) => p.id === Number(ev.target.value));
        ev.target.value = "";
        if (pending) {
            return this.handover(pending);
        }
    }

    async handover(pending) {
        if (this.state.busy || this.state.correction) {
            return;
        }
        if (this.dirty) {
            this.notification.add(_t("Bitte zuerst den offenen Entwurf speichern."), { type: "warning" });
            return;
        }
        this.state.busy = true;
        try {
            await this.openHandover(pending);
        } finally {
            this.state.busy = false;
        }
    }

    async openHandover(pending) {
        const action = await this.rpc("handover", this.version, pending.id);
        await this.action.doAction(action, {
            onClose: async (info) => {
                if (info?.noReload || this.dirty) {
                    return;
                }
                this.state.busy = true;
                try {
                    const grid = await this.rpc("grid");
                    this.setGrid(grid);
                    if (grid.columns.some((c) => c.packageReference === pending.reference && c.purchaseReleased)) {
                        this.notification.add(_t("%s an den Einkauf übergeben.", pending.reference), { type: "success" });
                    }
                } finally {
                    this.state.busy = false;
                }
            },
        });
    }

    async openLists() {
        return this.action.doAction(await this.rpc("lists"));
    }
}

registry.category("actions").add("sab_project.technical_matrix", TechnicalMatrix);
