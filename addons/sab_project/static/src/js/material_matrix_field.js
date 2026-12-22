/** @odoo-module **/

import { Component, markup } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { _t } from "@web/core/l10n/translation";

export function parseMatrixLink(href) {
    const match = /^#sab-matrix\/(technical|technical-add|technical-all|technical-replace|technical-remove|technical-replace-all|technical-remove-all|technical-quantity|technical-quantity-all|purchase-cabinet|purchase|supplier|purchase-details)\/(0|[1-9]\d*)\/((?:odoo|sab):[1-9]\d*:(?:pcs|m|kg|min|h|flat):[01])$/.exec(href || "");
    if (!match) {
        return null;
    }
    const cabinet = Number(match[2]);
    if (!Number.isSafeInteger(cabinet) || ((match[1] === "technical" || match[1] === "technical-add" || match[1] === "technical-replace" || match[1] === "technical-remove" || match[1] === "technical-quantity" || match[1] === "purchase-cabinet") ? cabinet === 0 : cabinet !== 0)) {
        return null;
    }
    if (["technical-replace", "technical-remove", "technical-replace-all", "technical-remove-all", "technical-quantity", "technical-quantity-all"].includes(match[1]) && !match[3].startsWith("odoo:")) {
        return null;
    }
    return [match[1], cabinet, match[3]];
}

export function parseMatrixReviewLink(href) {
    const match = /^#sab-matrix\/review\/([1-9]\d*)$/.exec(href || "");
    const id = match ? Number(match[1]) : 0;
    return Number.isSafeInteger(id) && id > 0 ? id : null;
}

export function parseMatrixHandoverLink(href) {
    const match = /^#sab-matrix\/handover\/([1-9]\d*)$/.exec(href || "");
    const id = match ? Number(match[1]) : 0;
    return Number.isSafeInteger(id) && id > 0 ? id : null;
}

export class SabMaterialMatrixField extends Component {
    static template = "sab_project.SabMaterialMatrixField";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.pending = false;
    }

    get content() {
        // Only used on the two sanitized, server-computed matrix HTML fields.
        return markup(this.props.record.data[this.props.name] || "");
    }

    async onClick(event) {
        const anchor = event.target.closest("a");
        if (!anchor) {
            return;
        }
        const href = anchor.getAttribute("href");
        const args = parseMatrixLink(href);
        const reviewCabinet = parseMatrixReviewLink(href);
        const handoverCabinet = parseMatrixHandoverLink(href);
        const record = this.props.record;
        if (!args && !reviewCabinet && !handoverCabinet) {
            return;
        }
        event.preventDefault();
        event.stopPropagation();
        if ((reviewCabinet || handoverCabinet || ["technical-replace", "technical-remove", "technical-replace-all", "technical-remove-all", "technical-quantity", "technical-quantity-all"].includes(args?.[0])) && record.resModel !== "sale.order") {
            return;
        }
        if (!record.resId || this.pending) {
            return;
        }
        this.pending = true;
        try {
            if (await record.isDirty()) {
                this.notification.add(_t("Bitte zuerst die offenen Formularänderungen speichern oder verwerfen."), { type: "warning" });
                return;
            }
            const result = reviewCabinet
                ? await this.orm.call(record.resModel, "action_sab_matrix_review", [[record.resId], reviewCabinet])
                : handoverCabinet
                    ? await this.orm.call(record.resModel, "action_sab_matrix_handover", [[record.resId], handoverCabinet])
                    : await this.orm.call(record.resModel, "action_sab_matrix_cell", [[record.resId], ...args]);
            await this.action.doAction(result, {
                onClose: async () => {
                    // A closed editor must show committed costs, quantities and
                    // links again, not a stale HTML snapshot.
                    if (record.model.root === record && !(await record.isDirty())) {
                        await record.model.load();
                    }
                },
            });
        } finally {
            this.pending = false;
        }
    }
}

registry.category("fields").add("sab_material_matrix", {
    component: SabMaterialMatrixField,
    supportedTypes: ["html"],
});
