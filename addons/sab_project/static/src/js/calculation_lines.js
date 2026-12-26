/** @odoo-module **/
import { registry } from "@web/core/registry";
import { ListRenderer } from "@web/views/list/list_renderer";
import { X2ManyField, x2ManyField } from "@web/views/fields/x2many/x2many_field";

const CABINET_INPUTS = new Set(["lv_position", "description"]);

export class SabCalculationListRenderer extends ListRenderer {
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
