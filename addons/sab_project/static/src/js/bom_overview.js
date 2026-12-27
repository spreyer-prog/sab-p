/** @odoo-module **/

import { useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { ListRenderer } from "@web/views/list/list_renderer";
import { listView } from "@web/views/list/list_view";

export class SabBomOverviewRenderer extends ListRenderer {
    static recordRowTemplate = "sab_project.BomOverviewRow";

    setup() {
        super.setup();
        this.expandedBoms = useState({});
        this.bomActions = useService("action");
    }

    toggleBom(id) {
        this.expandedBoms[id] = !this.expandedBoms[id];
    }

    openCabinet(child) {
        const form = this.env.config.views.find(([, type]) => type === "form");
        return this.bomActions.doAction({
            type: "ir.actions.act_window",
            name: child.name,
            res_model: "sab.project.bom",
            res_id: child.id,
            views: [form || [false, "form"]],
            context: { create: false },
        });
    }
}
registry.category("views").add("sab_bom_overview", { ...listView, Renderer: SabBomOverviewRenderer });
