/** @odoo-module **/
import { Component, useChildSubEnv, useState } from "@odoo/owl";
import { makeContext } from "@web/core/context";
import { Dialog } from "@web/core/dialog/dialog";
import { registry } from "@web/core/registry";
import { useOwnedDialogs } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { ListRenderer } from "@web/views/list/list_renderer";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";

const CABINET_INPUTS = new Set(["lv_position", "description"]);
const HEADING_LABELS = new Map([
    ["cabinet", "Schaltschrankname"], ["section", "Bauteil"], ["info", "Infotext"],
]);

const FREE_INPUTS = [
    ["quantity", "Menge", 3],
    ["sab_free_ek", "Netto-EK je Einheit", 4],
    ["sab_free_minutes", "Minuten je Einheit", 2],
    ["sab_free_space", "Platzeinheiten je Einheit", 2],
];

export function freePositionValues(state, factors) {
    const description = state.description.trim();
    if (!description) throw new Error("Bitte einen Angebotstext eingeben.");
    const mode = state.sab_free_mode;
    if (mode !== "standard" && !(factors[mode] > 0)) {
        throw new Error("Bitte einen gültigen Handelsfaktor auswählen.");
    }
    const values = { description, sab_free_mode: mode };
    for (const [field, label, decimals] of FREE_INPUTS) {
        const raw = state[field].trim().replace(",", ".");
        if (!/^\d+(?:\.\d+)?$/.test(raw) || (raw.split(".")[1] || "").length > decimals
                || !Number.isFinite(Number(raw))) {
            throw new Error(`${label} bitte als positive Zahl oder 0 mit maximal ${decimals} Nachkommastellen eingeben.`);
        }
        values[field] = Number(raw);
    }
    if (!values.quantity) throw new Error("Die Menge muss größer als 0 sein.");
    return values;
}

export class SabFreePositionDialog extends Component {
    static template = "sab_project.FreePositionDialog";
    static components = { Dialog };
    static props = { close: Function, initial: Object, factors: Object, apply: Function };

    setup() {
        const data = this.props.initial;
        this.inputs = FREE_INPUTS;
        const numbers = {};
        for (const [field] of FREE_INPUTS) {
            const fallback = field === "quantity" ? 1 : field === "sab_free_ek" ? "" : 0;
            numbers[field] = String(data[field] ?? fallback).replace(".", ",");
        }
        this.state = useState({
            ...numbers, description: data.description || "", sab_free_mode: data.sab_free_mode || "standard",
            busy: false, error: "",
        });
        const percent = new Intl.NumberFormat("de-DE", {
            style: "percent", maximumFractionDigits: 4, signDisplay: "exceptZero",
        });
        this.modes = [{ id: "standard", label: "Normale Kalkulation" }];
        for (const [id, factor] of Object.entries(this.props.factors)) {
            this.modes.push({ id, label: factor > 0 ? percent.format(factor - 1) : "nicht hinterlegt", disabled: !(factor > 0) });
        }
    }

    async confirm() {
        if (this.state.busy) return;
        this.state.busy = true;
        this.state.error = "";
        try {
            await this.props.apply(freePositionValues(this.state, this.props.factors));
            this.props.close();
        } catch (error) {
            this.state.error = error.data?.message || error.message || "Die Position konnte nicht übernommen werden.";
        } finally {
            this.state.busy = false;
        }
    }
}

class SabFreeEditor extends Component {
    static template = "sab_project.FreeEditor";
    static props = { ...standardFieldProps };
}
registry.category("fields").add("sab_free_editor", {
    component: SabFreeEditor, supportedTypes: ["boolean"],
});

export class SabCalculationListRenderer extends ListRenderer {
    setup() {
        super.setup();
        useChildSubEnv({ sabFocusQuantity: row => this.focusQuantity(row) });
    }

    focusQuantity(row) {
        const record = this.editedRecord;
        if (!record || record.id !== row.id || record.data.line_type !== "item"
            || record.data.sab_free_position || this.props.readonly || this.isRecordReadonly(record)) return;
        const column = this.getColumns(record).find(col => col.name === "quantity");
        if (column && !this.evalInvisible(column.invisible, record) && !this.isCellReadonly(column, record)) {
            this.focusCell(column);
        }
    }

    getActiveColumns() {
        // The three amounts are mutually exclusive. Keep their original monetary
        // fields, but use one slot so the article can take all spare width.
        const columns = super.getActiveColumns();
        this.lineFields = new Map(this.allColumns.map(col => [col.name, col]));
        const hasTotal = columns.some(col => col.name === "recommended_net_price");
        return columns
            .filter(col => !hasTotal || !["cabinet_total", "section_total"].includes(col.name))
            .map(col => col.name === "calculation_item_id"
                ? { ...col, field: { ...col.field, listViewWidth: [360] } }
                : col);
    }

    getColumns(record) {
        const columns = super.getColumns(record);
        const kind = record.data.line_type;
        const description = this.lineFields.get("description");
        const article = columns.find(col => col.name === "calculation_item_id");
        if (!description || !article) return columns;

        if (kind === "item" && record.data.sab_free_position) {
            const editor = this.lineFields.get("sab_free_position");
            return columns.map(col => {
                if (col === article) return editor;
                if (col === description) return { ...col, invisible: "True" };
                return col;
            });
        }

        // When the product column is hidden (e.g. LV), keep direct products
        // identifiable even if they have no linked calculation item.
        const productOnly = kind === "item" && !record.data.calculation_item_id
            && record.data.odoo_product_id && !columns.some(col => col.name === "odoo_product_id");
        if (productOnly && !columns.includes(description)) {
            return columns.map(col => {
                if (col !== article) return col;
                if (!record.isInEdition) return description;
                return { ...col, attrs: { ...col.attrs, placeholder: record.data.description || "" } };
            });
        }
        if (!HEADING_LABELS.has(kind)) return columns;
        const total = this.lineFields.get(kind + "_total");
        return columns.map(col => {
            // The description is mandatory in the cabinet header, independently
            // of the optional item text column. Never render its input twice.
            if (col === article) {
                return { ...description, attrs: { ...description.attrs, placeholder: HEADING_LABELS.get(kind) } };
            }
            if (col === description) return article; // invisible for non-items
            if (total && col.name === "recommended_net_price") return total;
            return col;
        });
    }

    focusCell(column, forward = true) {
        // Odoo looks up editable fields in the header columns, not getColumns().
        // Use the corresponding row fields just for the synchronous focus call.
        const headers = this.columns;
        try {
            if (this.editedRecord) this.columns = this.getColumns(this.editedRecord);
            return super.focusCell(column, forward);
        } finally {
            this.columns = headers;
        }
    }

    getRowClass(record) {
        const base = super.getRowClass(record);
        if (record.data.line_type === "cabinet") {
            return `${base} o_sab_cabinet`;
        }
        if (record.data.line_type === "cabinet_end") {
            return `${base} o_sab_cabinet_end`;
        }
        return base;
    }

    isCellReadonly(column, record) {
        const kind = record.data.line_type;
        if (record.data.sab_free_position && !this.env.canEditSabFree(record)) return true;
        if (kind === "cabinet_end" || (kind === "cabinet" && !CABINET_INPUTS.has(column.name))) {
            return true;
        }
        // Keep field modifiers and the order's existing release/access locks.
        return super.isCellReadonly(column, record);
    }

    getCellClass(column, record) {
        const base = super.getCellClass(column, record);
        const editable = column.type === "field"
            && !["handle", "sab_position_picker"].includes(column.widget)
            && !this.props.readonly && !this.isRecordReadonly(record)
            && !this.isCellReadonly(column, record)
            && !this.evalInvisible(column.invisible, record);
        // A cell is visibly editable before the user selects its row, too.
        return editable ? `${base} o_sab_calculation_input` : base;
    }
}

export class SabCalculationLinesField extends X2ManyField {
    static components = {
        ...X2ManyField.components,
        ListRenderer: SabCalculationListRenderer,
    };

    setup() {
        super.setup();
        this.addDialog = useOwnedDialogs();
        // A non-selected row is read-only to the standard field widget even
        // when the quotation is editable. Check the owning list's rights.
        useChildSubEnv({
            canEditSabFree: row => this.canEditFree(row),
            editSabFree: row => this.openFree(row),
        });
    }

    canEditFree(row) {
        const order = this.props.record.data;
        if (this.props.readonly || !this.props.record.isInEdition || !["draft", "sent"].includes(order.state)
                || order.sab_offer_release_state === "released" || order.sab_purchase_ntg_approved_at
                || order.sab_purchase_ntg_review) return false;
        return row ? this.activeActions.write && this.activeActions.edit !== false
            && row.data.sab_free_position && !row.data.sab_project_price_bound
            && !row.data.sab_purchase_ntg_material_line_id : this.canCreate;
    }

    onAdd(params = {}) {
        const context = makeContext([this.props.context, params.context]);
        if (!context.default_sab_free_position) return super.onAdd(params);
        return this.openFree(null, context);
    }

    async openFree(row, context) {
        if (this.freeOpen || !this.canEditFree(row)) return;
        this.freeOpen = true;
        try {
            if (!await this.list.leaveEditMode({ canAbandon: false })) {
                this.freeOpen = false;
                return;
            }
            const factors = {};
            for (let i = 1; i <= 6; i++) factors["H" + i] = this.props.record.data["sab_trade_factor_" + i];
            this.addDialog(SabFreePositionDialog, {
                initial: row?.data || {}, factors,
                apply: async values => {
                    if (!this.canEditFree(row) || (row && !this.list.records.includes(row))) {
                        throw new Error("Die Position ist nicht mehr bearbeitbar.");
                    }
                    if (row) return row.update(values);
                    // Keep the new row in the form cache. An explicit update
                    // also prevents Odoo discarding a defaults-only line.
                    const created = await this.list.addNewRecord({ context, mode: "edit", position: "bottom" });
                    try {
                        await created.update(values);
                    } catch (error) {
                        await this.list.delete(created);
                        throw error;
                    }
                },
            }, { onClose: () => { this.freeOpen = false; } });
        } catch (error) {
            this.freeOpen = false;
            throw error;
        }
    }
}

registry.category("fields").add("sab_calculation_lines", {
    ...x2ManyField,
    component: SabCalculationLinesField,
    additionalClasses: [...(x2ManyField.additionalClasses || []), "o_field_one2many"],
});
