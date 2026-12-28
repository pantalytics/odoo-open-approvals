// Copyright 2026 Pantalytics B.V.
// License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
// The main flows of Approvals in a browser, and a clumsy user. Makes its own users, type and
// requests; on a database it was run on before, the names end in RUN. Any error in the browser's console is a FAIL.
//   BASE=http://127.0.0.1:8069 DB=approvals SHOTS=docs/screens node tools/e2e/run.cjs
const {RUN, Session, check, done, open, quit} = require("./lib.cjs");
const SHOTS = process.env.SHOTS;
const REQUEST = "pan.approval.request";

const people = {};
let admin = null;
let kind = null;
let TAG = "";
let PREFIX = "EQ";
const seats = [];

async function person(login, name, groups = []) {
    const group = await Promise.all(["base.group_user", ...groups].map((g) => admin.ref(g)));
    const id = await admin.create("res.users", {
        name,
        login: `${login}_${RUN}`,
        password: `${login}_${RUN}`,
        group_ids: [[6, 0, group]],
    });
    people[login] = {id, name, login: `${login}_${RUN}`};
}
async function sit(login, options) {
    const seat = await open(people[login].login, options);
    seats.push(seat);
    return seat;
}
const rpc = (login) => new Session().login(people[login].login);
const complaints = (seat) => seat.errors.splice(0).join(" | ") || true;
const shot = async (seat, name) => {
    if (SHOTS) {
        await seat.page.mouse.move(0, 0);
        await seat.page.waitForTimeout(400);
        await seat.page.screenshot({path: `${SHOTS}/${name}.png`});
    }
};
const ask = async (session, vals = {}) => {
    const id = await session.create(REQUEST, {name: `Desk${TAG}`, type_id: kind, ...vals});
    await session.call(REQUEST, "action_submit", [[id]]);
    return id;
};
const approve = async (session, id) => {
    const round = await admin.get(REQUEST, id, "submit_round");
    return session.call(REQUEST, "action_approve", [[id]], {context: {pan_submit_rounds: [[id, round]]}});
};
// One page with a few words, so that Odoo makes its preview.
const PDF = (() => {
    const text = "BT /F 24 Tf 40 100 Td (A quote) Tj ET";
    const objects = [
        "<</Type/Catalog/Pages 2 0 R>>",
        "<</Type/Pages/Kids[3 0 R]/Count 1>>",
        "<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F 5 0 R>>>>>>",
        `<</Length ${text.length}>>stream\n${text}\nendstream`,
        "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>",
    ];
    let file = "%PDF-1.4\n";
    const places = objects.map((object, n) => {
        const at = file.length;
        file += `${n + 1} 0 obj${object}endobj\n`;
        return `${String(at).padStart(10, "0")} 00000 n \n`;
    });
    const table = `xref\n0 6\n0000000000 65535 f \n${places.join("")}`;
    return Buffer.from(`${file}${table}trailer<</Size 6/Root 1 0 R>>\nstartxref\n${file.length}\n%%EOF`);
})();
// For a second after an answer the rows do not listen: a person needs that to look at the next one.
const look = (seat) => seat.page.waitForTimeout(1100);
const state = (id) => admin.get(REQUEST, id, "state");
const fits = (seat) =>
    seat.page.evaluate(() => {
        const wide = [...document.querySelectorAll(".o_action_manager *")].filter((el) => {
            const box = el.getBoundingClientRect();
            const inScroller = el.closest(".o_statusbar_status, .o_notebook_headers, .table-responsive, .o-mail-Chatter");
            return box.width && box.right > window.innerWidth + 1 && !inScroller;
        });
        return wide.length ? `${wide.length} wider than the screen: ${wide[0].className}` : true;
    });
const button = (seat, name) => seat.page.locator(`button[name=${name}]:visible`).first();
async function pick(seat, field, text) {
    await seat.page.click(`.o_field_widget[name=${field}] input`);
    await seat.page.fill(`.o_field_widget[name=${field}] input`, text);
    await seat.page.locator(".o-autocomplete--dropdown-item", {hasText: text}).first().click();
}
const opened = (seat) => Number(seat.page.url().match(/(\d+)(\?|$)/)?.[1]);

async function manager() {
    const seat = await sit("mees");
    const {page} = seat;
    await check("E01", "manager makes a type on one form", async () => {
        await seat.go("odoo/approval-types");
        await page.click(".o_list_button_add");
        await page.fill(".o_field_widget[name=name] input", `Equipment${TAG}`);
        await page.fill(".o_field_widget[name=description] input", "Desks, screens, tools");
        await page.selectOption(".o_field_widget[name=use_amount] select", {label: "Required"}).catch(async () => {
            await page.click(".o_field_widget[name=use_amount] input");
            await page.locator(".o_select_menu_item, .dropdown-item", {hasText: "Required"}).first().click();
        });
        await page.fill(".o_field_widget[name=number_prefix] input", PREFIX);
        await page.locator(".o_field_x2many_list_row_add a").first().click();
        await pick(seat, "user_id", people.bram.name);
        await page.keyboard.press("Escape");
        await page.click(".o_form_button_save");
        await seat.settle();
        kind = opened(seat);
        await shot(seat, "type-form");
        const [saved] = await admin.call("pan.approval.type", "read", [[kind], ["use_amount", "approver_ids"]]);
        return (saved.use_amount === "required" && saved.approver_ids.length === 1) || saved;
    });
    await check("E02", "no error on the manager's screens", async () => {
        for (const path of ["approvals", "approval-types", "approval-requests", "my-approval-requests", "to-approve"]) {
            await seat.go(`odoo/${path}`);
            await page.waitForSelector(".o_action_manager .o_view_controller");
        }
        return complaints(seat);
    });
}

async function employee() {
    const seat = await sit("anna");
    const {page} = seat;
    let id = null;
    await check("E03", "employee sees the types as tiles and no configuration", async () => {
        await page.click(".o_navbar_apps_menu button");
        await page.locator(".o_app", {hasText: "Approvals"}).click();
        await page.waitForSelector(".o_kanban_record button[name=action_new_request]");
        await seat.settle();
        await shot(seat, "tiles");
        const menus = await page.locator(".o_menu_sections").innerText();
        return !/Configuration|All Requests/.test(menus) || menus;
    });
    await check("E04", "asks from a tile: subject, amount, file, Submit", async () => {
        const start = Date.now();
        await page
            .locator(".o_kanban_record", {hasText: `Equipment${TAG}`})
            .locator("button[name=action_new_request]")
            .click();
        await page.fill(".o_field_widget[name=name] input", `Laptop${TAG}`);
        await page.fill(".o_field_widget[name=amount] input", "1250");
        await page.setInputFiles(".o_field_widget[name=file_ids] input[type=file]", {
            name: "quote.pdf",
            mimeType: "application/pdf",
            buffer: PDF,
        });
        await page.waitForSelector(".o_field_widget[name=file_ids] .o_attachment");
        await shot(seat, "request-new");
        await button(seat, "action_submit").click();
        await page.waitForSelector(".o_arrow_button_current:has-text('Submitted')");
        await seat.settle();
        id = opened(seat);
        const [request] = await admin.call(REQUEST, "read", [[id], ["state", "number", "file_ids", "amount"]]);
        await shot(seat, "request-submitted");
        const good =
            request.state === "submitted" && request.number === `${PREFIX}0001` && request.file_ids.length === 1;
        return (good && request.amount === 1250 && Date.now() - start < 60000) || request;
    });
    await check("E05", "a submitted request cannot be edited on the screen", async () => {
        const inputs = await page.locator(".o_form_sheet .o_field_widget input:visible").count();
        const remove = await page.locator(".o_field_widget[name=file_ids] .o_attachment_delete:visible").count();
        return inputs + remove === 0 || `${inputs} inputs, ${remove} delete buttons`;
    });
    await check("E06", "no Approve for the requester", async () =>
        (await page.locator("button[name=action_approve]:visible").count()) === 0
    );
    await check("E07", "missing amount is said in words", async () => {
        await seat.go("odoo/approvals");
        await page
            .locator(".o_kanban_record", {hasText: `Equipment${TAG}`})
            .locator("button[name=action_new_request]")
            .click();
        await page.fill(".o_field_widget[name=name] input", `Forgot${TAG}`);
        await button(seat, "action_submit").click();
        await page.waitForSelector(".modal-body:has-text('Still needed: Amount')");
        await page.locator(".modal-footer button").first().click();
        return true;
    });
    await check("E08", "chooses the approver on a starter type", async () => {
        await seat.go("odoo/approvals");
        await page
            .locator(".o_kanban_record", {hasText: "General"})
            .locator("button[name=action_new_request]")
            .click();
        await page.fill(".o_field_widget[name=name] input", `Party${TAG}`);
        await pick(seat, "chosen_user_ids", people.carla.name);
        await button(seat, "action_submit").click();
        await page.waitForSelector(".o_arrow_button_current:has-text('Submitted')");
        await seat.settle();
        const asked = await admin.call("pan.approval.approver", "search_read", [
            [["request_id", "=", opened(seat)]],
            ["user_id", "state"],
        ]);
        return (asked.length === 1 && asked[0].user_id[0] === people.carla.id && asked[0].state === "pending") || asked;
    });
    await check("E19", "New on My Requests shows no fields before the type is chosen", async () => {
        await seat.go("odoo/my-approval-requests");
        await page.locator(".o_list_button_add, .o-kanban-button-new").first().click();
        await page.waitForSelector(".o_form_view .o_field_widget[name=type_id]");
        const names = ["amount", "quantity", "date", "date_start", "partner_id", "reference", "location"];
        const shown = [];
        for (const name of names) {
            if (await page.locator(`.o_field_widget[name=${name}]:visible`).count()) {
                shown.push(name);
            }
        }
        return !shown.length || shown.join(", ");
    });
    await check("E09", "no error on the employee's screens", () => complaints(seat));
    return id;
}

async function approver(id) {
    const anna = await rpc("anna");
    const others = [];
    for (let n = 0; n < 5; n++) {
        others.push(await ask(anna, {name: `Desk ${n}${TAG}`, amount: 100 + n}));
    }
    const seat = await sit("bram");
    const {page} = seat;
    const row = (text) => page.locator(".o_data_row", {hasText: text});
    await check("E10", "To Approve has exactly what waits", async () => {
        await seat.go("odoo/to-approve");
        await shot(seat, "to-approve");
        const rows = await page.locator(".o_data_row").count();
        return rows === 6 || `${rows} rows`;
    });
    await check("E11", "approves from the row", async () => {
        await row(`Desk 0${TAG}`).locator("button[name=action_approve]").click();
        await row(`Desk 0${TAG}`).waitFor({state: "detached"});
        await look(seat);
        return (await state(others[0])) === "approved";
    });
    await check("E12", "refuses from the row, with a reason", async () => {
        await row(`Desk 1${TAG}`).locator("button[name=action_refuse]").click();
        await page.fill(".modal textarea", "We have one left");
        await shot(seat, "refuse");
        await page.click(".modal button[name=action_refuse]");
        await page.waitForSelector(".modal", {state: "detached"});
        await seat.settle();
        return (await state(others[1])) === "refused";
    });
    await check("E13", "approves two at once from the list", async () => {
        await seat.go("odoo/to-approve");
        await row(`Desk 2${TAG}`).locator(".o_list_record_selector input").click();
        await row(`Desk 3${TAG}`).locator(".o_list_record_selector input").click();
        await page.locator(".o_control_panel button[name=action_approve]").first().click();
        await row(`Desk 3${TAG}`).waitFor({state: "detached"});
        return (await state(others[2])) === "approved" && (await state(others[3])) === "approved";
    });
    await check("E14", "answers from the activity in the chatter", async () => {
        await seat.go(`odoo/to-approve/${others[4]}`);
        const activity = page.locator(".o-mail-Activity");
        await activity.waitFor();
        await shot(seat, "request-to-approve");
        if (await activity.locator(".o-mail-Activity-markDone").count()) {
            return "Mark Done is there";
        }
        await activity.locator("button", {hasText: "Approve"}).click();
        await page.waitForSelector(".o-mail-Activity", {state: "detached"});
        await page.waitForSelector(".o_arrow_button_current:has-text('Approved')");
        return (await state(others[4])) === "approved";
    });
    await check("E15", "double click on Approve is one answer", async () => {
        await seat.go(`odoo/to-approve/${id}`);
        await button(seat, "action_approve").dblclick();
        await page.waitForSelector(".o_arrow_button_current:has-text('Approved')");
        const lines = await admin.count("mail.message", [
            ["model", "=", REQUEST],
            ["res_id", "=", id],
            ["message_type", "=", "notification"],
            ["body", "ilike", "Approved"],
        ]);
        await shot(seat, "request-approved");
        return lines === 1 || `${lines} lines`;
    });
    await check("E16", "answers from the activity button in the list", async () => {
        const extra = await ask(anna, {name: `Lamp${TAG}`, amount: 5});
        await seat.go("odoo/to-approve");
        await page.click(".o_optional_columns_dropdown button");
        await page.locator(".o-dropdown-item", {hasText: "Activities"}).click();
        await page.keyboard.press("Escape");
        await row(`Lamp${TAG}`).locator(".o-mail-ActivityButton").click();
        const popover = page.locator(".o-mail-ActivityListPopoverItem");
        await popover.locator("button", {hasText: "Approve"}).click();
        await row(`Lamp${TAG}`).locator("button[name=action_approve]").waitFor({state: "detached"});
        return (await state(extra)) === "approved";
    });
    await check("E17", "the reminder at the top opens the requests", async () => {
        await ask(anna, {name: `Chair${TAG}`, amount: 5});
        await page.reload();
        await seat.settle();
        await page.locator(".o_menu_systray .o-mail-ActivityMenu-counter, .o_menu_systray [aria-label=Activities]").first().click();
        await page.locator(".o-mail-ActivityGroup", {hasText: "Approval Request"}).click();
        await page.waitForSelector(`text=Chair${TAG}`);
        return true;
    });
    await check("E20", "the approver finds back what they answered", async () => {
        await seat.go("odoo/to-approve");
        await page.locator(".o_searchview_facet .o_facet_remove").first().click();
        await page.click(".o_searchview_dropdown_toggler");
        await page.locator(".o-dropdown-item, .dropdown-item", {hasText: "Answered by Me"}).first().click();
        await page.keyboard.press("Escape");
        await row(`Desk 1${TAG}`).waitFor();
        await seat.settle();
        await shot(seat, "answered-by-me");
        const text = await page.locator(".o_list_view").innerText();
        return (text.includes("Refused") && text.includes("Approved") && !text.includes("Chair")) || text;
    });
    await check("E21", "the approver delegates their own answer", async () => {
        const away = await ask(anna, {name: `Holiday${TAG}`, amount: 5});
        await seat.go(`odoo/to-approve/${away}`);
        await page.getByRole("button", {name: "Delegate"}).click();
        await pick(seat, "new_user_id", people.carla.name);
        await page.fill(".modal .o_field_widget[name=reason] input", "On holiday");
        await shot(seat, "delegate");
        await page.click(".modal button[name=action_delegate]");
        await page.waitForSelector(".o_list_view");
        const asked = await admin.call("pan.approval.approver", "search_read", [
            [["request_id", "=", away]],
            ["user_id"],
        ]);
        return (asked.length === 1 && asked[0].user_id[0] === people.carla.id) || asked;
    });
    await check("E23", "an Approval activity on a contact opens, and has Odoo's own buttons", async () => {
        const contact = await admin.create("res.partner", {name: `Contact${TAG}`});
        const [model] = await admin.call("ir.model", "search", [[["model", "=", "res.partner"]]]);
        // As an automation rule does it: with superuser rights.
        const rule = await admin.create("ir.actions.server", {
            name: `Rule${TAG}`,
            model_id: model,
            state: "code",
            code: `record.sudo().activity_schedule("pan_approvals.mail_activity_type_approval", user_id=${people.bram.id})`,
        });
        await admin.call("ir.actions.server", "run", [[rule]], {
            context: {active_model: "res.partner", active_id: contact, active_ids: [contact]},
        });
        await seat.go(`odoo/res.partner/${contact}`);
        const activity = page.locator(".o-mail-Activity");
        await activity.locator(".o-mail-Activity-markDone").waitFor();
        return !(await activity.locator("button", {hasText: "Refuse"}).count());
    });
    await check("E18", "no error on the approver's screens", () => complaints(seat));
}

// Clicks faster than the screen, on a list and on cards, and closes what was only opened.
async function hasty() {
    const anna = await rpc("anna");
    const boxes = {
        list: [false, ".o_data_row"],
        cards: [true, ".o_kanban_record"],
    };
    for (const [what, [phone, line]] of Object.entries(boxes)) {
        const names = [1, 2, 3].map((n) => `Hasty ${what} ${n}${TAG}`);
        const ids = [];
        for (const name of names) {
            ids.unshift(await ask(anna, {name, amount: 1})); // the last one is on top
        }
        names.reverse();
        const seat = await sit("bram", {phone});
        const {page} = seat;
        const states = () => Promise.all(ids.map(state));
        const top = (n) => page.locator(line, {hasText: names[n]}).locator("button[name=action_approve]");
        const middle = async (n) => {
            const box = await top(n).boundingBox();
            return [box.x + box.width / 2, box.y + box.height / 2];
        };
        await seat.go("odoo/to-approve");
        await check("H01", `${what}: a second click 450 ms after Approve does not reach the next request`, async () => {
            const place = await middle(0);
            await page.mouse.click(...place);
            await page.waitForTimeout(450);
            await page.mouse.click(...place);
            await page.locator(".o_notification", {hasText: "Approved: "}).filter({hasText: names[0]}).waitFor();
            await seat.settle(700);
            const now = await states();
            const right = now.join() === "approved,submitted,submitted" && !(await page.locator(".o_form_view").count());
            return right || now;
        });
        await check("H02", `${what}: a double click answers one, and opens nothing`, async () => {
            await page.mouse.dblclick(...(await middle(1)));
            await top(1).waitFor({state: "detached"});
            await seat.settle();
            const now = await states();
            return (now.join() === "approved,approved,submitted" && !(await page.locator(".o_form_view").count())) || now;
        });
        await check("H03", `${what}: at a normal pace the next one is answered`, async () => {
            await look(seat);
            await top(2).click();
            await top(2).waitFor({state: "detached"});
            return (await state(ids[2])) === "approved" && complaints(seat);
        });
        if (what === "list") {
            await check("H13", "answers one and at once ticks the next ones", async () => {
                for (const n of [1, 2, 3]) {
                    await ask(anna, {name: `Tick ${n}${TAG}`, amount: 1});
                }
                await seat.go("odoo/to-approve");
                const row = (n) => page.locator(line, {hasText: `Tick ${n}${TAG}`});
                await row(3).locator("button[name=action_approve]").click();
                await row(3).waitFor({state: "detached"});
                for (const n of [2, 1]) {
                    await row(n).locator(".o_list_record_selector input").click();
                }
                const ticked = await page.locator(".o_data_row .o_list_record_selector input:checked").count();
                return ticked === 2 || `${ticked} ticked`;
            });
        }
    }
    const seat = await sit("bram");
    const {page} = seat;
    const reason = async () => {
        await page.fill(".modal textarea", "We have one left");
        await page.click(".modal button[name=action_refuse]");
        await page.waitForSelector(".modal", {state: "detached"});
        await page.waitForSelector(".o_notification:has-text('Refused: ')");
        await seat.settle();
    };
    await check("H04", "refuses from the activity in the chatter", async () => {
        const id = await ask(anna, {name: `Chatter${TAG}`, amount: 1});
        await seat.go(`odoo/to-approve/${id}`);
        await page.locator(".o-mail-Activity button", {hasText: "Refuse"}).click();
        await reason();
        await page.waitForSelector(".o_arrow_button_current:has-text('Refused')");
        return (await state(id)) === "refused" && complaints(seat);
    });
    await check("H05", "refuses from the activity button in the list", async () => {
        const name = `Popover${TAG}`;
        const id = await ask(anna, {name, amount: 1});
        await seat.go("odoo/to-approve");
        await page.click(".o_optional_columns_dropdown button");
        await page.locator(".o-dropdown-item", {hasText: "Activities"}).click();
        await page.keyboard.press("Escape");
        await page.locator(".o_data_row", {hasText: name}).locator(".o-mail-ActivityButton").click();
        await page.locator(".o-mail-ActivityListPopoverItem button", {hasText: "Refuse"}).click();
        await reason();
        return (await state(id)) === "refused" && complaints(seat);
    });
    await check("H06", "phone: refuses from the activity", async () => {
        const small = await sit("bram", {phone: true});
        const id = await ask(anna, {name: `Pocket${TAG}`, amount: 1});
        await small.go(`odoo/to-approve/${id}`);
        await small.page.locator(".o-mail-Activity button", {hasText: "Refuse"}).click();
        await small.page.fill(".modal textarea", "No");
        await small.page.click(".modal button[name=action_refuse]");
        await small.page.waitForSelector(".modal", {state: "detached"});
        await small.settle();
        return (await state(id)) === "refused" && complaints(small);
    });
    const asks = await sit("anna");
    const start = async (type) => {
        await asks.go("odoo/approvals");
        const tile = asks.page.locator(".o_kanban_record", {hasText: type});
        await tile.locator("button[name=action_new_request]").click();
        await asks.page.waitForSelector(".o_form_view .o_field_widget[name=name] input");
        await asks.settle();
    };
    const mine = () => admin.count(REQUEST, [["user_id", "=", people.anna.id]]);
    await check("H07", "looks at a type and goes to another address: no draft is left", async () => {
        const before = await mine();
        await start(`Equipment${TAG}`);
        await asks.go("odoo/my-approval-requests");
        const after = await mine();
        // What somebody did write is kept, also when the field still has the focus.
        await start(`Equipment${TAG}`);
        await asks.page.locator(".o_field_widget[name=name] input").pressSequentially(" for two");
        await asks.go("odoo/my-approval-requests");
        const kept = await admin.count(REQUEST, [["name", "=", `Equipment${TAG} for two`]]);
        return (before === after && kept === 1) || {before, after, kept};
    });
    await check("H11", "looks at a type and the page is hidden, as a phone does when it locks: no draft is left", async () => {
        const before = await mine();
        await start(`Equipment${TAG}`);
        await asks.page.evaluate(() => {
            Object.defineProperty(document, "visibilityState", {value: "hidden", configurable: true});
            document.dispatchEvent(new Event("visibilitychange"));
        });
        await asks.page.waitForTimeout(1500);
        await asks.page.evaluate(() => delete document.visibilityState);
        const after = await mine();
        return after === before || `${after - before} left`;
    });
    await check("H12", "part of a product's name and Tab: the description is the product's name", async () => {
        const product = `Corkboard${TAG}`;
        await admin.call("product.product", "create", [{name: product}]);
        const name = `Tab picks${TAG}`;
        await start("Purchase");
        await asks.page.fill(".o_field_widget[name=name] input", name);
        await pick(asks, "chosen_user_ids", people.carla.name);
        await asks.page.locator(".o_field_x2many_list_row_add a").first().click();
        const input = asks.page.locator(".o_data_row .o_field_widget[name=product_id] input").first();
        await input.pressSequentially(product.slice(0, -1));
        await asks.page.locator(".o-autocomplete--dropdown-item", {hasText: product}).first().waitFor();
        await asks.page.keyboard.press("Tab");
        await asks.page.waitForTimeout(800);
        await button(asks, "action_submit").click();
        await asks.page.waitForSelector(".o_arrow_button_current:has-text('Submitted')");
        const [line] = await admin.call("pan.approval.line", "search_read", [
            [["request_id.name", "=", name]],
            ["name", "product_id"],
        ]);
        return (line.product_id && line.name === product) || line;
    });
    await check("H08", "the draft says what is still needed, and stops when it is there", async () => {
        await start(`Equipment${TAG}`);
        const bar = asks.page.locator(".alert-warning");
        await bar.filter({hasText: "Still needed: Amount"}).waitFor();
        await asks.page.fill(".o_field_widget[name=amount] input", "5");
        await asks.page.keyboard.press("Tab");
        await bar.waitFor({state: "hidden"});
        return complaints(asks);
    });
    for (const [how, leave] of Object.entries({
        Tab: () => asks.page.keyboard.press("Tab"),
        Enter: () => asks.page.keyboard.press("Enter"),
        "a click elsewhere": () => asks.page.locator(".o_form_sheet .oe_title").click({position: {x: 5, y: 5}}),
        Submit: () => {},
    })) {
        await check("H09", `text in Product that is no product stays as the description: ${how}`, async () => {
            const name = `Shelf ${how}${TAG}`;
            await start("Purchase");
            await asks.page.fill(".o_field_widget[name=name] input", name);
            await pick(asks, "chosen_user_ids", people.carla.name);
            await asks.page.locator(".o_field_x2many_list_row_add a").first().click();
            const input = asks.page.locator(".o_data_row .o_field_widget[name=product_id] input").first();
            await input.pressSequentially("A shelf of cork");
            if (how !== "Submit") {
                await asks.page.waitForTimeout(500);
            }
            await leave();
            const left = how === "Tab" && (await input.inputValue());
            await button(asks, "action_submit").click();
            await asks.page.waitForSelector(".o_arrow_button_current:has-text('Submitted')");
            const lines = await admin.call("pan.approval.line", "search_read", [
                [["request_id.name", "=", name]],
                ["name", "product_id"],
            ]);
            return (!left && lines.length === 1 && lines[0].name === "A shelf of cork" && !lines[0].product_id) || lines;
        });
    }
    await check("H10", "no error on the asker's screens", () => complaints(asks));
}

async function search() {
    const seat = await sit("mees");
    const {page} = seat;
    await check("E22", "manager finds requests by typing an approver, and by when they were decided", async () => {
        await seat.go("odoo/approval-requests");
        await page.fill(".o_searchview_input", people.carla.name);
        await page.locator(".o_searchview_autocomplete .o-dropdown-item, .o_searchview_autocomplete li", {hasText: "Approver"}).first().click();
        await seat.settle();
        const found = await page.locator(".o_list_view").innerText();
        await page.click(".o_searchview_dropdown_toggler");
        await page.locator(".o-dropdown-item, .dropdown-item, .o_menu_item", {hasText: "Decided On"}).first().waitFor();
        const right = found.includes(`Party${TAG}`) && !found.includes(`Laptop${TAG}`);
        return (right && complaints(seat) === true) || found;
    });
}

async function clumsy() {
    const anna = await rpc("anna");
    const change = async (id) => {
        await anna.call(REQUEST, "action_draft", [[id]]);
        await anna.call(REQUEST, "write", [[id], {amount: 9000}]);
        await anna.call(REQUEST, "action_submit", [[id]]);
    };
    const doors = {
        form: async ({page}) => page.locator("button[name=action_approve]:visible").first().click(),
        chatter: async ({page}) => page.locator(".o-mail-Activity button", {hasText: "Approve"}).click(),
        "row of the list": async ({page}, row) => row.locator("button[name=action_approve]").click(),
        "button above the list": async ({page}) =>
            page.locator(".o_control_panel button[name=action_approve]").first().click(),
        "Refuse on the form": async ({page}) => {
            await page.locator("button[name=action_refuse]:visible").first().click();
            await page.fill(".modal textarea", "No");
            await page.click(".modal button[name=action_refuse]");
        },
        "card on a small screen": async ({page}, row, card) => card.locator("button[name=action_approve]").click(),
    };
    for (const [door, answer] of Object.entries(doors)) {
        await check("C06", `an old screen does not answer a changed request: ${door}`, async () => {
            const name = `Old ${door}${TAG}`;
            const id = await ask(anna, {name, amount: 1});
            const seat = await sit("bram", {phone: door.includes("small")});
            const list = door.includes("list") || door.includes("small");
            await seat.go(list ? "odoo/to-approve" : `odoo/to-approve/${id}`);
            const row = seat.page.locator(".o_data_row", {hasText: name});
            if (door.includes("above")) {
                await row.locator(".o_list_record_selector input").click();
            }
            if (door === "chatter") {
                await seat.page.locator(".o-mail-Activity").waitFor();
            }
            await change(id);
            await answer(seat, row, seat.page.locator(".o_kanban_record", {hasText: name}));
            await seat.page.waitForSelector(".o_notification:has-text('Changed after you opened it')");
            await seat.settle();
            const first = await state(id);
            // The screen shows the new one now, and that can be answered.
            const text = await seat.page.locator(".o_action_manager").innerText();
            const amount = list || (await seat.page.locator(".o_field_widget[name=amount]").innerText());
            const wrong = complaints(seat);
            const fresh = list ? text.includes("9,000") : String(amount).includes("9,000");
            return (first === "submitted" && fresh && wrong === true) || {first, fresh, wrong};
        });
    }
    await check("C01", "old tab: refuses what was approved in another tab", async () => {
        const id = await ask(anna, {amount: 1});
        const first = await sit("bram");
        const second = await sit("bram");
        await first.go(`odoo/to-approve/${id}`);
        await second.go(`odoo/to-approve/${id}`);
        await button(first, "action_approve").click();
        await first.page.waitForSelector(".o_arrow_button_current:has-text('Approved')");
        await button(second, "action_refuse").click();
        await second.page.fill(".modal textarea", "No");
        await second.page.click(".modal button[name=action_refuse]");
        await second.page.waitForSelector(".modal-body:has-text('is Approved')");
        return (await state(id)) === "approved";
    });
    await check("C02", "old tab: saves a draft that was submitted in another tab", async () => {
        const id = await anna.create(REQUEST, {name: `Rack${TAG}`, type_id: kind, amount: 10});
        const old = await sit("anna");
        await old.go(`odoo/my-approval-requests/${id}`);
        await anna.call(REQUEST, "action_submit", [[id]]);
        await old.page.fill(".o_field_widget[name=amount] input", "9000");
        await old.page.click(".o_form_button_save");
        await old.page.waitForSelector(".modal-body:has-text('stays as it is')");
        return (await admin.get(REQUEST, id, "amount")) === 10;
    });
    await check("C03", "two approvers in the same moment, ten times", async () => {
        const users = [people.bram.id, people.carla.id];
        const both = await admin.create("pan.approval.type", {
            name: `Both${TAG}`,
            minimum: 2,
            approver_ids: users.map((user_id) => [0, 0, {user_id}]),
        });
        const [bram, carla] = [await rpc("bram"), await rpc("carla")];
        const wrong = [];
        for (let n = 0; n < 10; n++) {
            const id = await ask(anna, {type_id: both});
            await Promise.all([bram, carla].map((who) => approve(who, id)));
            if ((await state(id)) !== "approved") {
                wrong.push(id);
            }
        }
        return !wrong.length || `not approved: ${wrong}`;
    });
    await check("C04", "a line changed while Submit runs is before it or refused, ten times", async () => {
        const wrong = [];
        for (let n = 0; n < 10; n++) {
            const line = [0, 0, {name: "Desk", quantity: 1}];
            const id = await anna.create(REQUEST, {name: "Race", type_id: kind, amount: 1, line_ids: [line]});
            const [line_id] = await anna.get(REQUEST, id, "line_ids");
            const other = await rpc("anna");
            const change = other.call("pan.approval.line", "write", [[line_id], {quantity: 50}]);
            const [, changed] = await Promise.allSettled([anna.call(REQUEST, "action_submit", [[id]]), change]);
            const [message] = await admin.call("mail.message", "search_read", [
                [["model", "=", REQUEST], ["res_id", "=", id], ["body", "ilike", "Submitted"]],
                ["body"],
            ]);
            const quantity = await admin.get("pan.approval.line", line_id, "quantity");
            const told = message.body.includes(`<li>${quantity} `);
            if (!told || (quantity === 50) !== (changed.status === "fulfilled")) {
                wrong.push([quantity, changed.status, message.body]);
            }
        }
        return !wrong.length || wrong;
    });
    await check("C05", "double click on Submit is one request", async () => {
        const seat = await sit("anna");
        await seat.go("odoo/approvals");
        await seat.page
            .locator(".o_kanban_record", {hasText: `Equipment${TAG}`})
            .locator("button[name=action_new_request]")
            .click();
        await seat.page.fill(".o_field_widget[name=name] input", `Twice${TAG}`);
        await seat.page.fill(".o_field_widget[name=amount] input", "5");
        await button(seat, "action_submit").dblclick();
        await seat.page.waitForSelector(".o_arrow_button_current:has-text('Submitted')");
        const found = await admin.count(REQUEST, [["name", "=", `Twice${TAG}`]]);
        return found === 1 || `${found} requests`;
    });
}

async function phone() {
    const anna = await sit("anna", {phone: true});
    await check("P01", "phone: tiles, form and Submit fit 390 wide", async () => {
        const {page} = anna;
        await anna.go("odoo/approvals");
        const tiles = await fits(anna);
        await shot(anna, "phone-tiles");
        await page
            .locator(".o_kanban_record", {hasText: `Equipment${TAG}`})
            .locator("button[name=action_new_request]")
            .click();
        await page.fill(".o_field_widget[name=name] input", `Phone${TAG}`);
        await page.fill(".o_field_widget[name=amount] input", "300");
        const form = await fits(anna);
        await shot(anna, "phone-new");
        await button(anna, "action_submit").click();
        await page.waitForFunction(() => !document.querySelector("button[name=action_submit]"));
        await anna.settle();
        const id = await admin.call(REQUEST, "search", [[["name", "=", `Phone${TAG}`], ["state", "=", "submitted"]]]);
        return (tiles === true && form === true && id.length === 1) || {tiles, form, id};
    });
    const bram = await sit("bram", {phone: true});
    await check("P02", "phone: Approve and Refuse are on the card and on the first screen", async () => {
        const {page} = bram;
        await bram.go("odoo/to-approve");
        const card = page.locator(".o_kanban_record", {hasText: `Phone${TAG}`});
        await card.locator("button[name=action_refuse]").waitFor();
        const cards = await fits(bram);
        await shot(bram, "phone-to-approve");
        await card.getByText(`Phone${TAG}`).click();
        await page.waitForSelector(".o_form_view");
        await bram.settle();
        const form = await fits(bram);
        await shot(bram, "phone-request");
        const box = await button(bram, "action_approve").boundingBox();
        await button(bram, "action_approve").click();
        await bram.settle();
        const [id] = await admin.call(REQUEST, "search", [[["name", "=", `Phone${TAG}`]]]);
        const good = cards === true && form === true && box.y < 844 && (await state(id)) === "approved";
        return good || {cards, form, box};
    });
    await check("P03", "no error on the phone", () => [complaints(anna), complaints(bram)].find((c) => c !== true));
}

async function purchase() {
    if (!(await admin.count("ir.module.module", [["name", "=", "pan_approvals_purchase"], ["state", "=", "installed"]]))) {
        return;
    }
    await person("bo", `Bo Buyer${TAG}`, ["purchase.group_purchase_user"]);
    const [anna, bram] = [await rpc("anna"), await rpc("bram")];
    const product = await admin.create("product.product", {name: `Screen${TAG}`});
    const vendor = await admin.create("res.partner", {name: `Desk Supplies${TAG}`});
    const [type] = await admin.call("pan.approval.type", "copy", [[await admin.ref("pan_approvals.type_purchase")]]);
    await admin.call("pan.approval.type", "write", [
        [type],
        {name: `Order${TAG}`, choose_approvers: "no", approver_ids: [[0, 0, {user_id: people.bram.id}]]},
    ]);
    const lines = [[0, 0, {product_id: product, quantity: 3}]];
    const id = await ask(anna, {name: `Screens${TAG}`, type_id: type, line_ids: lines});
    await approve(bram, id);
    const seat = await sit("bo");
    const {page} = seat;
    await check("O01", "buyer finds the approved request and creates the order", async () => {
        await seat.go("odoo/approved-requests");
        await page.locator(".o_data_row", {hasText: `Screens${TAG}`}).locator("[name=name]").click();
        await button(seat, "action_create_order").click();
        await page.waitForSelector(".modal .o_data_row");
        await page.locator(".modal .o_data_cell[name=vendor_id]").click();
        await pick(seat, "vendor_id", `Desk Supplies${TAG}`);
        await page.click(".modal button[name=action_create_order]");
        await page.waitForSelector(".o_form_view button[name=action_pan_view_approvals]");
        await seat.settle();
        await shot(seat, "purchase-order");
        const orders = await admin.count("purchase.order", [["partner_id", "=", vendor]]);
        return orders === 1 || `${orders} orders`;
    });
    await check("O02", "two buyers in the same moment make one order", async () => {
        const again = await ask(anna, {type_id: type, line_ids: [[0, 0, {product_id: product, vendor_id: vendor}]]});
        await approve(bram, again);
        const buyers = [await rpc("bo"), await rpc("bo")];
        await Promise.all(buyers.map((who) => who.call(REQUEST, "action_create_order", [[again]])));
        return (await admin.get(REQUEST, again, "order_count")) === 1;
    });
    await check("O04", "buyer chooses the product of a line that is only described", async () => {
        const wish = await ask(anna, {name: `Lamp${TAG}`, type_id: type, line_ids: [[0, 0, {name: "A warm lamp"}]]});
        await approve(bram, wish);
        await seat.go(`odoo/approved-requests/${wish}`);
        await button(seat, "action_create_order").click();
        await page.locator(".modal .o_data_cell[name=product_id]").click();
        await pick(seat, "product_id", `Screen${TAG}`);
        await page.locator(".modal .o_data_cell[name=vendor_id]").click();
        await pick(seat, "vendor_id", `Desk Supplies${TAG}`);
        await shot(seat, "create-rfq");
        await page.click(".modal button[name=action_create_order]");
        await page.waitForSelector(".o_form_view button[name=action_pan_view_approvals]");
        const lines = await page.locator(".o_field_widget[name=order_line]").innerText();
        return lines.includes("A warm lamp") || lines;
    });
    await check("O05", "buyer leaves out what is no product yet, and orders the rest", async () => {
        const lines = [
            [0, 0, {product_id: product, vendor_id: vendor}],
            [0, 0, {name: "Something green"}],
        ];
        const part = await ask(anna, {name: `Partly${TAG}`, type_id: type, line_ids: lines});
        await approve(bram, part);
        await seat.go(`odoo/approved-requests/${part}`);
        await button(seat, "action_create_order").click();
        await page.locator(".modal .o_data_row [name=leave_out] input").click();
        await shot(seat, "leave-out");
        await page.click(".modal button[name=action_create_order]");
        await page.waitForSelector(".o_form_view button[name=action_pan_view_approvals]");
        await seat.go("odoo/approved-requests");
        await page.locator(".o_data_row", {hasText: `Partly${TAG}`}).waitFor(); // the filter To Order is on
        return (await admin.get(REQUEST, part, "order_count")) === 1;
    });
    await check("O03", "no error on the buyer's screens", () => complaints(seat));
}

(async () => {
    admin = await new Session().login("admin");
    if (await admin.count("res.users", [["login", "=like", "anna\\_%"]])) {
        TAG = ` ${RUN}`;
        PREFIX = `EQ${RUN}-`;
    }
    await person("anna", `Anna Asker${TAG}`);
    await person("bram", `Bram Boss${TAG}`);
    await person("carla", `Carla Chief${TAG}`);
    await person("mees", `Mees Manager${TAG}`, ["pan_approvals.group_pan_approvals_manager"]);
    await manager();
    if (kind) {
        const id = await employee();
        await approver(id);
        await search();
        await hasty();
        await clumsy();
        await phone();
        await purchase();
    }
    await Promise.all(seats.map((seat) => seat.close()));
    await quit();
    done();
})();
