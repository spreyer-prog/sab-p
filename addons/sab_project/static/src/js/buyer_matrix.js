/** @odoo-module **/

import { registry } from "@web/core/registry";
import { _t } from "@web/core/l10n/translation";
import { TechnicalMatrix, TechnicalRow } from "./technical_matrix";
import { HoldToUnlock } from "./hold_to_unlock";

const displayPrice = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 4, useGrouping: false });

export function buyerPrice(text) {
    const value = text.trim();
    if (!/^\d+(?:[,.]\d{1,4})?$/.test(value)) {
        return null;
    }
    const number = Number(value.replace(",", "."));
    return number < 1e12 ? number : null;
}

class BuyerRow extends TechnicalRow {
    purchasing = true;
    static components = { HoldToUnlock };
    static props = [...TechnicalRow.props, "onArticle", "money", "unitPrice", "editing", "dirty"];

    get activeCell() {
        return this.props.row.cells.find(cell => cell.editable);
    }

    get removing() {
        return Boolean(this.props.row.previous);
    }

    get unlockable() {
        return !this.props.editing && this.props.row.choices.length > 0;
    }

    get removalLabel() {
        if (this.props.row.locked) {
            return this.props.row.cells.find(cell => cell.column.editable)?.lines[0].lockedReason
                || _t("Gesperrte Position");
        }
        return this.removing ? _t("Entfernen rückgängig machen") : _t("Aus dem geöffneten Verteiler entfernen");
    }

    input(cell, line, ev) {
        super.input(cell, line, ev);
        // An existing article can be assigned here for the first time.
        if (!line.id && this.props.row.persisted) this.props.row.locked = line.value === 0;
    }

    usageInput(cell, line, ev) {
        line.usage = ev.target.value;
        this.props.onEdit(this.props.row.key, cell.column.id, line);
    }

    get rates() {
        const lines = this.props.row.cells.flatMap(cell => cell.lines).filter(line => line.value > 0);
        return [...new Set(lines.map(line => line.ek || null))];
    }

    get priceLabel() {
        const rates = this.rates;
        if (rates.length > 1) {
            return _t("je Verteiler");
        }
        return this.props.unitPrice(rates[0]);
    }

    cellPrice(cell) {
        return cell.lines.filter(l => l.value > 0).map(l => this.props.unitPrice(l.ek || null)).join(" / ");
    }

    priceInput(cell, line, ev) {
        line.priceText = ev.target.value;
        line.ek = buyerPrice(line.priceText);
        this.props.onEdit(this.props.row.key, cell.column.id, line);
    }

    get currentCost() {
        const row = this.props.row;
        if (!this.props.editing) {
            return row.current;
        }
        let total = 0;
        for (const cell of row.cells) {
            for (const line of cell.lines) {
                if (line.value === 0) {
                    continue;
                }
                if (line.value === null || !line.ek) {
                    return null;
                }
                total += line.value * line.ek;
            }
        }
        return total;
    }
}

export class BuyerMatrix extends TechnicalMatrix {
    purchasing = true;
    static components = { TechnicalRow: BuyerRow, HoldToUnlock };

    rowOptions() {
        return {
            editing: Boolean(this.state.correction), dirty: this.dirty,
            money: this.money.bind(this), unitPrice: this.unitPrice.bind(this),
            onArticle: this.editArticle.bind(this),
        };
    }

    rpc(method, ...args) {
        return this.orm.call("sab.project.bom", "action_sab_buyer_" + method, [this.ids, ...args]);
    }

    setGrid(grid, correction = null) {
        super.setGrid(grid, correction);
        this.currency = new Intl.NumberFormat("de-DE", { style: "currency", currency: grid.currency });
        this.unitCurrency = new Intl.NumberFormat("de-DE", {
            style: "currency", currency: grid.currency, maximumFractionDigits: 4,
        });
        this.state.reason = "";
        this.state.acknowledge = false;
        this.state.scope = grid;
        for (const row of this.state.rows) {
            row.choices = [];
            for (const cell of row.cells) {
                const allowed = cell.lines.every(l => l.id
                    ? !correction?.additionsOnly && l.editable
                    : row.can_add && cell.column.can_add);
                cell.editable = Boolean(cell.editable && allowed);
                if (allowed && cell.column.correctable && cell.lines[0].id) {
                    row.choices.push(cell.column);
                }
                for (const line of cell.lines) {
                    if (!line.id && cell.editable) {
                        this.prepareAddition(line, row.article_id, row.article_price, row.supplier);
                    } else {
                        line.ek = line.price;
                        line.priceText = line.id ? displayPrice.format(line.price) : "";
                    }
                }
            }
            row.locked = !row.cells.some(cell => cell.editable && cell.lines[0].id);
        }
    }

    prepareAddition(line, article, price, supplier) {
        Object.assign(line, { article, price, ek: price, supplier,
            priceText: Number.isFinite(price) ? displayPrice.format(price) : "", usage: "" });
    }

    selectAddition(ev) {
        const column = this.state.columns.find(c => c.id === Number(ev.target.value));
        if (!column?.can_add || !column.correctable || this.state.correction || this.state.busy) return;
        // Short path for adding material even when every existing line is protected.
        // Editing existing allocations still requires the regular hold-to-unlock.
        this.setGrid(this.savedGrid, { ...column, additionsOnly: true });
    }

    add(match) {
        const col = this.state.correction;
        if (this.state.busy || !col?.can_add) {
            return;
        }
        let row = this.state.rows.find(item => item.key === match.key);
        if (!row) {
            super.add({ ...match, offer_unit: null, current: 0, choices: [], can_add: true });
            row = this.state.rows.at(-1);
        }
        const cell = row.cells.find(item => item.column.id === col.id);
        const line = cell.lines[0];
        if (line.id && !cell.editable) {
            this.notification.add(line.lockedReason || _t("Artikel bereits vorhanden. Für Mengenänderungen den Verteiler über das Schloss öffnen."), { type: "warning" });
            this.cancelPendingRowFocus();
            this.search("");
            return;
        }
        if (line.id || line.value) {
            this.notification.add(_t("Artikel bereits vorhanden. Menge in der vorhandenen Zeile bearbeiten."), { type: "info" });
            this.cancelPendingRowFocus();
        } else {
            cell.editable = true;
            row.locked = false;
            this.prepareAddition(line, match.article_id, match.price, match.supplier);
            this.state.focusKey = row.key;
        }
        this.search("");
    }

    removeRow(row) {
        if (this.state.busy || !this.state.correction) {
            return;
        }
        const cell = row.cells.find(item => item.editable);
        if (!cell) {
            return;
        }
        if (!row.persisted) {
            delete this.state.edits[JSON.stringify([row.key, cell.column.id, 0])];
            this.state.rows = this.state.rows.filter(item => item.key !== row.key);
            return;
        }
        if (!cell.lines[0].id) {
            // Only discard this new assignment. Other cabinets keep their article.
            const line = cell.lines[0];
            Object.assign(line, { value: 0, text: "", usage: "" });
            this.onEdit(row.key, cell.column.id, line);
            row.locked = true;
            return;
        }
        const previous = row.previous;
        row.previous = previous ? null : cell.lines.map(l => ({ value: l.value, text: l.text }));
        cell.lines.forEach((line, i) => {
            Object.assign(line, previous ? previous[i] : { value: 0, text: "" });
            this.onEdit(row.key, cell.column.id, line);
        });
    }

    unlockRow(row) {
        if (row.choices.length === 1) {
            this.unlock(row.choices[0], row.key);
        } else {
            this.state.choices = row.choices;
            this.state.choiceKey = row.key;
        }
    }

    unlock(column, key = null) {
        if (!column.correctable || this.state.correction || this.state.busy) {
            return;
        }
        this.setGrid(this.savedGrid, column);
        this.state.focusKey = key;
    }

    onEdit(key, bomId, line) {
        const id = JSON.stringify([key, bomId, line.id]);
        if (line.value === line.qty && (!line.id || line.ek === line.price)) {
            delete this.state.edits[id];
        } else {
            this.state.edits[id] = { key, bom_id: bomId, line_id: line.id, qty: line.value,
                price: line.value === 0 ? line.price : line.ek,
                ...(!line.id ? { article_id: line.article, usage: line.usage } : {}) };
        }
    }

    unitPrice(value) {
        return Number.isFinite(value) ? this.unitCurrency.format(value) : "–";
    }

    money(value) {
        return Number.isFinite(value) ? this.currency.format(value) : "–";
    }

    difference(current, reference) {
        return this.money(Number.isFinite(current) && Number.isFinite(reference) ? current - reference : null);
    }

    async review() {
        if (this.state.busy || !this.dirty) {
            return;
        }
        const changes = Object.values(this.state.edits);
        if (this.state.rows.some(row => !row.persisted && !row.cells.some(cell => cell.lines.some(l => l.value > 0)))) {
            this.notification.add(_t("Bei neuen Artikeln eine Menge eingeben oder die Zeile entfernen."), { type: "warning" });
            return;
        }
        if (changes.some(c => !c.line_id && !c.usage)) {
            this.notification.add(_t("Bitte bei Zusatzmaterial interne Mehrkosten oder Nachtrag auswählen."), { type: "warning" });
            return;
        }
        if (changes.some(c => c.qty === null || c.price === null)) {
            this.notification.add(_t("Bitte die markierten Mengen und Preise prüfen."), { type: "warning" });
            return;
        }
        this.state.busy = true;
        try {
            this.state.acknowledge = false;
            this.state.review = await this.rpc("review", this.version, this.state.correction.id, changes);
        } finally {
            this.state.busy = false;
        }
    }

    get decisionRows() {
        const cab = this.state.review.cabinet;
        return cab.changes.filter(item => item.decision_key).map(item => ({ cab, item }));
    }

    async apply() {
        if (this.state.busy || !this.state.acknowledge || !this.state.reason.trim() || this.missingDecisions) {
            return;
        }
        this.state.busy = true;
        try {
            const decisions = this.decisionRows.map(({ cab, item }) => ({
                bom_id: cab.id, key: item.decision_key, usage: item.usage,
            }));
            this.setGrid(await this.rpc("apply", this.version, this.state.correction.id,
                Object.values(this.state.edits), this.state.review.token, this.state.reason, true, decisions));
            const drafts = this.state.scope.applied_drafts || [];
            const message = drafts.length
                ? _t("Kosten freigegeben. Stücklisten und Bestellentwürfe aktualisiert (%s). Kein Versand.", drafts.join(", "))
                : _t("Kosten freigegeben. Einzelstückliste und Gesamtstückliste sind aktualisiert.");
            if (this.state.scope.pending_extras) {
                this.notification.add(message + " " + _t("Für offenes Zusatzmaterial bitte die Bestellung vorbereiten."),
                    { type: "warning" });
            } else {
                this.notification.add(message, { type: "success" });
            }
        } finally {
            this.state.busy = false;
        }
    }

    async open(method, key = null) {
        if (this.state.busy || this.dirty) {
            return;
        }
        this.state.busy = true;
        let action;
        try {
            if (method === "article") {
                action = await this.orm.call("sab.project.bom", "action_sab_matrix_cell",
                    [this.ids, "purchase-cabinet", this.state.correction.id, key]);
            } else {
                action = await this.orm.call("sab.project.bom", method, [this.ids],
                    { context: { sab_open_procurement_matrix: true } });
            }
        } finally {
            this.state.busy = false;
        }
        // Direct ORM calls skip Odoo's call_button view generation. Keep explicit
        // views intact and handle older actions with only view_mode and view_id.
        if (action?.type === "ir.actions.act_window" && !action.views?.length && action.view_mode) {
            const id = Array.isArray(action.view_id) ? action.view_id[0] : action.view_id;
            const modes = action.view_mode.split(",");
            action.views = modes.map(mode => [modes.length === 1 ? id || false : false, mode.trim()]);
        }
        if (action?.type === "ir.actions.act_window" && action.target === "new") {
            await this.action.doAction(action, { onClose: async (info) => {
                if (!info?.noReload) {
                    this.setGrid(await this.rpc("grid"));
                }
            } });
        } else if (action) {
            await this.action.doAction(action);
        }
    }

    editArticle(row) {
        return this.open("article", row.key);
    }
}

registry.category("actions").add("sab_project.buyer_matrix", BuyerMatrix);
