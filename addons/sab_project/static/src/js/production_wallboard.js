/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";

const PAGE_SIZE = 8;

export class SabProductionWallboard extends Component {
    static template = "sab_project.ProductionWallboard";

    setup() {
        this.orm = useService("orm");
        this.state = useState({ rows: [], company: "", today: "", until: "", updated: "", page: 0, loading: true, error: false });
        this.alive = true;
        this.inFlight = false;
        onMounted(() => {
            this.refresh();
            this.refreshTimer = setInterval(() => this.refresh(), 60000);
            this.pageTimer = setInterval(() => this.nextPage(), 20000);
        });
        onWillUnmount(() => {
            this.alive = false;
            clearInterval(this.refreshTimer);
            clearInterval(this.pageTimer);
        });
    }

    get pageCount() { return Math.max(1, Math.ceil(this.state.rows.length / PAGE_SIZE)); }
    get visibleRows() {
        return this.state.rows.slice(this.state.page * PAGE_SIZE, (this.state.page + 1) * PAGE_SIZE);
    }
    nextPage() { this.state.page = (this.state.page + 1) % this.pageCount; }
    previousPage() { this.state.page = (this.state.page + this.pageCount - 1) % this.pageCount; }
    dateLabel(value) { return value ? value.split("-").reverse().join(".") : "Ohne Termin"; }
    quantity(value) { return value === null ? "?" : value; }
    async refresh() {
        if (this.inFlight || !this.alive) return;
        this.inFlight = true;
        try {
            const data = await this.orm.call("sab.production.order", "sab_wallboard_snapshot", [], {});
            if (!this.alive) return;
            Object.assign(this.state, data, { error: false, updated: new Date().toLocaleTimeString("de-DE") });
            this.state.page = Math.min(this.state.page, this.pageCount - 1);
        } catch {
            if (!this.alive) return;
            Object.assign(this.state, { rows: [], page: 0, company: "", today: "", until: "", updated: "", error: true });
        } finally {
            this.inFlight = false;
            if (this.alive) this.state.loading = false;
        }
    }
}

registry.category("actions").add("sab_production_wallboard", SabProductionWallboard);
