/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useBus, useService } from "@web/core/utils/hooks";
import { _t } from "@web/core/l10n/translation";
import { deserializeDateTime, formatDateTime } from "@web/core/l10n/dates";
import { ListController } from "@web/views/list/list_controller";
import { listView } from "@web/views/list/list_view";

const STATUS_FILTERS = ["active_work","drafts","prepared","pending","failed","open_orders","not_delivered","partial","quantity_issue","completed","cancelled"];

const EXCEPTION_FILTERS = ["late", "missing"];

export function selectOrderStatus(searchModel,target) {
    const items = searchModel.getSearchItems(item =>
        item.type === "filter" && STATUS_FILTERS.includes(item.name));
    if (target !== "all" && !items.some(item => item.name === target)) return;
    for (const item of items) {
        const wanted = item.name === target;
        if (Boolean(item.isActive) !== wanted) searchModel.toggleSearchItem(item.id);
    }
}

export class SabProcurementWorklist extends Component {
    static template = "sab_project.ProcurementWorklist";
    static props = { context: Object };

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.state = useState({ rows: [], total: 0, offset: 0, page_size: 20,
            loading: true, error: false, opening: false, reloadingOrders: false,
            ordersError: false, statusRevision: 0,
            query: "", sort: "newest", queryInput: "", sortInput: "newest" });
        useBus(this.env.searchModel, "update", () => { this.state.statusRevision++; });
        this.generation = 0;
        this.active = false;
        onMounted(() => {
            this.active = true;
            this.refresh();
            this.timer = setInterval(() => {
                if (!this.state.loading && !this.state.opening && !this.state.reloadingOrders) {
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
            const result = await this.orm.call("purchase.order", "sab_procurement_worklist",
                [offset, this.state.query, this.state.sort], { context: this.props.context });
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

    async refreshOrders() {
        try {
            // ListController publishes its native relational model via useSubEnv.
            // Use the same reload as native view buttons, not a new action/search.
            await this.env.model.load();
            if (this.active) this.state.ordersError = false;
        } catch {
            if (this.active) this.state.ordersError = true;
        }
    }

    async refreshAll() {
        if (!this.active || this.state.reloadingOrders) return;
        this.state.reloadingOrders = true;
        try {
            await Promise.all([this.refresh(), this.refreshOrders()]);
        } finally {
            if (this.active) this.state.reloadingOrders = false;
        }
    }

    applyWorklistFilters() {
        const query = this.state.queryInput.trim().slice(0, 120);
        this.state.queryInput = query;
        this.state.query = query;
        this.state.sort = this.state.sortInput;
        Object.assign(this.state, { rows: [], total: 0, offset: 0 });
        return this.refresh(0);
    }

    resetWorklistFilters() {
        Object.assign(this.state, { queryInput: "", sortInput: "newest" });
        return this.applyWorklistFilters();
    }

    percentLabel(value) {
        return typeof value === "number" && Number.isFinite(value) ? `${Math.round(value)} %` : "–";
    }

    get statusTabs() {
        // React to the native search bar, favorites and the shortcut buttons.
        void this.state.statusRevision;
        const items = this.env.searchModel.getSearchItems(item =>
            item.type === "filter" && STATUS_FILTERS.includes(item.name));
        if (!items.length) return [];
        const active = items.filter(item => item.isActive);
        const tabs = [{ name: "all", description: _t("Alle Bestellstatus"), active: !active.length }];
        const primary = ["active_work", "drafts", "prepared", "pending", "failed", "open_orders", "not_delivered", "partial", "quantity_issue", "completed", "cancelled"];
        const names = [...primary, ...active.map(item => item.name).filter(name => !primary.includes(name))];
        for (const name of names) {
            const item = items.find(row => row.name === name);
            if (item) tabs.push({ name, description: item.description,
                active: active.length === 1 && item.isActive });
        }
        return tabs;
    }

    get exceptionTabs() {
        void this.state.statusRevision;
        return this.env.searchModel.getSearchItems(item =>
            item.type === "filter" && EXCEPTION_FILTERS.includes(item.name));
    }

    toggleException(name) {
        const item = this.exceptionTabs.find(row => row.name === name);
        if (!item) return;
        this.env.searchModel.toggleSearchItem(item.id);
        this.state.statusRevision++;
    }

    selectStatus(name) {
        selectOrderStatus(this.env.searchModel, name);
        this.state.statusRevision++;
    }

    dateLabel(value) {
        return value ? formatDateTime(deserializeDateTime(value)) : "–";
    }

    previousPage() { return this.refresh(Math.max(0, this.state.offset - this.state.page_size)); }
    nextPage() { return this.refresh(this.state.offset + this.state.page_size); }

    async openAction(id, method, context = {}, args = []) {
        if (this.state.opening) return;
        this.state.opening = true;
        let closed = false;
        try {
            const action = await this.orm.call("sab.project.bom", method, [[id], ...args],
                { context: { ...this.props.context, ...context } });
            if (this.active) await this.action.doAction(action, {
                onClose: info => {
                    closed = true;
                    if (this.active) return info?.noReload ? this.refresh() : this.refreshAll();
                },
            });
        } finally {
            if (this.active) {
                this.state.opening = false;
                if (!closed) this.refresh();
            }
        }
    }

    openPackage(id) {
        return this.openAction(id, "action_sab_open_buyer_matrix");
    }
    openOrders(id) { return this.openAction(id, "action_sab_open_linked_orders"); }
    openOrder(id, orderId) {
        return this.openAction(id, "action_sab_open_linked_orders", {}, [orderId]);
    }
    openUncovered(id) { return this.openAction(id, "action_sab_open_uncovered_worklist"); }
}

class SabOrderDashboardController extends ListController {
    static template = "sab_project.OrderDashboardList";
    static components = { ...ListController.components, SabProcurementWorklist };
}

registry.category("views").add("sab_order_dashboard_worklist", {
    ...listView, Controller: SabOrderDashboardController,
});
