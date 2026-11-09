const HERO = "<section class=\"hero\"><div><div class=\"eyebrow\"><span class=\"dot\"></span> FOR THE NIGHTS THAT BECOME STORIES</div><h1>Stay out.<br>Find <em>your</em><br>kind of night.</h1><p>Small venues. Big feelings. Discover the gigs, gatherings and late-night plans worth leaving the house for.</p><a class=\"cta\" href=\"/discover\" data-link>Find your night <span>\u2197</span></a><span class=\"smallnote\">Good company. Questionable bedtimes.</span></div><div class=\"collage\"><div class=\"poster\"><img src=\"https://images.unsplash.com/photo-1514525253161-7a46d19cd819?auto=format&fit=crop&w=1000&q=85\" alt=\"A crowd beneath warm concert lights\"><div class=\"poster-copy\"><small>THE AFTER HOURS EDIT</small><h2>A little louder.<br>A little later.</h2><p>Your next favourite memory is out there.</p></div></div><div class=\"badge\">LESS SCROLLING.<br>MORE<br>GOING OUT. \u2197</div><div class=\"ticket\"><span class=\"star\">\u2733</span><div><small>ADMIT ONE ADVENTUROUS SOUL</small><b>Meet you after hours.</b><small>NO ORDINARY NIGHTS</small></div></div></div></section>";
const EDITORIAL = "<section class=\"editorial\" id=\"our-kind\"><div class=\"text\"><div class=\"eyebrow\">NOT JUST ANOTHER NIGHT OUT</div><h2>For your \u201Cshall we?\u201D era.</h2><p>The tiny gig you'll talk about for weeks. A film under the stars. The comedian you can say you saw first. We like our nights with a little character. We think you will too.</p><a href=\"/discover\" data-link>Let's make a plan \u2197</a></div><div class=\"quote\">\u201CWe were only going<br>out for one.\u201D<br>\u2014 Every great night, ever.</div></section>";
let me = null, events = [], saves = [], filter = "all", search = "", when = "all";
const app = document.querySelector("#app"), esc = s => String(s ?? "").replace(/[&<>"']/g, x => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "\"": "&quot;",
    "'": "&#39;"
}[x]));
const money = n => new Intl.NumberFormat("en-IE", {
    style: "currency",
    currency: "EUR"
}).format(n / 100), date = s => new Date(s).toLocaleString("en-IE", {
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit"
}), img = e => `https://images.unsplash.com/${e.image}?auto=format&fit=crop&w=850&q=85`;
async function api(path, method = "GET", data) {
    let r = await fetch("/api" + path, {
        method,
        headers: {
            "Content-Type": "application/json"
        },
        body: data === undefined ? undefined : JSON.stringify(data)
    });
    let v = await r.json();
    if (!r.ok)
        throw Error(v.error || "Something went wrong.");
    return v;
}
function notify(s) {
    const t = document.querySelector("#toast");
    t.textContent = s;
    t.classList.remove("hidden");
    setTimeout(() => t.classList.add("hidden"), 3500);
}
async function refresh() {
    [
        me,
        events
    ] = await Promise.all([
        api("/me"),
        api("/events")
    ]);
    saves = me ? await api("/saves") : [];
    shell();
}
async function loadTemplates() {
    const paths = ["/templates/header.html", "/templates/footer.html"];
    const responses = await Promise.all(paths.map(path => fetch(path)));
    if (responses.some(r => !r.ok)) throw Error("Could not load header/footer templates.");
    const [header, footer] = await Promise.all(responses.map(r => r.text()));
    document.querySelector("#nav").innerHTML = header;
    document.querySelector("#footer").innerHTML = footer;
    shell();
}
function shell() {
    const savedLink = document.querySelector("#savedLink");
    const guestNav = document.querySelector("#guestNav");
    const userNav = document.querySelector("#userNav");
    if (!savedLink || !guestNav || !userNav) return;
    savedLink.textContent = `The Maybe List ♡ ${saves.length || ""}`;
    guestNav.style.display = me ? "none" : "contents";
    userNav.innerHTML = me ? `<a href="/tickets" data-link>My Tickets</a>${me.role === "admin" ? '<a href="/admin" data-link class="optional">Admin</a>' : ""}${["host", "admin"].includes(me.role) ? '<a href="/host" data-link class="optional">Host studio</a>' : ""}<a class="outline" href="/profile" data-link>${esc(me.name.split(" ")[0])}</a>` : "";
}
async function loadPageTemplate(name) {
    const response = await fetch(`/templates/pages/${name}.html`);
    if (!response.ok) throw Error("Could not load the " + name + " page.");
    app.innerHTML = await response.text();
}
function go(path) {
    history.pushState({}, "", path);
    window.scrollTo(0, 0);
    render();
}
document.addEventListener("click", e => {
    const a = e.target.closest("a[data-link]");
    if (a && !e.ctrlKey && !e.metaKey) {
        e.preventDefault();
        go(a.getAttribute("href"));
    }
});
window.onpopstate = () => render();
function page(title, intro, content) {
    app.innerHTML = `<main class="page"><div class="eyebrow">AFTER HOURS / ${esc(title.toUpperCase())}</div><h1>${esc(title)}</h1>${intro ? `<p class="intro">${intro}</p>` : ""}${content}</main>`;
    document.title = title + " \u00B7 After Hours";
}
function auth(requiredRole) {
    if (!me) {
        go("/login?next=" + encodeURIComponent(location.pathname));
        return false;
    }
    if (requiredRole && !requiredRole.includes(me.role)) {
        page("A different door", "This area is for hosts and administrators.", "<a class=\"cta\" href=\"/discover\" data-link>Discover events \u2197</a>");
        return false;
    }
    return true;
}
function bindForm(id, fn) {
    const f = document.getElementById(id);
    f.onsubmit = async (e) => {
        e.preventDefault();
        const b = f.querySelector("[type=submit]");
        b.disabled = true;
        f.querySelector(".error")?.remove();
        f.querySelector(".success")?.remove();
        try {
            await fn(Object.fromEntries(new FormData(f)));
        }
        catch (err) {
            const p = document.createElement("p");
            p.className = "error";
            p.setAttribute("role", "alert");
            p.textContent = err.message;
            f.prepend(p);
        }
        finally {
            b.disabled = false;
        }
    };
}
function cards(list) {
    return list.length ? `<div class="grid">${list.map(e => `<article class="event"><div class="art"><a href="/events/${e.id}" data-link><img src="${img(e)}" alt="Atmosphere for ${esc(e.title)}" loading="lazy"><span class="type">${esc(e.category.toUpperCase())}</span><span class="art-title">${esc(e.title)}</span></a><button class="save ${saves.includes(e.id) ? "on" : ""}" data-save="${e.id}" aria-label="${saves.includes(e.id) ? "Unsave" : "Save"} ${esc(e.title)}" aria-pressed="${saves.includes(e.id)}">${saves.includes(e.id) ? "\u2665" : "\u2661"}</button></div><div class="when">${date(e.date)}</div><h3><a href="/events/${e.id}" data-link>${esc(e.title)}</a></h3><div class="meta"><span>${esc(e.venue)}</span><span class="price">${money(e.price)} ↗</span></div></article>`).join("")}</div>` : "<p class=\"empty\">No events here yet. Try a different filter or <a href=\"/discover\" data-link>explore all events</a>.</p>";
}
app.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-save]");
    if (!b)
        return;
    if (!auth())
        return;
    try {
        await api("/saves", "POST", {
            event_id: +b.dataset.save
        });
        saves = await api("/saves");
        shell();
        render(false);
    }
    catch (err) {
        notify(err.message);
    }
});
async function discover(savedOnly = false) {
    await loadPageTemplate("discover");
    document.title = (savedOnly ? "The Maybe List" : "Discover") + " · After Hours";
    document.querySelector("#discover-title").textContent = savedOnly ? "The Maybe List" : "What’s your mood tonight?";
    document.querySelector("#discover-intro").textContent = savedOnly ? "Less forgetting the plan. More making it happen." : "A few very good reasons to leave the house.";
    const searchInput = document.querySelector("#search");
    const categorySelect = document.querySelector("#category");
    const whenSelect = document.querySelector("#when");
    searchInput.value = search;
    categorySelect.value = filter;
    whenSelect.value = when;
    const update = () => {
        search = searchInput.value;
        filter = categorySelect.value;
        when = whenSelect.value;
        const days = when === "week" ? 7 : when === "month" ? 30 : null;
        const now = new Date();
        document.querySelector("#results").innerHTML = cards(events.filter(e =>
            (!savedOnly || saves.includes(e.id)) &&
            (filter === "all" || e.category === filter) &&
            (`${e.title} ${e.venue} ${e.description}`.toLowerCase().includes(search.toLowerCase())) &&
            (!days || (new Date(e.date) >= now && new Date(e.date) <= new Date(+now + days * 86400000)))
        ));
    };
    searchInput.oninput = update;
    categorySelect.onchange = update;
    whenSelect.onchange = update;
    update();
}
async function render() {
    try {
        let path = location.pathname;
        if (path === "/") {
            document.title = "After Hours \u00B7 Find your kind of night";
            app.innerHTML = HERO + `<div class="ticker"><span>LIVE MUSIC</span><span>✳</span><span>LATE-NIGHT CINEMA</span><span>✳</span><span>GOOD COMPANY</span><span>✳</span><span>ONE MORE SONG</span></div><main><div class="sectionhead"><h2>Your next good night.</h2><a href="/discover" data-link>Explore all events ↗</a></div><div style="margin-top:30px">${cards(events.slice(0, 3))}</div>${EDITORIAL}</main>`;
            return;
        }
        if (path === "/discover")
            return await discover();
        if (path === "/saved") {
            if (auth())
                await discover(true);
            return;
        }
        if (path === "/login" || path === "/signup") {
            if (me) {
                go("/profile");
                return;
            }
            const signup = path === "/signup";
            await loadPageTemplate(signup ? "register" : "login");
            document.title = (signup ? "Register" : "Log in") + " · After Hours";
            bindForm("authForm", async (d) => {
                await api(signup ? "/signup" : "/login", "POST", d);
                await refresh();
                const next = new URLSearchParams(location.search).get("next");
                go(next?.startsWith("/") && !next.startsWith("//") ? next : "/discover");
            });
            return;
        }
        let match = path.match(/^\/events\/(\d+)$/);
        if (match) {
            const e = events.find(e => e.id === +match[1]);
            if (!e) return page("Night not found", "This event may be unavailable.", '<a class="cta" href="/discover" data-link>Explore other nights ↗</a>');
            await loadPageTemplate("event-details");
            document.title = e.title + " · After Hours";
            const image = document.querySelector("#event-image");
            image.src = img(e);
            image.alt = "Atmosphere for " + e.title;
            document.querySelector("#event-category").textContent = e.category;
            document.querySelector("#event-title").textContent = e.title;
            document.querySelector("#event-description").textContent = e.description;
            const meta = document.querySelector("#event-meta");
            meta.innerHTML = `${date(e.date)}<br>${esc(e.venue)}<br>Hosted by ${esc(e.host)}`;
            document.querySelector("#event-availability").textContent = Math.max(0, e.capacity - e.booked) + " places left";
            document.querySelector("#event-price").textContent = money(e.price) + " per ticket";
            const bookLink = document.querySelector("#event-book");
            bookLink.href = "/book/" + e.id;
            bookLink.textContent = e.capacity > e.booked ? "Book your night ↗" : "View availability";
            const saveButton = document.querySelector("#event-save");
            saveButton.dataset.save = e.id;
            saveButton.textContent = saves.includes(e.id) ? "Saved ♥" : "Save ♡";
            return;
        }
        match = path.match(/^\/book\/(\d+)$/);
        if (match) {
            if (!auth()) return;
            const e = events.find(e => e.id === +match[1]);
            if (!e) return page("Night unavailable", "Please choose another event.", "");
            await loadPageTemplate("booking");
            document.title = "Book " + e.title + " · After Hours";
            document.querySelector("#booking-intro").textContent = e.title;
            const left = e.capacity - e.booked;
            document.querySelector("#booking-content").innerHTML = left <= 0
                ? '<p class="panel">This event is sold out.</p>'
                : `<form id="bookForm" class="panel narrow"><h2 style="font-size:28px">${esc(e.title)}</h2><p>${date(e.date)}<br>${esc(e.venue)}</p><label>Tickets<select name="quantity" id="quantity">${Array.from({length: Math.min(6, left)}, (_, i) => `<option value="${i + 1}">${i + 1}</option>`).join("")}</select></label><p>Total: <b id="total">${money(e.price)}</b></p><p class="muted">Booked as ${esc(me.name)}. This is a simulated booking; no payment details are collected.</p><button class="cta" type="submit">Confirm booking ↗</button></form>`;
            if (left > 0) {
                document.querySelector("#quantity").onchange = ev => document.querySelector("#total").textContent = money(e.price * +ev.target.value);
                bindForm("bookForm", async d => {
                    const b = await api("/bookings", "POST", {event_id: e.id, quantity: +d.quantity});
                    await refresh();
                    go("/confirmation/" + b.id);
                });
            }
            return;
        }
        if (path === "/tickets" || /^\/(ticket|confirmation)\/\d+$/.test(path)) {
            if (!auth())
                return;
            const bookings = await api("/bookings");
            match = path.match(/^\/(ticket|confirmation)\/(\d+)$/);
            if (match) {
                const b = bookings.find(b => b.id === +match[2]);
                if (!b) return page("Ticket not found", "This booking is not available for your account.", "");
                await loadPageTemplate(match[1] === "confirmation" ? "confirmation" : "ticket");
                document.title = (match[1] === "confirmation" ? "Booking confirmed" : "Your ticket") + " · After Hours";
                document.querySelector("#booking-ticket").innerHTML = `<div class="ticketbox narrow"><div class="eyebrow" style="color:#65394e">AFTER HOURS / ${esc(b.status)}</div><h2>${esc(b.title)}</h2><p>${date(b.date)}<br>${esc(b.venue)}</p><p>${b.quantity} guest(s) · ${esc(me.name)} · ${money(b.price * b.quantity)}</p><hr><p>Booking #${b.id}</p><p class="ticketref">${esc(b.token)}</p><p>${b.checked_in ? "✓ Checked in" : b.status === "cancelled" ? "Cancelled — not valid for entry" : "Ready for check-in"}</p></div>`;
                document.querySelector("#print").onclick = () => window.print();
                return;
            }
            await loadPageTemplate("my-tickets");
            document.title = "My Tickets · After Hours";
            document.querySelector("#tickets-list").innerHTML = bookings.length
                ? bookings.map(b => `<div class="panel"><div class="row between"><div><span class="status">${esc(b.status)} ${b.checked_in ? "· checked in" : ""}</span><h2 style="font-size:29px;margin-top:8px">${esc(b.title)}</h2><p class="muted">${date(b.date)} · ${esc(b.venue)}<br>${b.quantity} ticket(s) · ${money(b.price * b.quantity)}</p></div><div class="row"><a class="outline" href="/ticket/${b.id}" data-link>View ticket</a>${b.status === "confirmed" && !b.checked_in ? `<button class="mini danger" data-cancel="${b.id}">Cancel booking</button>` : ""}</div></div></div>`).join("")
                : '<div class="panel"><p>No tickets yet. Let’s find your next night.</p><a class="cta" href="/discover" data-link>Discover events ↗</a></div>';
            document.querySelectorAll("[data-cancel]").forEach(b => b.onclick = async () => {
                if (!confirm("Cancel this booking? Your tickets will no longer be valid."))
                    return;
                try {
                    await api("/bookings/" + b.dataset.cancel + "/cancel", "POST", {});
                    await refresh();
                    render();
                    notify("Booking cancelled.");
                }
                catch (e) {
                    notify(e.message);
                }
            });
            return;
        }
        if (path === "/profile") {
            if (!auth())
                return;
            page("Your corner.", "The person behind the plans.", `<div class="subnav"><a href="/tickets" data-link>My Tickets</a><a href="/saved" data-link>The Maybe List</a>${[
                "host",
                "admin"
            ].includes(me.role) ? "<a href=\"/host\" data-link>Host studio</a>" : ""}${me.role === "admin" ? "<a href=\"/admin\" data-link>Administration</a>" : ""}</div><form class="panel narrow" id="profileForm"><label>Your name<input name="name" value="${esc(me.name)}" required maxlength="100"></label><p class="muted">${esc(me.email)} · ${esc(me.role)}</p><button class="cta" type="submit">Save profile ↗</button></form><button class="outline" id="logout">Log out</button>`);
            bindForm("profileForm", async (d) => {
                await api("/profile", "PATCH", d);
                await refresh();
                notify("Profile updated.");
                render();
            });
            if (me.role === "guest") {
                const request = await api("/host-request");
                const area = document.createElement("section");
                area.className = "panel narrow";
                if (request?.status === "pending") {
                    area.innerHTML = `<h2>Become a host</h2><p>Your request is awaiting administrator review.</p><p class="muted">Submitted: ${esc(request.created)}</p>`;
                } else {
                    area.innerHTML = `<h2>Become a host</h2>${request?.status === "rejected" ? '<p>Your previous request was declined. You can submit another application.</p>' : '<p>Want to organise events on After Hours? Apply for Host access.</p>'}<form id="hostRequestForm"><label>Why would you like to host events?<textarea name="reason" required minlength="20" maxlength="1000" rows="5" placeholder="Tell us about the events you plan to organise"></textarea></label><button class="cta" type="submit">Request Host Access ↗</button></form>`;
                }
                document.querySelector("#app main")?.appendChild(area);
                if (!document.querySelector("#app main")) app.appendChild(area);
                if (!request || request.status === "rejected") {
                    bindForm("hostRequestForm", async d => {
                        await api("/host-request", "POST", d);
                        notify("Host request submitted."); await render();
                    });
                }
            }
            document.querySelector("#logout").onclick = async () => {
                await api("/logout", "POST", {});
                await refresh();
                go("/");
            };
            return;
        }
        if (path === "/host") {
            if (!auth([
                "host",
                "admin"
            ]))
                return;
            const list = await api("/host/events");
            page("The host studio.", "Give people a good reason to go out.", `<div class="subnav"><a href="/host/new" data-link>Create event ↗</a><a href="/checkin" data-link>Door check-in</a>${me.role === "admin" ? "<a href=\"/admin\" data-link>Manage users</a>" : ""}</div><div class="row"><span class="pill">${list.length} events</span><span class="pill">${list.reduce((n, e) => n + e.booked, 0)} confirmed guests</span></div>${list.length ? list.map(e => `<div class="panel"><div class="row between"><div><span class="status">${esc(e.status)} · ${esc(e.category)}</span><h2 style="font-size:28px;margin-top:10px">${esc(e.title)}</h2><p class="muted">${date(e.date)} · ${e.booked}/${e.capacity} places booked</p></div><div class="row"><a class="outline" href="/host/edit/${e.id}" data-link>Edit</a><a class="outline" href="/host/attendees/${e.id}" data-link>Attendees</a><button class="mini danger" data-delete="${e.id}">Delete</button></div></div></div>`).join("") : "<p class=\"panel\">Your first good night starts with an event. Choose Create event to begin.</p>"}`);
            document.querySelectorAll("[data-delete]").forEach(b => b.onclick = async () => {
                if (!confirm("Delete this event? Events with bookings must be cancelled instead."))
                    return;
                try {
                    await api("/host/events/" + b.dataset.delete, "DELETE");
                    await refresh();
                    render();
                    notify("Event deleted.");
                }
                catch (e) {
                    notify(e.message);
                }
            });
            return;
        }
        if (path === "/host/new" || /^\/host\/edit\/\d+$/.test(path)) {
            if (!auth([
                "host",
                "admin"
            ]))
                return;
            const eid = +path.split("/").pop();
            let e = {
                title: "",
                category: "music",
                date: "2026-12-01T20:00",
                venue: "",
                price: 0,
                capacity: 50,
                description: "",
                image: "photo-1514525253161-7a46d19cd819",
                status: "draft"
            };
            if (eid) {
                e = (await api("/host/events")).find(x => x.id === eid);
                if (!e)
                    return page("Event not found", "You cannot edit this event.", "");
            }
            page(eid ? "Set the scene." : "Create a good night.", "Draft it, make it yours, then publish when you\u2019re ready.", `<form class="panel" id="eventForm"><div class="formgrid"><label>Event title<input name="title" required value="${esc(e.title)}"></label><label>Category<select name="category">${[
                "music",
                "cinema",
                "comedy",
                "social",
                "arts"
            ].map(x => `<option ${e.category === x ? "selected" : ""}>${x}</option>`).join("")}</select></label><label>Date and time<input type="datetime-local" name="date" required value="${esc(e.date)}"></label><label>Venue<input name="venue" required value="${esc(e.venue)}"></label><label>Price in euro<input name="price" type="number" min="0" step="0.01" required value="${e.price / 100}"></label><label>Capacity<input name="capacity" type="number" min="1" required value="${e.capacity}"></label></div><label>Description<textarea name="description" required>${esc(e.description)}</textarea></label><div class="formgrid"><label>Cover image<select name="image">${[
                [
                    "photo-1514525253161-7a46d19cd819",
                    "Concert lights"
                ],
                [
                    "photo-1516280440614-37939bbacd81",
                    "Live performance"
                ],
                [
                    "photo-1478720568477-152d9b164e26",
                    "Cinema"
                ],
                [
                    "photo-1516450360452-9312f5e86fc7",
                    "Stage microphone"
                ],
                [
                    "photo-1511795409834-ef04bbd61622",
                    "Gathering"
                ]
            ].map(([v, t]) => `<option value="${v}" ${e.image === v ? "selected" : ""}>${t}</option>`).join("")}</select></label><label>Status<select name="status">${[
                "draft",
                "published",
                "cancelled"
            ].map(x => `<option ${e.status === x ? "selected" : ""}>${x}</option>`).join("")}</select></label></div><p class="muted">Cancelling an event also cancels its bookings. Existing booking history is preserved.</p><button class="cta" type="submit">Save event ↗</button> <a class="outline" href="/host" data-link>Back to studio</a></form>`);
            bindForm("eventForm", async (d) => {
                await api("/host/events" + (eid ? "/" + eid : ""), eid ? "PATCH" : "POST", d);
                await refresh();
                go("/host");
                notify("Event saved.");
            });
            return;
        }
        match = path.match(/^\/host\/attendees\/(\d+)$/);
        if (match) {
            if (!auth([
                "host",
                "admin"
            ]))
                return;
            const list = await api("/host/events/" + match[1] + "/attendees");
            page("Who\u2019s coming?", "Booking history and arrival status for this event.", `<div class="subnav"><a href="/host" data-link>← Host studio</a><a href="/checkin" data-link>Door check-in</a></div><div class="panel tablewrap"><table><thead><tr><th>Guest</th><th>Tickets</th><th>Status</th><th>Arrival</th></tr></thead><tbody>${list.map(b => `<tr><td>${esc(b.name)}<br><span class="muted">${esc(b.email)}</span></td><td>${b.quantity}</td><td>${esc(b.status)}</td><td>${b.checked_in ? "Checked in" : "Not checked in"}</td></tr>`).join("") || "<tr><td colspan=\"4\">No bookings yet.</td></tr>"}</tbody></table></div>`);
            return;
        }
        if (path === "/checkin") {
            if (!auth([
                "host",
                "admin"
            ]))
                return;
            page("You\u2019re on the list.", "Check in guests for the events you manage.", `<form id="checkForm" class="panel narrow"><label>Ticket reference<input name="token" required placeholder="Paste the reference from the guest’s ticket" autocomplete="off"></label><button class="cta" type="submit">Check in guests ↗</button><div id="checkResult"></div></form>`);
            bindForm("checkForm", async (d) => {
                const r = await api("/checkin", "POST", d);
                document.querySelector("#checkResult").innerHTML = `<p class="success">${esc(r.message)}</p>`;
                document.querySelector("[name=token]").value = "";
            });
            return;
        }
        if (path === "/admin") {
            if (!auth(["admin"])) return;
            await loadPageTemplate("admin");
            document.title = "Administration · After Hours";
            const [overview, users, allEvents, bookings, logs] = await Promise.all([
                api("/admin/overview"), api("/admin/users"), api("/admin/events"),
                api("/admin/bookings"), api("/admin/audit")
            ]);
            for (const [id, value] of Object.entries({
                "admin-user-count": overview.users, "admin-host-count": overview.hosts,
                "admin-event-count": overview.published, "admin-pending-count": overview.pending,
                "admin-booking-count": overview.bookings
            })) document.getElementById(id).textContent = value;

            const tbody = document.getElementById("admin-users-body");
            function drawUsers(term = "") {
                const matches = users.filter(u => `${u.name} ${u.email}`.toLowerCase().includes(term.toLowerCase()));
                tbody.innerHTML = matches.map(u => `<tr><td>${u.id}</td><td>${esc(u.name)}</td><td>${esc(u.email)}</td><td><select data-role="${u.id}" aria-label="Role for ${esc(u.name)}" ${u.id === me.id ? "disabled" : ""}>${["guest", "host", "admin"].map(r => `<option value="${r}" ${u.role === r ? "selected" : ""}>${r}</option>`).join("")}</select></td></tr>`).join("") || '<tr><td colspan="4">No matching accounts.</td></tr>';
                tbody.querySelectorAll("[data-role]").forEach(select => {
                    select.addEventListener("change", async () => {
                        select.disabled = true;
                        try {
                            await api("/admin/users/" + select.dataset.role, "PATCH", {role: select.value});
                            notify("Role updated and logged."); await refresh(); await render();
                        } catch (error) { notify(error.message); await render(); }
                    });
                });
            }
            drawUsers();
            document.getElementById("admin-user-search").addEventListener("input", e => drawUsers(e.target.value));
            document.getElementById("admin-events-body").innerHTML = allEvents.map(e => `<tr>
                <td><strong>${esc(e.title)}</strong><br><small>${esc(e.venue)}</small></td>
                <td>${esc(e.host_name)}<br><small>${esc(e.host_email)}</small></td>
                <td>${esc(e.date)}</td><td><span class="status">${esc(e.status)}</span></td>
                <td>${e.status === "pending" ? `<button class="mini" data-moderate="${e.id}" data-status="published">Approve</button> <button class="mini danger" data-moderate="${e.id}" data-status="rejected">Reject</button>` : "—"}</td>
            </tr>`).join("") || '<tr><td colspan="5">No events.</td></tr>';
            document.querySelectorAll("[data-moderate]").forEach(button => button.addEventListener("click", async () => {
                const action = button.dataset.status;
                if (!confirm(`${action === "published" ? "Approve" : "Reject"} this event?`)) return;
                button.disabled = true;
                try {
                    await api(`/admin/events/${button.dataset.moderate}/moderate`, "PATCH", {status: action});
                    await refresh(); await render(); notify("Moderation decision saved and logged.");
                } catch (error) { button.disabled = false; notify(error.message); }
            }));
            document.getElementById("admin-bookings-body").innerHTML = bookings.map(b => `<tr><td>#${b.id}</td><td>${esc(b.user_name)}<br><small>${esc(b.user_email)}</small></td><td>${esc(b.event_title)}</td><td>${b.quantity}</td><td>${esc(b.status)}</td><td>${b.checked_in ? "Yes" : "No"}</td></tr>`).join("") || '<tr><td colspan="6">No bookings yet.</td></tr>';
            const hostRequests = await api("/admin/host-requests");
            document.getElementById("admin-host-requests-body").innerHTML = hostRequests.map(r => `<tr><td>${esc(r.name)}<br><small>${esc(r.email)}</small></td><td>${esc(r.reason)}</td><td>${esc(r.created)}</td><td>${esc(r.status)}</td><td>${r.status === "pending" ? `<button class="mini" data-host-request="${r.id}" data-decision="approved">Approve</button> <button class="mini danger" data-host-request="${r.id}" data-decision="rejected">Reject</button>` : "—"}</td></tr>`).join("") || '<tr><td colspan="5">No host applications.</td></tr>';
            document.querySelectorAll("[data-host-request]").forEach(button => button.addEventListener("click", async () => {
                if (!confirm(`${button.dataset.decision === "approved" ? "Approve" : "Reject"} this Host request?`)) return;
                button.disabled = true;
                try {
                    await api(`/admin/host-requests/${button.dataset.hostRequest}/review`, "PATCH", {decision: button.dataset.decision});
                    notify("Host request reviewed and logged."); await refresh(); await render();
                } catch (error) { button.disabled = false; notify(error.message); }
            }));
            document.getElementById("admin-audit-body").innerHTML = logs.map(a => `<tr><td>${esc(a.created)}</td><td>${esc(a.actor_email)}</td><td>${esc(a.action)}</td><td>${esc(a.target_type)} #${a.target_id}</td><td>${esc(a.details)}</td></tr>`).join("") || '<tr><td colspan="5">No actions logged yet.</td></tr>';
            return;
        }
        const info = {
            about: [
                "Our kind of night.",
                "For your \u201Cshall we?\u201D era.",
                `<h2>Good nights have character.</h2><p>The tiny gig you’ll talk about for weeks. A film after dark. The comedian you can say you saw first. After Hours brings those plans together with a little personality.</p><h2>A local project with big night-out energy.</h2><p>This is a fictional coursework application. Events, venues and demo identities are synthetic. Bookings are simulated and no payment processor is connected.</p><a class="cta" href="/discover" data-link>Find your night ↗</a>`
            ],
            help: [
                "A little help.",
                "Answers before you head out.",
                `<h2>How do I book?</h2><p>Create an account or use the guest demo account, choose an event, select up to six tickets and confirm. Your booking appears in My Tickets. No payment is taken.</p><h2>Where is my ticket?</h2><p>Open My Tickets, then View ticket. You can print it or show its reference to the host. There are no email confirmations in this local version.</p><h2>Can I cancel?</h2><p>Yes. Choose Cancel booking in My Tickets before check-in. Cancelled tickets cannot be used at the door.</p><h2>How do I host?</h2><p>Choose a host account when signing up, or use the host demo. The host studio lets you create drafts, publish events, view attendees and check guests in by ticket reference.</p><h2>Contact</h2><p>This prototype has no monitored inbox. For coursework questions, contact your project team through your existing group channel.</p>`
            ],
            privacy: [
                "Your information.",
                "Privacy information for the local demonstration.",
                `<h2>What is stored</h2><p>The local SQLite database stores account names, email addresses, password hashes, roles, saved events and booking records. It also stores events and their hosts. Login sessions are kept in server memory and end when the server restarts.</p><h2>Where it goes</h2><p>There is no email or payment integration. Event images load from Unsplash and fonts load from Google Fonts, so your browser connects to those services. Use synthetic personal details only.</p><h2>Changing and removing data</h2><p>You can update your display name, remove saved events and cancel bookings. Account deletion and data export are not implemented in v0. The project team can reset the local database after stopping the app; a reset removes all demo records.</p><h2>Development status</h2><p>This is a functional baseline awaiting dedicated security and privacy assessment. This page describes the implementation; it is not a production privacy policy or a compliance claim.</p>`
            ],
            terms: [
                "The small print.",
                "Demonstration terms for a fictional night out.",
                `<h2>A coursework demonstration</h2><p>All listed events and venues are fictional. Booking confirmations and ticket references do not grant admission to any real event. No money is charged or refunded.</p><h2>Use the local environment</h2><p>Use synthetic data and test only accounts and systems your group owns or is authorised to assess. Do not reuse a real password or publish the local demo with its seeded accounts.</p><h2>Booking rules</h2><p>Bookings allow one to six tickets subject to availability. Cancellation releases the places. A checked-in booking cannot be cancelled through the guest interface. A booking reference admits the entire booked party in one action.</p><h2>Baseline limitations</h2><p>This version has no real payments, email delivery, ticket transfers or QR scanner. It is not production-ready; dedicated security controls and independent verification belong to later project stages.</p>`
            ]
        };
        const key = path.slice(1);
        if (info[key]) {
            page(info[key][0], info[key][1], `<article class="panel aboutcopy">${info[key][2]}</article>`);
            return;
        }
        page("Wrong turn, good night.", "We couldn\u2019t find that page.", "<a class=\"cta\" href=\"/discover\" data-link>Back to discover \u2197</a>");
    }
    catch (e) {
        page("A pause in the plans.", e.message, "<a class=\"cta\" href=\"/\" data-link>Back home \u2197</a>");
    }
}
document.addEventListener("click", e => {
    if (e.target.closest("#backToTop")) {
        e.preventDefault();
        window.scrollTo({top: 0, behavior: "smooth"});
    }
});
loadTemplates().then(refresh).then(render).catch(e => page("Could not connect", e.message, "<p>Start the local application server, then reload this page.</p>"));
