/** @odoo-module **/

import { Component, onMounted, onWillUnmount, useState } from "@odoo/owl";
import { ConfirmationDialog } from "@web/core/confirmation_dialog/confirmation_dialog";
import { registry } from "@web/core/registry";
import { useOwnedDialogs, useService } from "@web/core/utils/hooks";

const PAGE_SIZE = 8;

export class SabProductionWallboard extends Component {
    static template = "sab_project.ProductionWallboard";

    setup() {
        this.orm = useService("orm");
        this.addDialog = useOwnedDialogs();
        this.state = useState({
            rows: [], company: "", today: "", until: "", updated: "", page: 0, loading: true, error: false,
            can_manage: false, controls: {}, hidden: false, selected: [], busy: false, refreshing: false,
        });
        this.alive = true;
        onMounted(() => {
            this.refresh();
            this.refreshTimer = setInterval(() => this.refresh(), 60000);
            this.pageTimer = setInterval(() => {
                if (!this.state.busy && !this.state.hidden && !this.state.selected.length) this.nextPage();
            }, 20000);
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

    get blocked() { return this.state.busy || this.state.refreshing; }

    projectKeys(row) {
        const { controls, rows } = this.state;
        const id = controls[row.key].project_id;
        return rows.filter(r => controls[r.key].project_id === id).map(r => r.key);
    }

    toggle(keys) {
        const selected = new Set(this.state.selected);
        const remove = keys.every(key => selected.has(key));
        keys.forEach(key => remove ? selected.delete(key) : selected.add(key));
        this.state.selected = [...selected];
    }

    async showHidden(hidden) {
        if (this.blocked || this.state.hidden === hidden) return;
        Object.assign(this.state, { hidden, loading: true, selected: [], page: 0 });
        await this.refresh();
    }

    ask(title, body, method, args) {
        if (this.blocked || !this.state.can_manage) return;
        this.state.busy = true;
        this.addDialog(ConfirmationDialog, {
            title, body, confirmLabel: title, cancelLabel: "Abbrechen",
            confirm: async () => {
                try {
                    await this.orm.call("sab.production.order", method, [...args, true]);
                    this.state.selected = [];
                } finally {
                    this.state.busy = false;
                    await this.refresh();
                }
            },
        }, { onClose: () => { this.state.busy = false; } });
    }

    changeVisibility() {
        const { selected, hidden, company } = this.state;
        if (!selected.length) return;
        const action = hidden ? "einblenden" : "ausblenden";
        this.ask(hidden ? "Einblenden" : "Ausblenden",
            `${selected.length} ausgewählte Verteiler auf allen Monitoren der Firma ${company} ${action}? ` +
            "Aufträge, Fertigungsstand und Lieferungen bleiben unverändert.",
            "sab_wallboard_set_hidden", [[...selected], !hidden]);
    }

    finish(row) {
        this.ask("Fertig melden",
            `${row.project} · ${row.cabinet} wirklich fertig melden? Der Fertigungsauftrag wird abgeschlossen. ` +
            "Die Auslieferung wird separat freigegeben.",
            "sab_wallboard_finish", [row.key, this.state.controls[row.key].finish_id]);
    }

    async refresh() {
        if (this.blocked || !this.alive) return;
        this.state.refreshing = true;
        try {
            const data = await this.orm.call("sab.production.order", "sab_wallboard_snapshot", [this.state.hidden]);
            if (!this.alive) return;
            Object.assign(this.state, data, { error: false, updated: new Date().toLocaleTimeString("de-DE") });
            this.state.selected = this.state.selected.filter(key => key in data.controls);
            this.state.page = Math.min(this.state.page, this.pageCount - 1);
        } catch {
            if (!this.alive) return;
            Object.assign(this.state, { rows: [], page: 0, company: "", today: "", until: "", updated: "",
                selected: [], controls: {}, can_manage: false, hidden: false, error: true });
        } finally {
            this.state.refreshing = false;
            if (this.alive) this.state.loading = false;
        }
    }
}

registry.category("actions").add("sab_production_wallboard", SabProductionWallboard);
