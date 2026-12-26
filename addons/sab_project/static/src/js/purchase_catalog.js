/** @odoo-module **/

import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { useOwnedDialogs } from "@web/core/utils/hooks";
import { Many2OneField, buildM2OFieldDescription } from "@web/views/fields/many2one/many2one_field";
import { SelectCreateDialog } from "@web/views/view_dialogs/select_create_dialog";

class PurchaseCatalogField extends Many2OneField {
    static template = "sab_project.PurchaseCatalogField";

    setup() {
        this.addDialog = useOwnedDialogs();
    }

    openCatalog() {
        if (this.props.readonly || this.opened) {
            return;
        }
        const { relation, context, domain, update } = this.m2oProps;
        const record = this.props.record;
        this.opened = true;
        this.addDialog(SelectCreateDialog, {
            title: _t("Produktdatenbank"),
            resModel: relation,
            context,
            domain: domain(),
            noCreate: true,
            multiSelect: false,
            noContentHelp: _t("Keine passenden Produkte gefunden. Bitte die Suchbegriffe oder Filter prüfen."),
            onSelected: (ids) => {
                if (this.props.readonly || this.props.record !== record || ids.length !== 1) {
                    return;
                }
                // Odoo resolves display_name and runs the wizard onchange without saving it.
                return update({ id: ids[0] });
            },
        }, { onClose: () => { this.opened = false; } });
    }

    clearCatalog() {
        if (!this.props.readonly) {
            return this.m2oProps.update(false);
        }
    }
}

registry.category("fields").add("sab_purchase_catalog", buildM2OFieldDescription(PurchaseCatalogField));
