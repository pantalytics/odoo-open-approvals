// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import { registry } from "@web/core/registry";

// After an answer the next request is under the pointer, or another button is. A second click
// that was meant for the first one would answer it, or open the request as it was. So what an
// answer moves does not listen for a moment. An Approve that is still running counts too: Odoo
// disables the button, and the click would land on the row behind it.
const ANSWER = ".o_pan_answer";
const MOVES =
    ".o_data_row, .o_kanban_record, .o_form_statusbar button, .o-mail-Activity, .o-mail-ActivityListPopoverItem";
const AFTER_CLICK = 1000;
const AFTER_RELOAD = 500;

let until = 0;
let closeLast = () => {};

const pause = (ms) => {
    until = Math.max(until, performance.now() + ms);
};

function onClick(ev) {
    if (!(ev.target instanceof Element)) {
        return;
    }
    if (ev.target.closest(".o_list_record_selector")) {
        return; // a tick answers nothing
    }
    const running = document.querySelector(`${ANSWER}[disabled]`);
    if ((running || performance.now() < until) && ev.target.closest(MOVES)) {
        ev.preventDefault();
        ev.stopImmediatePropagation();
    } else if (ev.target.closest(ANSWER)) {
        pause(AFTER_CLICK);
    }
}
for (const type of ["click", "auxclick"]) {
    document.addEventListener(type, onClick, { capture: true });
}

// What the server returns after an answer. One message at a time: more would cover the rows.
registry.category("actions").add("pan_approval_answered", async (env, action, options) => {
    closeLast();
    closeLast = env.services.notification.add(action.params.message, { type: "success" });
    pause(AFTER_CLICK);
    await env.services.action.doAction({ type: "ir.actions.act_window_close" }, options); // reloads
    pause(AFTER_RELOAD);
});
