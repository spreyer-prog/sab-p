// Deterministic handler tests. No browser, Odoo server, or real timers.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import vm from "node:vm";

const source = readFileSync(new URL("../static/src/js/hold_to_unlock.js", import.meta.url), "utf8")
    .replace(/^import .*;$/gm, "").replace(/^export /gm, "");

function fixture() {
    const calls = [];
    const scope = {
        Component: class {}, useState: state => state, _t: (msg, label) => msg.replace("%s", label),
        useService: () => ({ add: msg => calls.push(msg) && (() => {}) }),
        window: new EventTarget(), document: new EventTarget(),
        onWillUpdateProps: cb => scope.update = cb, onWillUnmount: cb => scope.unmount = cb,
        setTimeout(cb, ms) { assert.equal(ms, 700); scope.fire = cb; return 1; },
        clearTimeout() { scope.fire = null; },
    };
    vm.runInNewContext(source + "\nthis.Control = HoldToUnlock;", scope);
    const button = new scope.Control();
    button.props = { label: "UV1", onUnlock: () => calls.push("open") };
    button.setup();
    return { button, calls, scope };
}
const pointer = { isPrimary: true, button: 0, pointerId: 7, clientX: 30, clientY: 40,
    currentTarget: { setPointerCapture() {} } };

test("short press explains, holding fires once despite pointerup and click", () => {
    const { button, calls, scope } = fixture();
    button.pointerDown(pointer);
    button.pointerEnd({ ...pointer, type: "pointerup" });
    assert.match(calls.shift(), /UV1.*lang drücken/);
    assert.equal(scope.fire, null);
    button.pointerDown(pointer);
    assert.equal(button.state.holding, true);
    scope.fire();
    button.pointerEnd({ ...pointer, type: "pointerup" });
    button.click({ detail: 1 });
    assert.deepEqual(calls, ["open"]);
    assert.equal(button.state.holding, false);
});

test("dragging, interruption, disable and unmount cancel pending work", () => {
    for (const stop of [
        b => b.pointerMove({ ...pointer, clientX: 80 }),
        b => b.pointerEnd({ ...pointer, type: "pointercancel" }),
        b => b.pointerEnd({ ...pointer, type: "lostpointercapture" }),
        (_, s) => s.window.dispatchEvent(new Event("blur")),
        (_, s) => s.update({ label: "UV1", disabled: true }),
        (_, s) => s.unmount(),
    ]) {
        const { button, calls, scope } = fixture();
        button.pointerDown(pointer);
        const stale = scope.fire;
        stop(button, scope);
        assert.equal(scope.fire, null);
        stale();
        assert.deepEqual(calls, []);
    }
});

test("keyboard repeats do not reopen, activation-only input requires confirmation", () => {
    const { button, calls, scope } = fixture();
    const key = { key: " ", preventDefault() {} };
    button.keyDown(key);
    button.keyDown({ key: "Escape" });
    assert.equal(scope.fire, null);
    button.keyDown(key);
    scope.fire();
    button.keyDown({ ...key, repeat: true });
    button.keyUp(key);
    assert.equal(scope.fire, null);
    scope.window.confirm = () => false;
    button.click({ detail: 0 });
    assert.deepEqual(calls, ["open"]);
    scope.window.confirm = () => true;
    button.click({ detail: 0 });
    assert.deepEqual(calls, ["open", "open"]);
});
