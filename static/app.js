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
    timeZone: "Europe/Dublin",
    weekday: "short",
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit"
});
// Images are selected by server-validated Unsplash photo IDs, never arbitrary URLs.
const SAFE_IMAGE_ID = /^photo-[A-Za-z0-9-]{1,80}$/;
const FALLBACK_IMAGE_ID = "photo-1514525253161-7a46d19cd819";
const img = e => {
    const id = typeof e?.image === "string" && SAFE_IMAGE_ID.test(e.image)
        ? e.image : FALLBACK_IMAGE_ID;
    return `https://images.unsplash.com/${id}?auto=format&fit=crop&w=850&q=85`;
};
async function api(path, method = "GET", data) {
    const headers = {"Content-Type": "application/json"};
    if (method !== "GET")
        headers["X-CSRF-Token"] = (await api("/session")).csrf;
    const r = await fetch("/api" + path, {
        method,
        headers,
        body: data === undefined ? undefined : JSON.stringify(data)
    });
    let v = await r.json();
    if (!r.ok)
        throw Error(v.error || "Something went wrong.");
    return v;
}
function enrollmentCredentials() {
    const alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZ234567";
    const seed = crypto.getRandomValues(new Uint8Array(20));
    const bits = Array.from(seed, byte => byte.toString(2).padStart(8, "0")).join("");
    const secret = bits.match(/.{5}/g).map(group => alphabet[parseInt(group, 2)]).join("");
    const recovery = Array.from({length: 8}, () =>
        hex(crypto.getRandomValues(new Uint8Array(16)))
    );
    return {secret, recovery};
}

function hex(bytes) {
    return Array.from(bytes, byte => byte.toString(16).padStart(2, "0")).join("");
}

function renderMfa(stage) {
    const enrolling = stage === "enroll";
    const credentials = enrolling ? enrollmentCredentials() : null;
    page("Administrator verification", enrolling
        ? "Set up a time-based code in your authenticator app."
        : "Enter the current six-digit code from your authenticator app.", `
        <form class="panel narrow" id="mfaForm">
            ${enrolling ? `<p>In your authenticator app, add a time-based entry called After Hours. Use this setup key.</p>
                <p><code>${esc(credentials.secret)}</code></p>
                <p>Save these single-use recovery codes somewhere private before continuing.</p>
                <ul>${credentials.recovery.map(code => `<li><code>${esc(code)}</code></li>`).join("")}</ul>
                <label>Approval code from the operator<input name="approval" autocomplete="off" required></label>
                <label><input type="checkbox" required> I saved my recovery codes.</label>` : ""}
            <label>Authenticator code<input name="code" inputmode="numeric" autocomplete="one-time-code" pattern="[0-9]{6}" required></label>
            <button type="submit" class="cta">${enrolling ? "Confirm setup" : "Verify"}</button>
        </form>
        ${!enrolling ? `<form class="panel narrow" id="recoveryForm">
            <label>Recovery code<input name="code" autocomplete="off" pattern="[a-f0-9]{32}" required></label>
            <p>Recovery removes the current authenticator. An operator must approve a new setup.</p>
            <button type="submit" class="outline">Recover account</button>
        </form>` : ""}
        <button type="button" class="outline" id="cancelMfa">Cancel sign-in</button>`);
    bindForm("mfaForm", async data => {
        if (enrolling) {
            data.secret = credentials.secret;
            data.recovery_hashes = await Promise.all(credentials.recovery.map(async code => {
                const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(code));
                return hex(new Uint8Array(hash));
            }));
        }
        await api(enrolling ? "/mfa/enroll" : "/mfa/verify", "POST", data);
        await refresh();
        go("/profile");
    });
    if (!enrolling)
        bindForm("recoveryForm", async data => {
            await api("/mfa/recover", "POST", data);
            go("/login");
            notify("Authenticator removed. Ask the operator to approve a new setup.");
        });
    document.querySelector("#cancelMfa").onclick = async () => {
        try {
            await api("/logout", "POST");
            go("/login");
        } catch (error) {
            notify(error.message);
        }
    };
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
function shell() {
    document.querySelector("#nav").innerHTML = `<a class="logo" href="/" data-link>after hours<span>✳</span></a><div class="navlinks"><a href="/discover" data-link>Discover</a><a href="/saved" data-link class="optional">The Maybe List ♡ ${saves.length || ""}</a>${me ? `<a href="/tickets" data-link>My Tickets</a>${[
        "host",
        "admin"
    ].includes(me.role) ? "<a href=\"/host\" data-link class=\"optional\">Host studio</a>" : ""}<a class="outline" href="/profile" data-link>${esc(me.name.split(" ")[0])}</a>` : "<a href=\"/login\" data-link>Log in</a><a class=\"cta\" href=\"/signup\" data-link>Sign up</a>"}</div>`;
    document.querySelector("#footer").innerHTML = `<div class="footgrid"><div><a class="logo" href="/" data-link style="font-size:26px;color:var(--ivory)">after hours<span>✳</span></a><p>Good company. Questionable bedtimes.</p></div><div><b>Explore</b><a href="/discover" data-link>Discover events</a><a href="/saved" data-link>The Maybe List</a><a href="/tickets" data-link>My Tickets</a></div><div><b>For hosts</b><a href="/host" data-link>Host an event</a><a href="/host" data-link>Manage events</a><a href="/about" data-link>Our kind of night</a></div><div><b>The essentials</b><a href="/privacy" data-link>Privacy information</a><a href="/terms" data-link>Terms of use</a><a href="/help" data-link>Help & contact</a></div></div><div class="footerbottom"><p>© 2026 After Hours · Student project · Fictional events · No real payments</p><a href="#top">Back to top ↑</a></div>`;
}
function go(path) {
    // Only local application paths may be used for client-side navigation.
    if (typeof path !== "string" || !path.startsWith("/") ||
        path.startsWith("//") || path.includes("\\") ||
        /[\u0000-\u001f\u007f]/.test(path)) {
        path = "/discover";
    }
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
    return list.length ? `<div class="grid">${list.map(e => `<article class="event"><div class="art"><a href="/events/${e.id}" data-link><img src="${img(e)}" alt="Atmosphere for ${esc(e.title)}" loading="lazy"><span class="type">${esc(e.category.toUpperCase())}</span><span class="art-title">${esc(e.title)}</span></a><button class="save ${saves.includes(e.id) ? "on" : ""}" data-save="${e.id}" aria-label="${saves.includes(e.id) ? "Unsave" : "Save"} ${esc(e.title)}" aria-pressed="${saves.includes(e.id)}">${saves.includes(e.id) ? "\u2665" : "\u2661"}</button></div><div class="when">${date(e.starts_at * 1000)}</div><h3><a href="/events/${e.id}" data-link>${esc(e.title)}</a></h3><div class="meta"><span>${esc(e.venue)}</span><span class="price">${money(e.price)} ↗</span></div></article>`).join("")}</div>` : "<p class=\"empty\">No events here yet. Try a different filter or <a href=\"/discover\" data-link>explore all events</a>.</p>";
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
function discover(savedOnly = false) {
    page(savedOnly ? "The Maybe List" : "What\u2019s your mood tonight?", savedOnly ? "Less forgetting the plan. More making it happen." : "A few very good reasons to leave the house.", `<div class="searchbar"><input id="search" aria-label="Search events" placeholder="Search by event or venue…" value="${esc(search)}"><select id="category" aria-label="Event category"><option value="all">Every kind of night</option>${[
        "music",
        "cinema",
        "comedy",
        "social",
        "arts"
    ].map(c => `<option value="${c}" ${filter === c ? "selected" : ""}>${c[0].toUpperCase() + c.slice(1)}</option>`).join("")}</select><select id="when" aria-label="Event date"><option value="all">Any date</option><option value="week">Next 7 days</option><option value="month">Next 30 days</option></select></div><div id="results"></div>`);
    document.querySelector("#when").value = when;
    const update = () => {
        search = document.querySelector("#search").value;
        filter = document.querySelector("#category").value;
        when = document.querySelector("#when").value;
        const days = when === "week" ? 7 : when === "month" ? 30 : null;
        const now = new Date();
        document.querySelector("#results").innerHTML = cards(events.filter(e => (!savedOnly || saves.includes(e.id)) && (filter === "all" || e.category === filter) && (`${e.title} ${e.venue} ${e.description}`.toLowerCase().includes(search.toLowerCase())) && (!days || (e.starts_at * 1000 >= +now && e.starts_at * 1000 <= +now + days * 86400000))));
    };
    document.querySelector("#search").oninput = update;
    document.querySelector("#category").onchange = update;
    document.querySelector("#when").onchange = update;
    update();
}
async function checkout(eventId) {
    const details = await api("/checkout/" + eventId);
    if (location.pathname !== "/book/" + eventId)
        return;
    const event = events.find(e => e.id === eventId);
    const title = event ? esc(event.title) : "Checkout";
    const previous = details.last_booking
        ? `<p><a href="/confirmation/${details.last_booking}" data-link>View latest booking for this event</a></p>` : "";
    const hold = details.hold;
    if (hold) {
        page("Confirm your booking", title, `
            <form class="panel narrow" id="confirmHold">
                <p>${hold.quantity} ticket(s) · ${money(hold.quantity * hold.unit_price)}</p>
                <p>Time remaining <strong id="countdown" role="timer" aria-live="off"></strong></p>
                <button class="cta" type="submit" id="confirmHoldButton">Confirm booking</button>
                <button class="outline" type="button" id="releaseHold">Release hold</button>
                <div id="holdExpiredMessage" role="status" aria-live="polite" hidden>
                    <p>Your hold has expired. These places are no longer reserved.</p>
                    <button class="outline" type="button" id="retryCheckout">Check availability again</button>
                </div>
                ${previous}
            </form>`);
        const countdown = document.querySelector("#countdown");
        const deadline = performance.now() + (hold.expires - details.server_time) * 1000;
        const confirmButton = document.querySelector("#confirmHoldButton");
        const releaseButton = document.querySelector("#releaseHold");
        const expiredMessage = document.querySelector("#holdExpiredMessage");
        let expired = false;
        const timer = setInterval(updateCountdown, 250);
        document.querySelector("#retryCheckout").onclick = () => checkout(eventId).catch(error => notify(error.message));
        function updateCountdown() {
            if (!countdown.isConnected) {
                clearInterval(timer);
                return;
            }
            const seconds = Math.max(0, Math.ceil((deadline - performance.now()) / 1000));
            countdown.textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
            if (!seconds && !expired) {
                expired = true;
                clearInterval(timer);
                countdown.textContent = "0:00";
                confirmButton.disabled = true;
                releaseButton.disabled = true;
                expiredMessage.hidden = false;
            }
        }
        updateCountdown();
        bindForm("confirmHold", async () => {
            if (expired) {
                await checkout(eventId);
                return;
            }
            try {
                const result = await api("/holds/" + hold.id + "/confirm", "POST", {idempotency_key: hold.id});
                clearInterval(timer);
                go("/confirmation/" + result.id);
                await refresh();
            } catch (error) {
                // The server is authoritative, including when a timer looks valid.
                if (/hold|expired|event/i.test(error.message)) {
                    clearInterval(timer);
                    await checkout(eventId);
                }
                throw error;
            }
        });
        document.querySelector("#releaseHold").onclick = async () => {
            try {
                await api("/holds/" + hold.id + "/cancel", "POST", {});
                await checkout(eventId);
            } catch (error) {
                notify(error.message);
            }
        };
        return;
    }
    const otherCheckout = details.other_event
        ? `<p>You already have a hold. <a href="/book/${details.other_event}" data-link>Return to that checkout</a>.</p>` : "";
    page("Reserve your tickets", title, details.other_event ? `<div class="panel">${otherCheckout}${previous}</div>`
        : details.available ? `<form class="panel narrow" id="bookForm">
        <label>Tickets<select name="quantity" id="quantity">${Array.from(
            {length: Math.min(6, details.available)}, (_, i) => `<option>${i + 1}</option>`
        ).join("")}</select></label>
        <p>Total <b id="total">${money(details.price)}</b></p>
        <p>Places are held for up to five minutes. No payment details are collected.</p>
        <button class="cta" type="submit">Reserve places</button>
        ${previous}</form>`
        : `<div class="panel"><p>No places are available to reserve.</p>${previous}</div>`);
    if (details.available && !details.other_event) {
        document.querySelector("#quantity").onchange = event => {
            document.querySelector("#total").textContent = money(details.price * Number(event.target.value));
        };
        bindForm("bookForm", async ({quantity}) => {
            await api("/holds", "POST", {event_id: eventId, quantity: Number(quantity)});
            await checkout(eventId);
        });
    }
}

async function transfers() {
    const offers = await api("/transfers");
    if (location.pathname !== "/transfers")
        return;
    page("Transfers", "Send the code privately. Only the intended account can accept it.", `
        <div class="subnav"><a href="/tickets" data-link>← My Tickets</a></div>
        ${offers.map(offer => `<section class="panel">
            <h2>${esc(offer.title)}</h2>
            <p>${offer.quantity} ticket(s) · ${esc(offer.direction)} · ${esc(offer.state)}</p>
            ${offer.state === "pending" ? `<p>Expires ${date(offer.expires * 1000)}</p>` : ""}
            ${offer.state === "pending" && offer.direction === "received" ? `
                <form id="accept-${offer.id}">
                    <label>Transfer code<input name="code" required minlength="32" maxlength="32" autocomplete="off"></label>
                    <button type="submit" class="cta">Accept booking</button>
                </form>` : ""}
            ${offer.state === "pending" && offer.direction === "sent"
                ? `<button class="outline" data-revoke="${offer.id}">Cancel transfer</button>` : ""}
            ${offer.state === "accepted" && offer.direction === "received"
                ? `<a href="/ticket/${offer.booking_id}" data-link>View ticket</a>` : ""}
        </section>`).join("") || '<p class="panel">No transfers yet.</p>'}`);
    for (const offer of offers) {
        if (offer.state === "pending" && offer.direction === "received")
            bindForm("accept-" + offer.id, async ({code}) => {
                const result = await api("/transfers/" + offer.id + "/accept", "POST", {code});
                go("/ticket/" + result.id);
            });
    }
    document.querySelectorAll("[data-revoke]").forEach(button => {
        button.onclick = async () => {
            try {
                await api("/transfers/" + button.dataset.revoke + "/cancel", "POST", {});
                await transfers();
            } catch (error) {
                notify(error.message);
            }
        };
    });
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
            return discover();
        if (path === "/saved") {
            if (auth())
                discover(true);
            return;
        }
        if (path === "/mfa") {
            const {stage} = await api("/session");
            if (stage === "enroll" || stage === "verify")
                renderMfa(stage);
            else
                go("/login");
            return;
        }
        if (path === "/login" || path === "/signup") {
            if (me) {
                go("/profile");
                return;
            }
            const {stage} = await api("/session");
            if (stage === "enroll" || stage === "verify") {
                go("/mfa");
                return;
            }
            const signup = path === "/signup";
            page(signup ? "Join the good nights." : "Welcome back.", "Your next favourite memory is out there.", `<form id="authForm" class="panel narrow">${signup ? "<label>Your name<input name=\"name\" autocomplete=\"name\" required maxlength=\"100\"></label>" : ""}<label>Email address<input name="email" type="email" autocomplete="email" required></label><label>Password<input name="password" type="password" autocomplete="${signup ? "new-password" : "current-password"}" minlength="8" required></label>${signup ? "<label>I\u2019m here to<select name=\"role\"><option value=\"guest\">Discover and book events</option><option value=\"host\">Host events</option></select></label><p class=\"muted\" style=\"font-size:12px\">Use fictional details for this local coursework app. No real payments or emails are sent.</p>" : ""}<button class="cta" type="submit">${signup ? "Create account" : "Log in"} ↗</button><p class="muted">${signup ? "Already coming along? <a href=\"/login\" data-link>Log in</a>" : "New around here? <a href=\"/signup\" data-link>Sign up</a>"}</p></form>`);
            bindForm("authForm", async (d) => {
                const result = await api(signup ? "/signup" : "/login", "POST", d);
                if (result.stage !== "full") {
                    go("/mfa");
                    return;
                }
                await refresh();
                const next = new URLSearchParams(location.search).get("next");
                const destination = next?.startsWith("/") && !next.startsWith("//")
                    && !next.includes("\\") ? next : "/discover";
                go(destination);
            });
            return;
        }
        let match = path.match(/^\/events\/(\d+)$/);
        if (match) {
            const e = events.find(e => e.id === +match[1]);
            if (!e)
                return page("Night not found", "This event may be unavailable.", "<a class=\"cta\" href=\"/discover\" data-link>Explore other nights \u2197</a>");
            document.title = e.title + " \u00B7 After Hours";
            app.innerHTML = `<main class="page"><a href="/discover" data-link class="muted">← Back to discover</a><div class="eventhero" style="margin-top:30px"><img src="${img(e)}" alt="Atmosphere for ${esc(e.title)}"><div><div class="eyebrow">${esc(e.category)}</div><h1>${esc(e.title)}</h1><p>${esc(e.description)}</p><p class="muted">${date(e.starts_at * 1000)}<br>${esc(e.venue)}<br>Hosted by ${esc(e.host)}</p><div class="row"><span class="pill">${e.sales_closed ? "Booking closed" : e.available + " places left"}</span><b>${money(e.price)} per ticket</b></div><a class="cta" href="/book/${e.id}" data-link>${e.available > 0 ? "Book your night \u2197" : "View availability"}</a> <button class="outline" data-save="${e.id}">${saves.includes(e.id) ? "Saved \u2665" : "Save \u2661"}</button><p style="font-size:11px;color:var(--muted)">Fictional event · Simulated booking · No payment required</p></div></div></main>`;
            return;
        }
        match = path.match(/^\/book\/([0-9]+)$/);
        if (match) {
            if (auth())
                await checkout(Number(match[1]));
            return;
        }
        if (path === "/transfers") {
            if (auth())
                await transfers();
            return;
        }
        if (path === "/tickets" || /^\/(ticket|confirmation)\/\d+$/.test(path)) {
            if (!auth())
                return;
            match = path.match(/^\/(ticket|confirmation)\/(\d+)$/);
            if (match) {
                const b = await api("/bookings/" + match[2]);
                page(match[1] === "confirmation" ? "You\u2019re going out." : "Your ticket", match[1] === "confirmation" ? "The plan is officially a plan. Your booking is saved in My Tickets." : "One reference admits the whole party.", `<div class="ticketbox narrow"><div class="eyebrow" style="color:#65394e">AFTER HOURS / ${esc(b.status)}</div><h2>${esc(b.title)}</h2><p>${date(b.starts_at * 1000)}<br>${esc(b.venue)}</p><p>${b.quantity} guest(s) · ${esc(me.name)} · ${money(b.price * b.quantity)}</p><hr><p>Booking #${b.id}</p><p class="ticketref">${esc(b.token)}</p><p>${b.checked_in ? "✓ Checked in" : b.pending ? "Suspended during transfer" : b.token ? "Ready for check-in" : "Unavailable for admission"}</p></div><div class="row no-print"><button class="outline" id="print">Print ticket</button><a href="/tickets" data-link>My Tickets ↗</a>
                    <a href="/transfers" data-link>Transfers</a></div>
                    ${b.transferable ? `<form id="sendTransfer" class="panel narrow">
                        <label>Recipient’s account email<input type="email" name="email" required maxlength="254"></label>
                        <p>Transfer all ${b.quantity} ticket(s) in this booking. The ticket is suspended while the offer is pending.</p>
                        <button class="cta" type="submit">Create transfer</button>
                    </form>` : ""}`);
                document.querySelector("#print").onclick = () => window.print();
                if (b.transferable) {
                    bindForm("sendTransfer", async ({email}) => {
                        const offer = await api("/bookings/" + b.id + "/transfer", "POST", {email});
                        if (location.pathname !== path)
                            return;
                        page("Transfer pending", "Share this code privately with the recipient. They can accept it under My Tickets → Transfers.", `
                            <div class="panel narrow"><label>One-time transfer code<input readonly id="transferCode"></label>
                            <p>Copy the code before leaving this screen.</p>
                            <a href="/transfers" data-link>View transfers</a></div>`);
                        document.querySelector("#transferCode").value = offer.code;
                    });
                }
                return;
            }
            const bookings = await api("/bookings");
            page("My Tickets", "Good nights, all in one place.", '<div class="subnav"><a class="outline" href="/transfers" data-link>Transfers</a></div>' + (bookings.length ? bookings.map(b => `<div class="panel"><div class="row between"><div><span class="status">${esc(b.status)} ${b.checked_in ? "\u00B7 checked in" : ""}</span><h2 style="font-size:29px;margin-top:8px">${esc(b.title)}</h2><p class="muted">${date(b.starts_at * 1000)} · ${esc(b.venue)}<br>${b.quantity} ticket(s) · ${money(b.price * b.quantity)}</p></div><div class="row"><a class="outline" href="/ticket/${b.id}" data-link>View ticket</a>${b.status === "confirmed" && !b.checked_in ? `<button class="mini danger" data-cancel="${b.id}">Cancel booking</button>` : ""}</div></div></div>`).join("") : "<div class=\"panel\"><p>No tickets yet. Let\u2019s find your next night.</p><a class=\"cta\" href=\"/discover\" data-link>Discover events \u2197</a></div>"));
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
            page("The host studio.", "Give people a good reason to go out.", `<div class="subnav"><a href="/host/new" data-link>Create event ↗</a><a href="/checkin" data-link>Door check-in</a>${me.role === "admin" ? "<a href=\"/admin\" data-link>Manage users</a>" : ""}</div><div class="row"><span class="pill">${list.length} events</span><span class="pill">${list.reduce((n, e) => n + e.booked, 0)} confirmed guests</span></div>${list.length ? list.map(e => `<div class="panel"><div class="row between"><div><span class="status">${esc(e.status)} · ${esc(e.category)}</span><h2 style="font-size:28px;margin-top:10px">${esc(e.title)}</h2><p class="muted">${esc(e.date.replace("T", " "))} · ${e.booked}/${e.capacity} places booked</p></div><div class="row"><a class="outline" href="/host/edit/${e.id}" data-link>Edit</a><a class="outline" href="/host/attendees/${e.id}" data-link>Attendees</a><button class="mini danger" data-delete="${e.id}">Delete</button></div></div></div>`).join("") : "<p class=\"panel\">Your first good night starts with an event. Choose Create event to begin.</p>"}`);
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
            page(eid ? "Set the scene." : "Create a good night.", "Draft it, make it yours, then publish when you\u2019re ready.", `<form class="panel" id="eventForm"><div class="formgrid"><label>Event title<input name="title" maxlength="120" required value="${esc(e.title)}"></label><label>Category<select name="category">${[
                "music",
                "cinema",
                "comedy",
                "social",
                "arts"
            ].map(x => `<option ${e.category === x ? "selected" : ""}>${x}</option>`).join("")}</select></label><label>Date and time<input type="datetime-local" name="date" required value="${esc(e.date)}"></label><label>Venue<input name="venue" maxlength="160" required value="${esc(e.venue)}"></label><label>Price in euro<input name="price" type="number" min="0" max="99999.99" step="0.01" required value="${e.price / 100}"></label><label>Capacity<input name="capacity" type="number" min="1" max="100000" required value="${e.capacity}"></label></div><label>Description<textarea name="description" maxlength="4000" required>${esc(e.description)}</textarea></label><div class="formgrid"><label>Cover image<select name="image">${[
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
            ].map(x => `<option ${e.status === x ? "selected" : ""}>${x}</option>`).join("")}</select></label></div><p class="muted">Cancelling releases holds and cancels unused bookings. Admission history is preserved.</p><button class="cta" type="submit">Save event ↗</button> <a class="outline" href="/host" data-link>Back to studio</a></form>`);
            bindForm("eventForm", async (d) => {
                await api("/host/events" + (eid ? "/" + eid : ""), eid ? "PATCH" : "POST", {...d, capacity: Number(d.capacity)});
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
            page("Who\u2019s coming?", "Booking history and arrival status for this event.", `<div class="subnav"><a href="/host" data-link>← Host studio</a><a href="/checkin" data-link>Door check-in</a></div><div class="panel tablewrap"><table><thead><tr><th>Guest</th><th>Tickets</th><th>Status</th><th>Arrival</th></tr></thead><tbody>${list.map(b => `<tr><td>${esc(b.name)}</td><td>${b.quantity}</td><td>${esc(b.status)}</td><td>${b.checked_in ? "Checked in" : "Not checked in"}</td></tr>`).join("") || "<tr><td colspan=\"4\">No bookings yet.</td></tr>"}</tbody></table></div>`);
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
                const resultBox = document.querySelector("#checkResult");
                resultBox.replaceChildren();
                const resultMessage = document.createElement("p");
                resultMessage.className = "success";
                resultMessage.textContent = String(r.message ?? "");
                resultBox.append(resultMessage);
                document.querySelector("[name=token]").value = "";
            });
            return;
        }
        if (path === "/admin") {
            if (!auth([
                "admin"
            ]))
                return;
            const users = await api("/admin/users");
            page("Behind the scenes.", "Manage the people who make the nights happen.", `<div class="subnav"><a href="/host" data-link>All events</a><a href="/checkin" data-link>Door check-in</a></div><div class="panel tablewrap"><table><thead><tr><th>Name</th><th>Email</th><th>Role</th></tr></thead><tbody>${users.map(u => `<tr><td>${esc(u.name)}</td><td>${esc(u.email)}</td><td><select data-role="${u.id}" aria-label="Role for ${esc(u.name)}" ${u.id === me.id ? "disabled" : ""}>${[
                "guest",
                "host",
                "admin"
            ].map(r => `<option ${u.role === r ? "selected" : ""}>${r}</option>`).join("")}</select></td></tr>`).join("")}</tbody></table></div>`);
            document.querySelectorAll("[data-role]").forEach(s => s.onchange = async () => {
                try {
                    await api("/admin/users/" + s.dataset.role, "PATCH", {
                        role: s.value
                    });
                    notify("Role updated.");
                }
                catch (e) {
                    notify(e.message);
                    render();
                }
            });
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
                `<h2>A coursework demonstration</h2><p>All listed events and venues are fictional. Booking confirmations and ticket references do not grant admission to any real event. No money is charged or refunded.</p><h2>Use the local environment</h2><p>Use synthetic data and test only accounts and systems your group owns or is authorised to assess. Do not reuse a real password or publish the local demo with its seeded accounts.</p><h2>Booking rules</h2><p>Bookings allow one to six tickets subject to availability. Cancellation releases the places. A checked-in booking cannot be cancelled through the guest interface. A booking reference admits the entire booked party in one action.</p><h2>Booking holds and transfers</h2><p>Checkout reserves up to six tickets for five minutes, without extensions. A hold expires at event start if sooner. Booking transfers are available between registered accounts for an entire booking, using a single-use code shared privately; no email is sent.</p><h2>Demonstration limitations</h2><p>This version has no real payments, email delivery or QR scanner. It is not production-ready and requires independent security verification.</p>`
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
refresh().then(() => render()).catch(e => page("Could not connect", e.message, "<p>Start the local application server, then reload this page.</p>"));
