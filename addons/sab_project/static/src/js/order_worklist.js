/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

export class SabProcurementWorklist extends Component {
    static template = "sab_project.ProcurementWorklist";
    static props = { context: Object };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ rows: [], total: 0, offset: 0, page_size: 20,
            loading: true, error: false, opening: false });
        this.generation = 0;
        this.active = false;
        onMounted(() => {
            this.active = true;
            this.refresh();
            this.timer = setInterval(() => {
                if (!this.state.loading && !this.state.opening) {
                    this.refresh(this.state.offset, false);
                }
            }, 30000);
        });
        onWillUnmount(() => {
            this.active = false;
            this.generation++;
            clearInterval(this.timer);
        });
    }

    async refresh(offset = this.state.offset, foreground = true) {
        const generation = ++this.generation;
        if (foreground) this.state.loading = true;
        try {
            const result = await this.orm.call("purchase.order", "sab_procurement_worklist", [offset],
                { context: this.props.context });
            if (this.active && generation === this.generation) {
                Object.assign(this.state, result, { error: false });
            }
        } catch {
            if (this.active && generation === this.generation) {
                Object.assign(this.state, { rows: [], total: 0, error: true });
            }
        } finally {
            if (this.active && generation === this.generation) this.state.loading = false;
        }
    }

    dateLabel(value) {
        return value ? formatDateTime(deserializeDateTime(value)) : "–";
    }

    previousPage() { return this.refresh(Math.max(0, this.state.offset - this.state.page_size)); }
    nextPage() { return this.refresh(this.state.offset + this.state.page_size); }

    async openAction(id, method, context = {}) {
        if (this.state.opening) return;
        this.state.opening = true;
        try {
            const action = await this.orm.call("sab.project.bom", method, [[id]],
                { context: { ...this.props.context, ...context } });
            if (this.active) await this.action.doAction(action);
        } finally {
            if (this.active) {
                this.state.opening = false;
                this.refresh();
            }
        }
    }

    openPackage(id) {
        return this.openAction(id, "action_open_procurement_workspace", { sab_open_procurement_matrix: true });
    }
    openOrders(id) { return this.openAction(id, "action_sab_open_linked_orders"); }
}

class SabOrderDashboardController extends ListController {
    static template = "sab_project.OrderDashboardList";
    static components = { ...ListController.components, SabProcurementWorklist };
}

registry.category("views").add("sab_order_dashboard_worklist", {
    ...listView, Controller: SabOrderDashboardController,
});
