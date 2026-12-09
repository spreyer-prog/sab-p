/** @odoo-module **/

import { onWillUnmount, useEffect } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useOwnedDialogs, useService } from "@web/core/utils/hooks";
import { FormController } from "@web/views/form/form_controller";
import { formView } from "@web/views/form/form_view";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";

const WIZARD_MODEL = "sab.supplier.assignment.wizard";
const LINE_MODEL = "sab.supplier.assignment.wizard.line";

function relationId(value) {
    const id = Array.isArray(value) ? value[0] : value?.id;
    return Number.isInteger(id) && id > 0 ? id : false;
}

function missingSupplier(line) {
    return line.resModel === LINE_MODEL && Number.isInteger(line.resId) && line.resId > 0
        && relationId(line.data.odoo_product_id)
        && !relationId(line.data.supplier_id)
        && !relationId(line.data.existing_supplier_product_id);
}

/** Only this wizard opens a supplier list; ordinary form/Many2one views stay intact. */
export class SabSupplierAssignmentFormController extends FormController {
    setup() {
        super.setup();
        this._addSupplierDialog = useOwnedDialogs();
        this._supplierNotification = useService("notification");
        this._supplierAutoOpened = new Set();
        this._supplierPickerRequest = 0;
        this._supplierPickerOpen = false;
        this._supplierPickerDestroyed = false;

        onWillUnmount(() => {
            this._supplierPickerDestroyed = true;
            this._supplierPickerRequest++;
        });
        // These are already saved transients, so FormRenderer's isNew-only
        // autofocus does not apply. Open a real selector after the form mounts.
        useEffect(() => this._tryAutoOpenSupplierPicker(), () => [
            this.model.root,
            this.model.root?.resId,
            this.model.root?.data.state,
            this.model.root?.data.line_ids?.records.length,
        ]);
    }

    _assignmentRecord() {
        const record = this.model.root;
        if (this._supplierPickerDestroyed || this.props.readonly || !record
                || record.resModel !== WIZARD_MODEL || !Number.isInteger(record.resId)
                || record.resId <= 0 || record.data.state !== "assign"
                || record.isInEdition === false || !relationId(record.data.company_id)) {
            return null;
        }
        return record;
    }

    _tryAutoOpenSupplierPicker() {
        const record = this._assignmentRecord();
        if (!record || !record.data.line_ids?.records.length
                || this._supplierAutoOpened.has(record.resId)) {
            return;
        }
        // Consume once even when all visible rows already have a supplier.
        // Cancelling, clearing a value or rerendering must never reopen a modal.
        this._supplierAutoOpened.add(record.resId);
        this._openSupplierPicker();
    }

    _openSupplierPicker({ notifyWhenComplete = false } = {}) {
        const record = this._assignmentRecord();
        if (!record || this._supplierPickerOpen) {
            return false;
        }
        const line = record.data.line_ids?.records.find(missingSupplier);
        if (!line) {
            if (notifyWhenComplete) {
                this._supplierNotification.add(_t(
                    "Auf dieser Tabellenseite fehlt kein Lieferant. Weitere Artikel finden Sie gegebenenfalls auf der nächsten Seite; vorhandene Angaben können Sie direkt in der Tabelle ändern."
                ), { type: "info" });
            }
            return false;
        }

        const wizardId = record.resId;
        const companyId = relationId(record.data.company_id);
        const productId = relationId(line.data.odoo_product_id);
        const lineId = line.resId;
        const unit = line.data.unit;
        const product = line.data.odoo_product_id;
        const productName = (Array.isArray(product) ? product[1] : product.display_name)
            || _t("Artikel");
        const domain = [
            ["active", "=", true],
            ["partner_id", "!=", false],
            ["partner_id.active", "=", true],
            ["partner_id.company_id", "in", [false, companyId]],
        ];
        // Keep ordinary user context and restrict this selection to the source
        // company. The server still enforces access rules and validates apply.
        const context = { ...record.context, allowed_company_ids: [companyId] };
        const request = ++this._supplierPickerRequest;
        const isCurrent = () => this._supplierPickerRequest === request
            && this._assignmentRecord() === record
            && record.resId === wizardId
            && relationId(record.data.company_id) === companyId
            && record.data.line_ids.records.includes(line)
            && line.resId === lineId
            && relationId(line.data.odoo_product_id) === productId
            && line.data.unit === unit
            && missingSupplier(line);

        this._supplierPickerOpen = true;
        this._addSupplierDialog(SelectCreateDialog, {
            resModel: "sab.supplier",
            title: _t("Lieferant auswählen: %s", productName),
            domain,
            context,
            noCreate: true,
            multiSelect: false,
            onSelected: async (ids) => {
                if (!isCurrent() || ids.length !== 1 || !Number.isInteger(ids[0]) || ids[0] <= 0) {
                    return;
                }
                // A supplier can be archived or moved to another company while
                // the list is open. Recheck through the user's ordinary ORM.
                const suppliers = await this.orm.searchRead("sab.supplier",
                    [["id", "=", ids[0]], ...domain], ["display_name"], { context, limit: 1 });
                if (!isCurrent()) {
                    return;
                }
                const supplier = suppliers[0];
                if (!supplier || supplier.id !== ids[0]) {
                    this._supplierNotification.add(_t(
                        "Dieser Lieferant ist nicht mehr verfügbar. Bitte wählen Sie erneut einen gültigen Lieferanten."
                    ), { type: "warning" });
                    return;
                }
                // Odoo 19 Many2one value. Do not save/apply/create here: SKU,
                // price, source material and the explicit order step stay intact.
                await line.update({ supplier_id: { id: supplier.id, display_name: supplier.display_name } });
            },
        }, {
            onClose: () => {
                if (this._supplierPickerRequest === request) {
                    this._supplierPickerOpen = false;
                    this._supplierPickerRequest++;
                }
            },
        });
        return true;
    }

    async beforeExecuteActionButton(clickParams) {
        // The existing server button remains valid without this client view.
        // In assign, reopen the first missing supplier without saving unfinished
        // SKU inputs or accidentally invoking action_apply.
        if (clickParams.name === "action_start_assignment"
                && this.model.root?.resModel === WIZARD_MODEL
                && this.model.root.data.state === "assign") {
            this._openSupplierPicker({ notifyWhenComplete: true });
            return false;
        }
        return super.beforeExecuteActionButton(clickParams);
    }
}

registry.category("views").add("sab_supplier_assignment_form", {
    ...formView,
    Controller: SabSupplierAssignmentFormController,
});
