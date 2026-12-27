/** @odoo-module **/
import { registry } from "@web/core/registry";
import { ListRenderer } from "@web/views/list/list_renderer";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";

const CABINET_INPUTS = new Set(["lv_position", "description"]);
const HEADING_LABELS = new Map([
    ["cabinet", "Schaltschrankname"], ["section", "Bauteil"], ["info", "Infotext"],
]);

export class SabCalculationListRenderer extends ListRenderer {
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
}

registry.category("fields").add("sab_calculation_lines", {
    ...x2ManyField,
    component: SabCalculationLinesField,
    additionalClasses: [...(x2ManyField.additionalClasses || []), "o_field_one2many"],
});
