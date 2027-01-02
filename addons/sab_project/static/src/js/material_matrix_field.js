/** @odoo-module **/

import { Component, markup, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { standardFieldProps } from "@web/views/fields/standard_field_props";
import { _t } from "@web/core/l10n/translation";

export function parseMatrixLink(href) {
    const match = /^#sab-matrix\/(technical|technical-add|technical-all|technical-replace|technical-remove|technical-replace-all|technical-remove-all|technical-quantity|technical-quantity-all|purchase-cabinet|supplier-cabinet|purchase|supplier|purchase-details)\/(0|[1-9]\d*)\/((?:odoo|sab):[1-9]\d*:(?:pcs|m|kg|min|h|flat):[01])$/.exec(href || "");
    if (!match) {
        return null;
    }
    const cabinet = Number(match[2]);
    if (!Number.isSafeInteger(cabinet) || ((match[1] === "technical" || match[1] === "technical-add" || match[1] === "technical-replace" || match[1] === "technical-remove" || match[1] === "technical-quantity" || match[1] === "purchase-cabinet" || match[1] === "supplier-cabinet") ? cabinet === 0 : cabinet !== 0)) {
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

export function parseMatrixAddLink(href) {
    const match = /^#sab-matrix\/add\/([1-9]\d*)$/.exec(href || "");
    const id = match ? Number(match[1]) : 0;
    return Number.isSafeInteger(id) && id > 0 ? id : null;
}

function matrixText(value) {
    return String(value ?? "").normalize("NFKC").toLocaleLowerCase("de-DE").trim();
}

function matrixQuantity(value) {
    const text = String(value ?? "").trim().replace(",", ".");
    return /^-?\d+(?:\.\d+)?$/.test(text) && Number.isFinite(Number(text)) ? Number(text) : null;
}

export function matrixRowMatches(cells, query, mode) {
    const fields = ["Artikel", "Artikelnummer", "LV / NTG", "BMK", "Lieferant", "Bestellung", "Bemerkung"];
    const searchable = fields.map(field => matrixText(cells[field])).join(" ");
    if (!matrixText(query).split(/\s+/).every(token => searchable.includes(token))) {
        return false;
    }
    if (mode === "all") {
        return true;
    }
    if (!(matrixQuantity(cells.Gesamtmenge) > 0)) {
        return false; // reference-only rows remain available in the full matrix
    }
    if (mode === "active") {
        return true;
    }
    if (mode === "cost") {
        return matrixText(cells["Aktueller EK"]) === "nicht erfasst";
    }
    // These are view filters, never approval or stock calculations.
    if (!("Fehlmenge" in cells)) {
        return true;
    }
    const shortage = matrixQuantity(cells.Fehlmenge);
    if (mode === "shortage") {
        return shortage !== null && shortage > 0;
    }
    if (mode === "unclear") {
        return ["nicht erfasst", "mengenprüfung erforderlich"].includes(matrixText(cells.Fehlmenge));
    }
    if (mode === "supplier") {
        const supplier = matrixText(cells.Lieferant);
        return !supplier || supplier === "–" || /nicht zugeordnet|nicht erfasst|lieferant zuordnen|lieferant nicht auswählbar/.test(supplier);
    }
    if (mode === "signal") {
        const signal = matrixText(cells["Artikel-Ampel"]);
        return !signal || signal === "–" || signal === "nicht erfasst" || /^(rot|gelb)(\s|$)/.test(signal);
    }
    return true;
}

export function filterMatrixTables(root, query, mode) {
    const tables = Array.from(root.querySelectorAll(".sab_material_matrix_table"));
    let total = 0;
    let visible = 0;
    let procurement = false;
    for (const table of tables) {
        const headers = Array.from(table.querySelectorAll(":scope > thead > tr > th"), th => th.textContent.trim());
        const hasProcurement = headers[12] === "Artikelnummer" && headers[13] === "Lieferant"
            && headers[15] === "Fehlmenge" && headers[16] === "Bestellung" && headers[17] === "Artikel-Ampel";
        procurement ||= hasProcurement;
        const technical = table.classList?.contains("sab_technical_summary");
        const fixedHeaders = headers.slice(0, technical ? 5 : (hasProcurement ? 26 : 15));
        for (const row of table.querySelectorAll(":scope > tbody > tr")) {
            // Cabinet labels are user-defined and may equal a fixed heading.
            // Only the first occurrence of each header is used for filtering.
            const cells = Object.create(null);
            Array.from(row.cells).forEach((cell, index) => {
                if (fixedHeaders[index] !== undefined && !(fixedHeaders[index] in cells)) {
                    cells[fixedHeaders[index]] = cell.textContent;
                }
            });
            row.hidden = !matrixRowMatches(cells, query, mode);
            total += 1;
            if (!row.hidden) {
                visible += 1;
            }
        }
    }
    return { hasMatrix: tables.length > 0, procurement, total, visible };
}

export class SabMaterialMatrixField extends Component {
    static template = "sab_project.SabMaterialMatrixField";
    static props = { ...standardFieldProps };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");
        this.pending = false;
        this.filter = useState({ query: "", mode: "all", details: false });
    }

    get content() {
        // Only used on the two sanitized, server-computed matrix HTML fields.
        return markup(this.props.record.data[this.props.name] || "");
    }

    get matrixDisplay() {
        const raw = this.props.record.data[this.props.name] || "";
        // Parse the already-sanitized HTML into an inert template. The original
        // field, all quantities, approval actions and export data remain intact.
        const template = document.createElement("template");
        template.innerHTML = raw;
        const stats = filterMatrixTables(template.content, this.filter.query, this.filter.mode);
        const technical = this.props.name === "sab_technical_summary";
        const purchasing = this.props.name === "sab_material_summary" && stats.procurement;
        if (purchasing && !this.filter.details) {
            // Only project the visible package. Searches still see all fields,
            // the stored comparison, links and exports remain untouched.
            const table = template.content.querySelector(".sab_material_matrix_table");
            const headers = Array.from(table.tHead.rows[0].cells, (th) => th.textContent.trim());
            const show = new Set(["Pos.", "Artikel", "Einheit", "Gesamtmenge", "Angebots-EK",
                "Aktueller EK", "Δ Angebot", "Lieferant"]);
            if (Array.from(table.tBodies[0].rows).some((row) => row.cells[3].textContent.trim())) {
                show.add("Optional");
            }
            // Cabinet labels after BMK may deliberately repeat a fixed heading.
            const fixed = headers.indexOf("BMK") + 1;
            if (fixed === 26) {
                const hidden = headers.slice(0, fixed).map((label) => !show.has(label));
                for (const row of table.rows) {
                    hidden.forEach((hide, i) => { row.cells[i].hidden = hide; });
                }
                const wrapper = table.closest(".sab_material_matrix_scroll");
                if (wrapper) {
                    template.content.replaceChildren(wrapper);
                }
            }
        }
        return { ...stats, technical, purchasing, content: markup(template.innerHTML) };
    }

    onFilterKeydown(event) {
        if (event.key === "Enter") {
            event.preventDefault();
            event.stopPropagation();
        }
    }

    clearFilters() {
        this.filter.query = "";
        this.filter.mode = "all";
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
        const addCabinet = parseMatrixAddLink(href);
        const record = this.props.record;
        if (!args && !reviewCabinet && !handoverCabinet && !addCabinet) {
            return;
        }
        event.preventDefault();
        event.stopPropagation();
        if ((addCabinet || args?.[0] === "supplier-cabinet") && record.resModel !== "project.project") {
            return;
        }
        if (record.resModel === "project.project" && args &&
            !["technical", "technical-replace", "technical-remove", "technical-quantity", "purchase-cabinet", "supplier-cabinet", "purchase", "supplier", "purchase-details"].includes(args[0])) {
            return;
        }
        if ((reviewCabinet || handoverCabinet || ["technical-replace", "technical-remove", "technical-replace-all", "technical-remove-all", "technical-quantity", "technical-quantity-all"].includes(args?.[0])) && !["sale.order", "project.project"].includes(record.resModel)) {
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
            const result = addCabinet
                ? await this.orm.call(record.resModel, "action_sab_matrix_add_for_cabinet", [[record.resId], addCabinet])
                : reviewCabinet
                ? await this.orm.call(record.resModel, "action_sab_matrix_review", [[record.resId], reviewCabinet])
                : handoverCabinet
                    ? await this.orm.call(record.resModel, "action_sab_matrix_handover", [[record.resId], handoverCabinet])
                    : await this.orm.call(record.resModel, "action_sab_matrix_cell", [[record.resId], ...args]);
            await this.action.doAction(result, {
                onClose: async (closeInfo) => {
                    // Handover navigates to the new package. Odoo waits for
                    // this callback before removing the dialog, but a reload
                    // on the outgoing form may never settle after unmount.
                    if (closeInfo?.noReload) {
                        return;
                    }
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
