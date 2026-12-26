/** @odoo-module **/

import { Component, onWillUnmount, onWillUpdateProps, useState } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { useService } from "@web/core/utils/hooks";

const HOLD_MS = 700;

export class HoldToUnlock extends Component {
    static template = "sab_project.HoldToUnlock";
    static props = {
        label: String,
        onUnlock: Function,
        disabled: { type: Boolean, optional: true },
        compact: { type: Boolean, optional: true },
    };

    setup() {
        this.notification = useService("notification");
        this.state = useState({ holding: false });
        this.duration = HOLD_MS + "ms";
        this.abort = () => this.cancel();
        onWillUpdateProps((next) => {
            if (next.disabled || next.label !== this.props.label) {
                this.cancel();
            }
        });
        onWillUnmount(this.abort);
    }

    get title() {
        return _t("%s – Zum Entsperren lang drücken (0,7 s) oder die Leertaste bzw. Eingabetaste gedrückt halten.", this.props.label);
    }

    start(press) {
        if (this.props.disabled || this.press) {
            return;
        }
        this.cancel();
        this.press = press;
        this.state.holding = true;
        // Only the active control needs global listeners, even in a very large grid.
        window.addEventListener("blur", this.abort);
        document.addEventListener("visibilitychange", this.abort);
        this.timer = setTimeout(() => {
            if (this.press !== press) {
                return;
            }
            this.cancel();
            if (!this.props.disabled && !document.hidden) {
                this.props.onUnlock();
            }
        }, HOLD_MS);
    }

    cancel() {
        this.dismissHint?.();
        this.dismissHint = null;
        if (!this.press) {
            return;
        }
        clearTimeout(this.timer);
        this.press = null;
        this.state.holding = false;
        window.removeEventListener("blur", this.abort);
        document.removeEventListener("visibilitychange", this.abort);
    }

    shortPress() {
        this.cancel();
        this.dismissHint = this.notification.add(this.title, { type: "info" });
    }

    click(ev) {
        // Assistive switches can activate a button without any down/up sequence.
        // Require an explicit confirmation instead of timing a key press.
        if (ev.detail === 0 && !ev.pointerType && !this.press && !this.props.disabled &&
            window.confirm(_t("%s – Bearbeitung entsperren?", this.props.label))) {
            this.props.onUnlock();
        }
    }

    pointerDown(ev) {
        if (!ev.isPrimary || ev.button !== 0 || this.props.disabled || this.press) {
            return;
        }
        ev.currentTarget.setPointerCapture(ev.pointerId);
        this.start({ id: ev.pointerId, x: ev.clientX, y: ev.clientY });
    }

    pointerMove(ev) {
        const press = this.press;
        if (press?.id === ev.pointerId && Math.hypot(ev.clientX - press.x, ev.clientY - press.y) > 12) {
            this.cancel();
        }
    }

    pointerEnd(ev) {
        if (this.press?.id === ev.pointerId) {
            if (ev.type === "pointerup") {
                this.shortPress();
            } else {
                this.cancel();
            }
        }
    }

    keyDown(ev) {
        if (ev.key === "Escape") {
            this.cancel();
        } else if (ev.key === " " || ev.key === "Enter") {
            ev.preventDefault();
            if (!ev.repeat) {
                this.start({ key: ev.key });
            }
        }
    }

    keyUp(ev) {
        if (this.press?.key === ev.key) {
            ev.preventDefault();
            this.shortPress();
        }
    }
}
