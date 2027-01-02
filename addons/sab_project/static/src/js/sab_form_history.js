/** @odoo-module **/

// Apply after the native mail patch. Keep the native Chatter component and
// its permissions, attachments, activities, composer and record callbacks.
import "@mail/chatter/web/form_compiler";
import { patch } from "@web/core/utils/patch";
import { FormCompiler } from "@web/views/form/form_compiler";

export function placeSabFormHistory(root) {
    if (root.querySelector(".o_sab_form_history")) {
        return root;
    }
    const selector = ".o-mail-Form-chatter";
    const componentSelector = "t[t-component='__comp__.mailComponents.Chatter']";
    const hooks = Array.from(root.querySelectorAll(selector)).filter(
        (hook) => hook.querySelector(componentSelector)
    );
    if (!hooks.length) {
        return root;
    }
    // Native mail may compile two alternative copies for attachment COMBO
    // layout. Never render both. Prefer the standard (non-COMBO-copy) hook.
    const standard = hooks.find((hook) => !hook.classList.contains("o-isInFormSheetBg"));
    if (!standard || hooks.some((hook) => hook !== standard &&
        !hook.classList.contains("o-isInFormSheetBg"))) {
        // Unknown compiler shape: keep original nodes and the existing CSS
        // hide rule, instead of guessing at nested chatter or duplicating it.
        return root;
    }
    const sheet = root.querySelector(".o_form_sheet_bg");
    const component = standard.querySelector(componentSelector);
    const doc = root.ownerDocument;
    const details = doc.createElement("details");
    details.setAttribute("class", "o_sab_form_history");
    details.setAttribute("t-if", '!__comp__.env.inDialog and __comp__.mailLayout(false) != "NONE"');
    const summary = doc.createElement("summary");
    summary.textContent = "Historie, Nachrichten und Anhänge";
    details.appendChild(summary);

    // Reset only the layout conditions supplied by native mail. All other
    // component properties (thread, saveRecord, reloads etc.) remain intact.
    standard.removeAttribute("t-if");
    standard.removeAttribute("t-attf-class");
    standard.classList.remove("o-aside", "o-isInFormSheetBg", "w-auto", "w-print-100");
    standard.classList.add("o-full-width");
    component.setAttribute("isChatterAside", "false");
    component.setAttribute("isInFormSheetBg", sheet ? "true" : "false");
    // Place inside the original form sheet background rather than as its
    // sibling. This never occupies the functional offer reuse sidebar.
    if (sheet) {
        sheet.appendChild(details);
    } else {
        standard.parentNode.insertBefore(details, standard);
    }
    details.appendChild(standard);
    for (const hook of hooks) {
        if (hook !== standard) {
            hook.remove();
        }
    }
    return root;
}

patch(FormCompiler.prototype, {
    compile(node, params) {
        return placeSabFormHistory(super.compile(node, params));
    },
});
