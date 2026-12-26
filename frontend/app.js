/* Makazi Care - connects the static pages to the Django API.
   Plain JavaScript: every page loads this file and the matching handler (H[page]) runs. */
(function () {
  "use strict";
  const API = window.MAKAZI_API || "http://localhost:8001/api";
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => Array.from(r.querySelectorAll(s));
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const money = (n) => Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 }) + " KES";
  const toDate = (iso) => (iso ? new Date(iso.length === 10 ? iso + "T00:00:00" : iso) : null);
  const fmt = (iso, y) => (iso ? toDate(iso).toLocaleDateString("en-US", { month: "short", day: "numeric", ...(y ? { year: "numeric" } : {}) }) : "—");
  const initials = (n) => String(n || "?").split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
  const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
  const HOME = { landlord: "landlordhomepage.html", manager: "propertymanager.html", tenant: "tenanthomepage.html", admin: "adminhomepage.html" };
  const page = (location.pathname.split("/").pop() || "landingpage.html").replace(".html", "");
  const ACCESS = {
    adminhomepage: ["admin"], landlordhomepage: ["landlord"], collections: ["landlord"], subscription: ["landlord"], paymentreport: ["landlord"], propertymanagerlist: ["landlord"],
    apartments: ["landlord", "manager"], tenantslist: ["landlord", "manager"], extensionrequests: ["landlord", "manager"],
    propertymanager: ["manager"], pmpaymentreport: ["manager"], pmrequests: ["manager", "landlord"], messages: ["landlord", "manager", "tenant"], notifications: ["landlord", "manager", "tenant"], tenantstatement: ["tenant"], "manager-profile": ["manager"],
    findapartments: ["manager"], tenanthomepage: ["tenant"], tenantpaypage: ["tenant"], tenantreceipts: ["tenant"], extension: ["tenant"], relocation: ["tenant"], maintenance: ["tenant"],
  };
  const user = () => { try { return JSON.parse(localStorage.getItem("user")); } catch { return null; } };
  const logout = () => { localStorage.clear(); location.href = "authpage.html"; };
  const setSession = (r) => { localStorage.setItem("token", r.token); localStorage.setItem("user", JSON.stringify(r.user)); location.href = r.user.must_change_password ? "change-password.html" : HOME[r.user.role]; };

  async function api(path, opt = {}) {
    const headers = { "Content-Type": "application/json" };
    const t = localStorage.getItem("token");
    if (t) headers.Authorization = "Token " + t;
    let res;
    try { res = await fetch(API + path, { method: opt.method || "GET", headers, body: opt.body ? JSON.stringify(opt.body) : undefined }); }
    catch { throw new Error("Cannot reach the server. Is the Django backend running on port 8000?"); }
    const data = await res.json().catch(() => ({}));
    if (res.status === 401 && ACCESS[page]) logout();
    if (!res.ok) throw new Error(data.detail || (typeof data === "object" ? Object.values(data).flat().join(" ") : "") || `The server returned an error (${res.status}). Please try again, or check the Django terminal for details.`);
    return data;
  }
  function notice(host, msg, ok) {
    let n = $(".js-notice", host);
    if (!n) { n = document.createElement("div"); n.setAttribute("role", "alert"); host.prepend(n); }
    n.className = "js-notice alert mt-3 alert-" + (ok ? "success" : "danger");
    n.style.wordBreak = "break-word"; n.textContent = msg;
  }
  function onSubmit(form, fn) {
    if (!form) return;
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      const b = $("[type=submit]", form); if (b) b.disabled = true;
      try { await fn(Object.fromEntries(new FormData(form)), form); } catch (x) { notice(form, x.message, false); } finally { if (b) b.disabled = false; }
    });
  }
  const checked = (name) => $$(`input[name="${name}"]:checked`).map((i) => i.value);
  const show = (el, text) => { if (!el) return; if (text) { const s = $("span", el) || el; s.innerHTML = text; } el.style.display = "flex"; el.scrollIntoView({ behavior: "smooth", block: "center" }); };
  const closeModal = (el) => { if (window.bootstrap && el) (bootstrap.Modal.getInstance(el) || new bootstrap.Modal(el)).hide(); };
  const slugify = (s) => String(s).toLowerCase().replace(/[^a-z0-9]+/g, "-");

  // ---------- page chrome: one consistent navbar per role, user name/avatar, log-out
  const MENU = {
    landlord: [["landlordhomepage", "Dashboard"], ["tenantslist", "Tenants"], ["apartments", "Apartments"], ["propertymanagerlist", "Managers"], ["extensionrequests", "Requests"], ["pmrequests", "Maintenance"], ["paymentreport", "Payment report"], ["collections", "Payment setup"], ["subscription", "Subscription"]],
    manager: [["propertymanager", "Overview"], ["apartments", "My apartments"], ["findapartments", "Find apartments"], ["tenantslist", "Tenants"], ["pmrequests", "Maintenance"], ["extensionrequests", "Requests"], ["pmpaymentreport", "Payments"], ["manager-profile", "My listing"]],
    tenant: [["tenanthomepage", "Home"], ["tenantpaypage", "Pay rent"], ["tenantreceipts", "Receipts"], ["tenantstatement", "Statement"], ["maintenance", "Maintenance"], ["relocation", "Relocation"], ["extension", "Extension"]],
  };
  function chrome() {
    const u = user(); if (!u) return;
    $$(".avatar, .manager-avatar").forEach((a) => { a.textContent = initials(u.name); const n = a.nextElementSibling; if (n) n.textContent = u.name; });
    document.body.dataset.role = u.role;
    const collapse = $(".navbar-collapse"), menu = MENU[u.role];
    if (!collapse || !$(".navbar")) return;
    const inbox = u.role === "admin" ? "" : '<li class="nav-item"><a class="nav-link" href="messages.html">Messages <span class="badge rounded-pill bg-danger" id="msgBadge" hidden></span></a></li><li class="nav-item"><a class="nav-link" href="notifications.html">Alerts <span class="badge rounded-pill bg-danger" id="alertBadge" hidden></span></a></li>';
    const out = inbox + '<li class="nav-item"><a class="nav-link" href="#" data-logout>Log out</a></li>';
    if (menu) {
      const keep = $(":scope > .d-flex", collapse);          // avatar + name block, if the page has one
      collapse.innerHTML = '<ul class="navbar-nav me-auto gap-lg-1">' + menu.map(([p, l]) =>
        `<li class="nav-item"><a class="nav-link${p === page ? " active" : ""}"${p === page ? ' aria-current="page"' : ""} href="${p}.html">${l}</a></li>`).join("") +
        `</ul><ul class="navbar-nav ms-lg-2">${out}</ul>`;
      if (keep) collapse.appendChild(keep);
    } else {                                                  // admin page keeps its own in-page links
      const nav = $$(".navbar-nav", collapse).pop();
      if (nav) nav.insertAdjacentHTML("beforeend", out);
    }
    if ($("#msgBadge")) { refreshBadges(); setInterval(refreshBadges, 60000); }
    const ROLE = { landlord: "Landlord", manager: "Property manager", tenant: "Tenant", admin: "System admin" };
    $$(".navbar-brand .brand-sub").forEach((e) => (e.textContent = ROLE[u.role]));
    const lo = $("[data-logout]"); if (lo) lo.addEventListener("click", (e) => { e.preventDefault(); logout(); });
  }
  // Property filter pills (replace the sample "J.Crown / Casa Verde" pills with the user's real properties)
  function propertyPills(fieldset, props, onChange, cls = { input: "filter-input", label: "filter-label", wrap: ".filter-options" }) {
    const box = $(cls.wrap, fieldset); if (!box) return;
    box.innerHTML = `<input class="${cls.input}" type="radio" name="property" id="prop-all" value="" checked /><label class="${cls.label}" for="prop-all">All</label>` +
      props.map((p) => `<input class="${cls.input}" type="radio" name="property" id="prop-${p.id}" value="${p.id}" /><label class="${cls.label}" for="prop-${p.id}">${esc(p.name)}</label>`).join("");
    $$("input", box).forEach((i) => i.addEventListener("change", () => onChange(i.value)));
  }
  const readState = (name) => ($(`input[name="${name}"]:checked`) || {}).value || "";

  const first = (n) => String(n || "").split(" ")[0];
  const byText = (sel, txt) => $$(sel).find((e) => e.textContent.includes(txt));
  const plus = (iso, n) => { const d = toDate(iso); d.setDate(d.getDate() + n); return d; };
  const longD = (d) => d.toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  // Tenant pages contain design placeholders ("Mira", "John Doe", "Unit 101", "J.Crown"): swap them for the tenant's real details.
  function personalise(h, u) {
    const mgr = h.manager || "", who = mgr ? first(mgr) : "your manager";
    const unit = h.unit ? "Unit " + h.unit : "your unit", prop = h.property || "your property";
    const rules = [[/Mira or Rosa/g, mgr || "Your manager"], [/Mira Cruz/g, mgr || "Your manager"], [/(^|[.!?]\s*)Mira\b/g, (m, p) => p + (mgr ? who : "Your manager")], [/\bMira\b/g, who],
      [/John Doe/g, u.name], [/\bJohn\b/g, first(u.name)], [/Unit 101/g, unit], [/J\.Crown Apartments/g, prop], [/J\.Crown/g, prop]];
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT, { acceptNode: (n) => (/^(SCRIPT|STYLE)$/.test(n.parentNode.nodeName) ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT) });
    const nodes = []; while (w.nextNode()) nodes.push(w.currentNode);
    nodes.forEach((n) => { let t = n.nodeValue; rules.forEach(([re, to]) => (t = t.replace(re, to))); if (t !== n.nodeValue) n.nodeValue = t; });
  }

  // Shown after onboarding someone: either "emailed" or, if email is not working, the login details to hand over.
  const credsText = (r) => `Email: ${r.email} · Temporary password: ${r.temp_password} · Sign in at ${r.login}`;
  const credsMsg = (r) => (r.emailed ? `Login details were emailed to ${r.email}.` : `The account was created, but the email could not be sent (${r.reason}). Give them these details: ${credsText(r)}`);
  const credsHtml = (r, title) => (r.emailed ? `<strong>${title}</strong> Login details were emailed to ${esc(r.email)}.` : `<strong>${title} The email could not be sent (${esc(r.reason)}).</strong> Give them these details: ${esc(credsText(r))}`);

  const media = (u) => (u && u.startsWith("/media/") ? API.replace(/\/api\/?$/, "") + u : u);     // uploaded photos live on the backend
  function flash(html, ok = true) {
    const main = $("main"); if (!main) return;
    $(".js-flash")?.remove();
    main.insertAdjacentHTML("afterbegin", `<div class="container pt-3 js-flash"><div class="alert alert-${ok ? "success" : "danger"} mb-0" role="status" style="word-break:break-word">${html}</div></div>`);
    window.scrollTo({ top: 0, behavior: "smooth" });
  }
  async function refreshBadges() {
    try {
      const c = await api("/notifications/?count=1");
      [["msgBadge", c.messages], ["alertBadge", c.unread]].forEach(([id, n]) => { const e = $("#" + id); if (e) { e.textContent = n; e.hidden = !n; } });
    } catch { /* badges are optional */ }
  }
  let RC = {};
  function printReceipt(id) {                       // opens a clean receipt; choose "Save as PDF" in the print window
    const p = (RC.payments || []).find((x) => x.id == id), u = user(); if (!p) return;
    const w = window.open("", "_blank");
    if (!w) { flash("Please allow pop-ups so the receipt can open.", false); return; }
    w.document.write(`<!doctype html><title>Receipt ${esc(p.receipt)}</title><body style="font-family:Arial,sans-serif;max-width:540px;margin:40px auto;color:#2f2720">
      <h1 style="color:#3a4a38;margin:0">Makazi Care</h1><p style="margin:4px 0 18px;color:#6e6355">Rent receipt</p><hr>
      <table style="width:100%;font-size:15px;border-collapse:collapse">
      ${[["Receipt no.", p.receipt], ["Received from", u.name], ["Unit", `${RC.unit || "-"} · ${RC.property || ""}`], ["For", p.covers], ["Paid via", p.method === "paybill" ? "M-Pesa PayBill" : p.method],
         ["Date", new Date(p.paid_at).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" })]].map(([k, v]) => `<tr><td style="padding:8px 0;color:#6e6355">${k}</td><td style="padding:8px 0;text-align:right">${esc(v)}</td></tr>`).join("")}
      <tr><td style="padding:12px 0;border-top:2px solid #3a4a38"><b>Amount paid</b></td><td style="padding:12px 0;border-top:2px solid #3a4a38;text-align:right;font-size:20px"><b>${money(p.amount)}</b></td></tr></table>
      <p style="margin-top:28px;color:#6e6355;font-size:13px">Thank you. This receipt was generated by Makazi Care.</p><script>window.onload=function(){setTimeout(function(){window.print()},300)}<\/script></body>`);
    w.document.close();
  }

  const H = {};

  // ================================================== sign in / sign up / recovery
  H.authpage = () => onSubmit($("#loginForm"), async (v) => setSession(await api("/auth/login/", { method: "POST", body: { email: v.email, password: v.password, role: v.role } })));
  H["landlord-register"] = () => onSubmit($("#landlordRegisterForm"), async (v) => setSession(await api("/auth/register/landlord/", { method: "POST", body: v })));
  H["manager-register"] = () => onSubmit($("#managerRegisterForm"), async (v) =>
    setSession(await api("/auth/register/manager/", { method: "POST", body: { ...v, skills: checked("managerSkill"), propertyTypes: checked("managerPropertyType"), listed: $("#managerListed").checked } })));
  H["admin-register"] = () => onSubmit($("#adminRegistrationForm"), async (v, f) => {
    await api("/auth/register/admin/", { method: "POST", body: v });
    notice(f, "Administrator created. Redirecting to sign in…", true); setTimeout(() => (location.href = "authpage.html"), 1500);
  });
  H["forgot-password"] = () => onSubmit($("#forgotPasswordForm"), async (v, f) => {
    const r = await api("/auth/forgot/", { method: "POST", body: { email: v.email } }); notice(f, r.detail, true);
  });
  H["password-reset"] = () => onSubmit($("#passwordResetForm"), async (v, f) => {
    const q = new URLSearchParams(location.search);
    const r = await api("/auth/reset/", { method: "POST", body: { uid: q.get("uid"), token: q.get("token"), password: v.password, confirmPassword: v.confirmPassword } });
    notice(f, r.detail + " Redirecting to sign in…", true); setTimeout(() => (location.href = "authpage.html"), 1500);
  });
  H["change-password"] = () => {
    if (!localStorage.getItem("token")) { location.href = "authpage.html"; return; }
    onSubmit($("#changePasswordForm"), async (v) => {
      if (v.password !== v.confirmPassword) throw new Error("The new passwords do not match.");
      setSession(await api("/auth/change-password/", { method: "POST", body: v }));
    });
  };
  function accept(formId, pw, pw2, msgId) {
    const token = new URLSearchParams(location.search).get("token"), msg = $(msgId), form = $(formId);
    api(`/invites/${token}/`).then((i) => { $("h1").textContent = `Welcome, ${i.name}.`; }).catch((e) => { msg.textContent = e.message; msg.className = "mt-3 text-danger"; form.hidden = true; });
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if ($(pw).value !== $(pw2).value) { msg.textContent = "Passwords do not match."; msg.className = "mt-3 text-danger"; return; }
      try { setSession(await api(`/invites/${token}/`, { method: "POST", body: { password: $(pw).value } })); }
      catch (x) { msg.textContent = x.message; msg.className = "mt-3 text-danger"; }
    });
  }
  H["tenant-accept"] = () => accept("#tenantAcceptForm", "#tenantPassword", "#tenantPasswordConfirm", "#tenantAcceptMessage");
  H["manager-accept"] = () => accept("#managerAcceptForm", "#managerPassword", "#managerPasswordConfirm", "#managerAcceptMessage");

  // ================================================== tenant
  H.tenanthomepage = async () => {
    const t = await api("/tenant/home/"), set = (id, v) => { const e = $("#" + id); if (e) e.textContent = v; };
    $("#tenantPropertyName").textContent = t.property || "No home assigned yet";
    $("#tenantPropertyAddress").innerHTML = `<i class="bi bi-geo-alt me-1" aria-hidden="true"></i>${esc(t.location || "Location not set")}`;
    const img = $("#tenantPropertyPhoto"); if (t.photo) img.src = media(t.photo); else img.style.display = "none";
    $("#tenantUnitTag").innerHTML = `<i class="bi bi-door-open" aria-hidden="true"></i> ${esc(t.unit ? "Unit " + t.unit + (t.house_type ? " · " + t.house_type : "") : "Unit details pending")}`;
    set("tenantFullName", t.name); set("tenantUnit", t.unit || "—"); set("tenantLeaseDate", fmt(t.move_in, true)); set("tenantRent", money(t.rent));
    set("tenantDueDate", t.due_date ? fmt(t.due_date, true) : "Not set"); set("tenantDueNote", t.due_date ? "Balance " + money(t.balance) : "No rent due right now");
    const pm = $("#tenantPropertyManager");
    if (t.manager) pm.innerHTML = `${esc(t.manager)}<br><small class="text-muted">${esc([t.manager_phone, t.manager_email].filter(Boolean).join(" · "))}</small>`;
    else pm.innerHTML = t.landlord ? `No manager assigned yet<br><small class="text-muted">Your landlord: ${esc(t.landlord)}${t.landlord_phone ? " · " + esc(t.landlord_phone) : ""}</small>` : "Not assigned";
    const toId = t.manager_id || t.landlord_id, act = $(".actions");
    if (act && toId) act.insertAdjacentHTML("afterbegin", `<a class="btn btn-sage" href="messages.html?to=${toId}"><i class="bi bi-chat-dots" aria-hidden="true"></i>Message ${t.manager ? "my manager" : "my landlord"}</a>`);
    if (act) { act.insertAdjacentHTML("afterbegin", '<button type="button" class="btn btn-sage" id="payRentBtn"><i class="bi bi-phone" aria-hidden="true"></i>Pay rent</button>'); $("#payRentBtn").addEventListener("click", () => openPayRent(t)); }
    set("tenantMpesaDetails", t.shortcode ? `Till number ${t.shortcode}` : "Till number is not set up yet.");
    const mn = $("#tenantMpesaDetails")?.nextElementSibling; if (mn) mn.textContent = "Lipa na M-Pesa, then Buy Goods and Services. Or press Pay rent to get a prompt on your phone.";
    if (t.bank_name) { set("tenantBankName", t.bank_name); set("tenantBankAccountName", t.bank_account_name); set("tenantBankAccountNumber", "Acc. no. " + t.bank_account_number + " · Ref " + t.ref); }
    $("#tenant-dashboard-main").hidden = false;
  };

  H.tenantreceipts = async () => {
    const r = await api("/tenant/receipts/"), list = $(".receipts");
    $(".page-sub").innerHTML = `Every rent payment for <br> Unit ${esc(r.unit || "—")}, kept in one place.`;
    const last = r.payments[0];
    $(".latest-amount").textContent = last ? money(last.amount) : "No payments yet";
    $(".latest-desc").textContent = last ? `${last.covers} rent, paid on ${fmt(last.paid_at)}` : "Your payments will appear here once received.";
    $(".latest-foot b").textContent = r.next_due ? fmt(r.next_due, true) : "—";
    $(".paid-chip").innerHTML = r.balance > 0 ? `<i class="bi bi-hourglass-split"></i>Balance ${money(r.balance)}` : '<i class="bi bi-shield-check"></i>Paid in full';
    $(".section-head span").textContent = "Recent payments";
    const hl = $(".help a");
    if (hl) { if (r.manager_email) { hl.href = `mailto:${r.manager_email}?subject=Receipt%20question%20-%20Unit%20${encodeURIComponent(r.unit)}`; hl.textContent = "Message " + first(r.manager); } else hl.closest(".help").remove(); }
    $$("details.receipt, .list-foot", list).forEach((e) => e.remove());
    list.insertAdjacentHTML("afterbegin", r.payments.map((p, i) => `<details class="receipt"${i === 0 ? " open" : ""}><summary>
      <span class="r-icon"><i class="bi bi-receipt"></i></span><span><span class="r-month">${esc(p.covers)}</span><span class="r-date">Paid ${fmt(p.paid_at)} · ${p.method === "paybill" ? "M-Pesa PayBill" : esc(p.method)}</span></span>
      <span class="r-amount">${money(p.amount)}</span><span class="chev"><i class="bi bi-chevron-down"></i></span></summary>
      <div class="r-body"><dl class="r-grid"><div><dt>Receipt no.</dt><dd>${esc(p.receipt)}</dd></div><div><dt>Covers</dt><dd>${esc(p.covers)}</dd></div>
      <div><dt>Paid via</dt><dd>${p.method === "paybill" ? "M-Pesa PayBill" : esc(p.method)}</dd></div><div><dt>Unit</dt><dd>${esc(r.unit)} · ${esc(r.property)}</dd></div></dl>
      <div class="r-actions"><a class="btn btn-sage btn-sm" href="mailto:?subject=Receipt%20${encodeURIComponent(p.receipt)}"><i class="bi bi-envelope"></i>Email copy</a></div></div></details>`).join("") || '<p class="text-muted p-3">No payments yet.</p>');
    list.insertAdjacentHTML("beforeend", `<div class="list-foot"><span>Total in this list</span><b>${money(r.payments.reduce((a, p) => a + p.amount, 0))}</b></div>`);
  };

  H.tenantpaypage = async () => {
    const [h, r] = await Promise.all([api("/tenant/home/"), api("/tenant/receipts/")]);
    $("#payBalance").textContent = money(h.balance);
    $("#payDue").textContent = h.balance > 0 ? `Rent for ${h.unit ? "Unit " + h.unit : "your unit"}, due ${fmt(h.due_date, true)}` : "You have no rent due right now.";
    $("#payPaybill").textContent = h.shortcode || "Not set up yet"; $("#payRef").textContent = h.ref || "—";
    $("#payBank").innerHTML = h.bank_name ? `<b>${esc(h.bank_name)}</b> · ${esc(h.bank_account_name)} · Acc. ${esc(h.bank_account_number)} · Ref ${esc(h.ref)}` : "Bank details are not set up yet.";
    const sel = $("#payMonth");
    [...new Set(r.payments.map((p) => p.paid_at.slice(0, 7)))].forEach((k) => sel.add(new Option(`${MONTHS[+k.slice(5) - 1]} ${k.slice(0, 4)}`, k)));
    const draw = () => {
      const rows = r.payments.filter((p) => !sel.value || p.paid_at.slice(0, 7) === sel.value);
      $("#payList").innerHTML = rows.map((p) => `<details class="receipt"><summary><span class="r-icon"><i class="bi bi-receipt"></i></span><span><span class="r-month">${esc(p.covers)}</span><span class="r-date">Paid ${fmt(p.paid_at)} · M-Pesa PayBill</span></span>
        <span class="r-amount">${money(p.amount)}</span><span class="chev"><i class="bi bi-chevron-down"></i></span></summary><div class="r-body"><dl class="r-grid"><div><dt>Receipt no.</dt><dd>${esc(p.receipt)}</dd></div>
        <div><dt>Covers</dt><dd>${esc(p.covers)}</dd></div><div><dt>Unit</dt><dd>${esc(r.unit)} · ${esc(r.property)}</dd></div></dl></div></details>`).join("") || '<p class="text-muted p-3">No payments for this period.</p>';
    };
    sel.addEventListener("change", draw); draw();
  };

  H.extension = async () => {
    const [home, list] = await Promise.all([api("/tenant/home/"), api("/extensions/")]);
    $(".rent-banner-info small").textContent = `Unit ${home.unit} · ${home.property}`; $(".rent-banner-info b").textContent = money(home.rent) + " / month";
    $(".rent-banner-due b").textContent = home.due_date ? fmt(home.due_date, true) : "Not set";
    const due = home.due_date || new Date().toISOString().slice(0, 10), mgr = home.manager || "Your manager", half = home.rent / 2;
    const lab = (id, tag, text) => { const e = $(`label[for=${id}] ${tag}`); if (e) e.textContent = text; };
    lab("ext7", "small", "Pay on " + longD(plus(due, 7))); lab("ext10", "small", "Pay on " + longD(plus(due, 10))); lab("extCustom", "small", "Up to 14 days past your due date");
    lab("planFull", "b", `Pay full ${money(home.rent)} on new date`); lab("planSplit", "b", `Pay ${money(half)} on ${fmt(due)} + ${money(half)} on new date`);
    $(".page-sub").textContent = `Request a few more days for ${MONTHS[toDate(due).getMonth()]} rent. ${mgr} will confirm it within 24 hours.`;
    const sp = $("#extension-sent p"); if (sp) sp.textContent = `${mgr} has been notified. Once approved, your due date on the portal will update and no late fees will apply.`;
    const nl = $("label[for=extNotes]"); if (nl) nl.childNodes[0].textContent = `Short note for ${first(mgr)} `;
    const cn = $(".calm-notice div"); if (cn) cn.innerHTML = `<b>No late penalty on approved extensions.</b> As long as you submit before ${fmt(due)} and pay on your promised date, your tenant record remains in good standing.`;
    const hc = $(".history-card"), prev = list.find((x) => x.status !== "pending");
    if (hc) { if (!prev) hc.remove(); else { $(".history-info b", hc).textContent = `Past extension · ${fmt(prev.created, true)}`; $(".history-info span", hc).textContent = `Requested ${prev.extra_days} extra days`; $(".chip-approved", hc).textContent = prev.status; } }
    onSubmit($(".form-panel form"), async (v, f) => {
      const days = { ext7: 7, ext10: 10, extCustom: 14 }[$('input[name="extension_date"]:checked').id] || 7;
      const r = await api("/extensions/", { method: "POST", body: { days, plan: v.plan, reason: $("#reasonSelect").selectedOptions[0].textContent, notes: v.notes } });
      $(".sent-ref").textContent = "Reference " + r.ref;
      location.hash = "#extension-sent";
    });
  };

  H.relocation = () => {
    $("#moveDate").min = new Date().toISOString().slice(0, 10);
    onSubmit($(".form-panel form"), async (v) => {
      const r = await api("/relocations/", { method: "POST", body: v });
      $(".sent-ref").textContent = "Reference " + r.ref; location.hash = "#relocation-sent";
    });
  };

  const TICKET_ICON = { plumb: "droplet", elec: "lightning-charge", air: "snow2", appl: "plug", pest: "bug", other: "tools" };
  const iconFor = (c) => TICKET_ICON[Object.keys(TICKET_ICON).find((k) => String(c).toLowerCase().includes(k))] || "tools";
  const STEPS = ["new", "scheduled", "in_progress", "resolved"];
  H.maintenance = async () => {
    const box = $("details.ticket")?.parentElement;
    const draw = async () => {
      const list = await api("/maintenance/");
      if (!box) return;
      box.innerHTML = list.map((m) => {
        const at = STEPS.indexOf(m.status), done = m.status === "resolved";
        const steps = [["Received", fmt(m.created)], ["Scheduled", m.visit_date ? fmt(m.visit_date) : "—"], ["In progress", "—"], ["Resolved", done ? "Done" : "—"]]
          .map(([l, d], i) => `<div class="tstep ${i < at || done ? "done" : i === at ? "current" : "future"}"><span class="dot">${i < at || done ? '<i class="bi bi-check-lg"></i>' : ""}</span><b>${l}</b><span>${d}</span></div>`).join("");
        return `<details class="ticket" data-s="${done ? "resolved" : "active"}"><summary><span class="t-icon tint-sage"><i class="bi bi-${iconFor(m.category)}"></i></span>
          <span><span class="t-title">${esc(m.title)}</span><span class="t-meta">${m.code} · Reported ${fmt(m.created)}${m.category ? " · " + esc(m.category) : ""}</span></span>
          <span class="chip ${done ? "chip-done" : "chip-open"}">${{ new: "Needs review", scheduled: "Scheduled", in_progress: "In progress", resolved: "Resolved" }[m.status]}</span><span class="chev"><i class="bi bi-chevron-down"></i></span></summary>
          <div class="t-body"><div class="timeline">${steps}</div><dl class="t-grid mb-0"><div><dt>Visit booked</dt><dd>${m.visit_date ? fmt(m.visit_date) + " · " + esc(m.visit_slot) : "Not scheduled yet"}</dd></div>
          <div><dt>Priority</dt><dd>${esc(m.urgency || "Normal")}</dd></div>${m.note ? `<p class="t-note mb-0"><i class="bi bi-chat-square-quote"></i><b>${esc(m.manager || "Manager")}:</b> ${esc(m.note)}</p>` : ""}</dl></div></details>`;
      }).join("") || '<p class="text-muted">No requests yet.</p>';
    };
    draw();
    onSubmit($(".form-body"), async (v) => {
      const made = await api("/maintenance/", { method: "POST", body: { title: v.title, description: v.description, category: v.category, urgency: v.urgency, access_ok: !!v.access_ok, phone: v.phone, visit_date: v.visit_date, visit_slot: v.visit_slot } });
      const ref = $(".success-ref"); if (ref) ref.innerHTML = `<i class="bi bi-hash" aria-hidden="true"></i>Reference ${esc(made.code)}`;
      location.hash = "#request-sent"; draw();
    });
  };

  // ================================================== landlord / manager dashboards
  const DASH = async () => {
    const d = await api("/dashboard/"), p = d.property;
    return { d, p };
  };
  H.landlordhomepage = async () => {
    const { d, p } = await DASH();
    $("#landlord-dashboard-main").hidden = false;
    const w = (p ? p.name : "No property yet").split(" "), last = w.pop();
    $(".property-name").innerHTML = `${esc(w.join(" "))} <em>${esc(last)}</em>`;
    $(".property-address").innerHTML = `<i class="bi bi-geo-alt me-1" aria-hidden="true"></i>${esc(p ? p.location : "Add your first apartment to get started")}`;
    $(".photo-tag").innerHTML = `<i class="bi bi-buildings"></i> ${esc(p ? p.name : "Apartments")}`;
    const img = $(".property-photo img"); if (p && p.photo) img.src = media(p.photo); else img.style.display = "none";
    const nums = $$(".unit-stat b"); if (p) { nums[0].textContent = p.units; nums[1].textContent = p.occupied; nums[2].textContent = p.vacant; } else nums.forEach((n) => (n.textContent = "0"));
    $(".panel-head .status").textContent = d.month;
    const fill = $(".ring .fill"), C = 2 * Math.PI * 84;
    fill.style.animation = "none"; fill.style.strokeDasharray = C; fill.style.strokeDashoffset = C * (1 - d.rate / 100);
    $(".ring-center b").textContent = d.rate + "%";
    $(".ring").setAttribute("aria-label", `${d.rate} percent of ${d.month} rent collected`);
    const m = $$(".metric"), avg = d.unit_count ? d.expected / Math.max(1, d.units_paid + d.units_open) : 0;
    m[0].querySelector(".metric-sub").textContent = `${d.units_paid + d.units_open} units · average ${money(avg)}`; m[0].querySelector(".metric-value").textContent = money(d.expected);
    m[1].querySelector(".metric-sub").textContent = `${d.units_paid} units paid so far`; m[1].querySelector(".metric-value").textContent = money(d.collected);
    m[2].querySelector(".metric-sub").textContent = `${d.units_open} units outstanding`; m[2].querySelector(".metric-value").textContent = money(d.balance);
    $(".panel-foot").innerHTML = `<i class="bi bi-bell me-1"></i>${d.pending_extensions} extension request${d.pending_extensions === 1 ? "" : "s"} pending · <a href="extensionrequests.html">Review extension requests</a>`;
  };
  H.propertymanager = async () => {
    const { d, p } = await DASH(), u = user(), hr = new Date().getHours();
    $("h1").innerHTML = `Good ${hr < 12 ? "morning" : hr < 17 ? "afternoon" : "evening"}, <em>${esc(u.name.split(" ")[0])}.</em>`;
    const box = $("#properties");
    $(".section-heading", box).textContent = p ? p.name : "No property assigned yet";
    const img = $(".property-visual img"); if (p && p.photo) img.src = media(p.photo); else img.style.display = "none";
    $(".property-caption strong").innerHTML = `<i class="bi bi-geo-alt me-1"></i>${esc(p ? p.location : "—")}`;
    $(".property-caption span").textContent = p ? `${p.occupied} of ${p.units} units occupied` : "";
    $(".payments-copy").textContent = d.month + " collection";
    $(".payment-figure").textContent = money(d.collected);
    const labels = $$(".payment-label"); labels[0].textContent = `collected of ${money(d.expected)} expected`; labels[1].textContent = `${money(d.balance)} outstanding`;
    $(".progress-bar").style.width = d.rate + "%"; $(".progress").setAttribute("aria-valuenow", d.rate);
    const items = [...d.requests.map((r) => ({ icon: "tools", t: "Review maintenance request", s: `Unit ${r.unit} · ${r.title}`, x: `${r.tenant} reported: ${r.title}. ${r.note || ""}` })),
      ...d.overdue.map((r) => ({ icon: "wallet2 warm", t: "Follow up on rent", s: `Unit ${r.unit} · Overdue`, x: `${r.tenant} has not paid ${money(r.amount)} (due ${fmt(r.due)}). <a href="pmpaymentreport.html">Open the payment ledger</a>.` }))];
    $(".desk-header p").textContent = items.length ? `${items.length} update${items.length === 1 ? "" : "s"} to follow up on.` : "Nothing needs your attention right now.";
    $$("details.work-item").forEach((e) => e.remove());
    $(".desk").insertAdjacentHTML("beforeend", items.map((i) => `<details class="work-item"><summary><span class="task-icon${i.icon.includes("warm") ? " warm" : ""}"><i class="bi bi-${i.icon.split(" ")[0]}"></i></span>
      <span class="task-text"><strong>${esc(i.t)}</strong><small>${esc(i.s)}</small></span><i class="bi bi-chevron-down task-chevron"></i></summary><div class="task-detail">${i.x.includes("<a") ? i.x.replace(/^([^<]*)/, (m) => esc(m)) : esc(i.x)}</div></details>`).join(""));
  };

  // ================================================== apartments
  const aptCard = (p) => `<article class="apt" data-id="${p.id}"><div class="apt-photo">${p.photo ? `<img src="${esc(media(p.photo))}" alt="${esc(p.name)}">` : '<div class="apt-photo-placeholder"><i class="bi bi-buildings"></i></div>'}</div>
    <div class="apt-body"><h2 class="apt-name">${esc(p.name)}</h2><p class="apt-meta"><i class="bi bi-geo-alt"></i> ${esc(p.location)}<span class="sep">·</span>${p.units} ${p.category === "house" ? "houses" : "units"}<span class="sep">·</span>${p.occupied} occupied</p>
    <table class="types"><thead><tr><th>House type</th><th>Count</th><th>Price / month</th></tr></thead><tbody>${p.types.map((t) => `<tr><td class="type">${esc(t.type)}</td><td>${t.count}</td><td class="price">${money(t.price)}</td></tr>`).join("")}</tbody>
    <tfoot><tr><td>Total</td><td class="num">${p.units}</td><td></td></tr></tfoot></table>${aptButtons(p)}</div></article>`;
  H.apartments = async () => {
    const box = $(".apartments"), landlord = user().role === "landlord";
    const draw = async () => {
      const list = await api("/properties/");
      box.setAttribute("aria-busy", "false");
      box.innerHTML = list.map(aptCard).join("") || '<p class="app-data-panel">No apartments yet.</p>';
      if (landlord) box.insertAdjacentHTML("beforeend", '<button class="add-card" type="button" data-bs-toggle="modal" data-bs-target="#addModal"><span class="add-icon"><i class="bi bi-plus-lg"></i></span><b>Add an apartment</b><small>Name, location and house types</small></button>');
    };
    await draw();
    if (!landlord) { $$('[data-bs-target="#addModal"]').forEach((b) => b.remove()); return; }
    const form = $("#addModal form");
    $$("#addModal .type-row").forEach((row, i) => row.insertAdjacentHTML("beforeend", `<div class="mt-2"><label class="mini-label" for="names${i + 1}">Unit names <span class="opt">Optional</span></label><input class="form-control" type="text" id="names${i + 1}" name="house_names_${i + 1}" placeholder="e.g. A1, A2, A3 (leave empty for U1, U2, ...)"></div>`));
    onSubmit(form, async (v) => {
      let photo = v.photo_url || "";
      const file = $("#aptPhotoFile").files[0];
      if (file) {
        if (file.size > 1.5e6) throw new Error("Photo is too large (max 1.5 MB). Use a smaller image or a photo URL.");
        photo = await new Promise((ok, no) => { const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(file); });
      }
      const types = [1, 2, 3].map((i) => ({ type: v["house_type_" + i], count: v["house_count_" + i], price: v["house_price_" + i], names: v["house_names_" + i] })).filter((t) => t.type);
      const p = await api("/properties/", { method: "POST", body: { name: v.apartment_name, location: v.location, category: v.property_category, photo, types } });
      form.reset(); closeModal($("#addModal")); await draw();
      show($("#apartment-added"), `${esc(p.name)} added with ${p.units} units.`);
    });
  };


  // ================================================== managers: find apartments, see landlords and manager status
  H.findapartments = async () => {
    const list = await api("/marketplace/"), box = $("#mktList"), q = $("#mktSearch"), st = $("#mktStatus");
    const badge = { yours: ["badge-active", "Managed by you"], managed: ["badge-approved", "Has a manager"], open: ["badge-pending", "Needs a manager"] };
    const draw = () => {
      const t = q.value.trim().toLowerCase();
      const rows = list.filter((p) => (!st.value || p.status === st.value) && (!t || (p.name + " " + p.location + " " + p.landlord.name).toLowerCase().includes(t)));
      $("#mktCount").textContent = `${rows.length} of ${list.length}`;
      box.setAttribute("aria-busy", "false");
      box.innerHTML = rows.map((p) => aptCard(p).replace('<table class="types">',
        `<p class="apt-meta mb-2"><span class="status-badge ${badge[p.status][0]}">${badge[p.status][1]}</span>${reqControl(p)}</p>
         <p class="apt-meta"><i class="bi bi-person"></i> Landlord: <b>${esc(p.landlord.name)}</b><span class="sep">·</span><a href="mailto:${esc(p.landlord.email)}">${esc(p.landlord.email)}</a>${p.landlord.phone ? `<span class="sep">·</span>${esc(p.landlord.phone)}` : ""}</p>
         <table class="types">`)).join("") || '<p class="app-data-panel">No apartments match your search.</p>';
    };
    q.addEventListener("input", draw); st.addEventListener("change", draw); draw();
  };

  // ================================================== tenants list + invite tenant
  function modal(id, title, body) {
    document.body.insertAdjacentHTML("beforeend", `<div class="modal fade" id="${id}" tabindex="-1" aria-hidden="true"><div class="modal-dialog modal-dialog-centered"><div class="modal-content">
      <div class="modal-header"><h2 class="modal-title">${title}</h2><button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Close"></button></div><div class="modal-body">${body}</div></div></div></div>`);
    return $("#" + id);
  }
  H.tenantslist = async () => {
    const [data, props] = await Promise.all([api("/tenants/"), api("/properties/")]);
    const T = data.tenants;
    $$(".portal-switch").forEach((e) => e.remove());
    const stats = $$(".stats .stat b");
    stats[0].textContent = T.length; stats[1].textContent = data.rent_roll.toLocaleString(); stats[2].textContent = data.outstanding.toLocaleString();
    $$(".stats .stat")[2].querySelector("div > span").textContent = `Outstanding · ${data.overdue_units} unit${data.overdue_units === 1 ? "" : "s"}`;
    $(".panel-head .status").textContent = `${data.properties.length} propert${data.properties.length === 1 ? "y" : "ies"} · ${MONTHS[new Date().getMonth()].slice(0, 3)} ${new Date().getFullYear()}`;
    const rank = (key, dir = 1) => { const s = [...T].sort((a, b) => (a[key] > b[key] ? dir : -dir)); return new Map(s.map((t, i) => [t.id, i + 1])); };
    const rU = rank("unit"), rN = rank("name"), rR = rank("rent"), rD = rank("since", -1);
    const diff = (iso) => { const m = Math.max(1, Math.round((Date.now() - toDate(iso)) / 2.63e9)); return m >= 12 ? Math.floor(m / 12) + " yrs" : m + " mos"; };
    $(".rows").innerHTML = T.map((t) => `<details class="trow" data-tid="${t.id}" data-p="${t.property_id}" data-s="${t.status}" style="--u:${rU.get(t.id)}; --n:${rN.get(t.id)}; --r:${rR.get(t.id)}; --d:${rD.get(t.id)};"><summary>
      <span class="c-unit"><span class="unit-badge">${esc(t.unit || "—")}</span></span><span class="who"><span class="who-avatar">${initials(t.name)}</span><span class="text-truncate"><b>${esc(t.name)}</b><span>${esc(t.property)}</span></span></span>
      <span class="c-meta"><span class="c-rent"><b>${t.rent.toLocaleString()}</b> <span>/mo</span></span><span class="c-date"><b>${fmt(t.since, true)}</b><span>${diff(t.since)}</span></span>
      <span class="c-status"><span class="chip ${t.status === "paid" ? "chip-paid" : "chip-over"}">${t.status === "paid" ? "Paid" : "Overdue"}</span></span></span><span class="chev"><i class="bi bi-chevron-down"></i></span></summary>
      <div class="tdetail"><dl class="tdetail-grid mb-0"><div><dt>Contact</dt><dd><a href="mailto:${esc(t.email)}">${esc(t.email)}</a>${t.phone ? `<br><a href="tel:${esc(t.phone)}">${esc(t.phone)}</a>` : ""}</dd></div>
      <div><dt>Payment ref</dt><dd>${esc(t.ref)}</dd></div><div class="tactions"><a class="btn btn-sage btn-sm" href="mailto:${esc(t.email)}"><i class="bi bi-envelope"></i>Email ${esc(t.name.split(" ")[0])}</a>${t.pending ? ` <button class="btn btn-outline-earth btn-sm" data-resend-tenant="${t.id}">Resend login details</button><span class="small text-muted ms-2">Has not signed in yet</span>` : ""} <button class="btn btn-outline-earth btn-sm" data-t-edit="${t.id}">Edit</button> <button class="btn btn-outline-earth btn-sm" data-t-reset="${t.user_id}" data-name="${esc(t.name)}">Reset password</button> <button class="btn btn-outline-earth btn-sm text-danger border-danger" data-t-out="${t.id}">Move out</button></div></dl></div></details>`).join("")
      || '<p class="p-3 text-muted">No tenants yet. Use “Invite tenant” to add one.</p>';
    // property pills: rebuild with the real properties, filter with JS
    const bar = $(".toolbar"), firstSep = $(".sep", bar);
    $$('input[name="fprop"], label.pill', bar).forEach((e) => { if (e.matches('[name="fprop"]') || e.getAttribute("for")?.startsWith("f")) e.remove(); });
    const pills = `<input class="vh-radio" type="radio" name="fprop" id="fAll" value="" checked /><label class="pill" for="fAll">All <span class="n">${T.length}</span></label>` +
      data.properties.map((p) => `<input class="vh-radio" type="radio" name="fprop" id="fp${p.id}" value="${p.id}" /><label class="pill" for="fp${p.id}">${esc(p.name)} <span class="n">${T.filter((t) => t.property_id === p.id).length}</span></label>`).join("");
    firstSep.insertAdjacentHTML("beforebegin", pills);
    $$('input[name="fprop"]', bar).forEach((i) => i.addEventListener("change", () => $$(".trow").forEach((r) => (r.hidden = !!i.value && r.dataset.p !== i.value))));
    $$("#sPaid ~ label .n, label[for=sPaid] .n").forEach((n) => (n.textContent = T.filter((t) => t.status === "paid").length));
    $$("label[for=sOver] .n").forEach((n) => (n.textContent = T.filter((t) => t.status === "overdue").length));
    $(".css-note")?.remove();
    $(".empty")?.remove();   // sample "No overdue tenants at Casa Verde" message
    $(".rows").addEventListener("click", async (e) => {
      const b = e.target.closest("[data-resend-tenant]"); if (!b) return;
      b.disabled = true;
      try {
        const x = await api(`/tenants/${b.dataset.resendTenant}/resend/`, { method: "POST" });
        b.textContent = x.emailed ? "Sent ✓" : "Email failed";
        if (!x.emailed) b.parentElement.insertAdjacentHTML("beforeend", `<p class="small text-danger mt-2 mb-0 w-100">${esc(credsMsg(x))}</p>`);
      } catch (x) { b.textContent = x.message; } finally { b.disabled = false; }
    });
    // invite tenant
    const vacant = props.flatMap((p) => p.unit_list.filter((u) => u.vacant).map((u) => ({ ...u, prop: p.name })));
    const m = modal("inviteTenantModal", "Invite a tenant", `<form id="inviteTenantForm">${vacant.length ? "" : '<p class="small text-muted">There are no vacant units in your properties yet. Add units first, or ask the landlord.</p>'}<div class="mb-3"><label class="form-label">Vacant unit</label><select class="form-select" name="unit" required><option value="">Choose a unit…</option>${vacant.map((u) => `<option value="${u.id}">${esc(u.prop)} · ${esc(u.name)} (${esc(u.type)}) · ${money(u.rent)}</option>`).join("")}</select></div>
      <div class="mb-3"><label class="form-label">Full name</label><input class="form-control" name="name" required></div><div class="mb-3"><label class="form-label">Email</label><input class="form-control" type="email" name="email" required></div>
      <div class="mb-3"><label class="form-label">Mobile</label><input class="form-control" name="phone"></div><button class="btn btn-sage w-100" type="submit">Send invitation</button></form>`);
    $$('a[href^="mailto:invites"]').forEach((a) => { a.removeAttribute("href"); a.setAttribute("role", "button"); a.addEventListener("click", () => new bootstrap.Modal(m).show()); });
    onSubmit($("#inviteTenantForm"), async (v, f) => {
      const r = await api("/invites/", { method: "POST", body: { ...v, role: "tenant" } });
      notice(f, credsMsg(r), true);
    });
  };

  // ================================================== managers (landlord)
  H.propertymanagerlist = async () => {
    const [data, invs, dir] = await Promise.all([api("/managers/"), api("/invites/"), api("/manager-directory/")]);
    const tags = (a) => a.map((s) => `<span class="prop-tag">${esc(s)}</span>`).join("");
    $("#managerDirectory").innerHTML = dir.map((m) => `<article class="card-manager"><div class="mgr-head"><div class="mgr-who"><span class="mgr-avatar">${initials(m.name)}</span><div class="mgr-title"><b>${esc(m.name)}</b><span>${esc(m.headline)}</span></div></div><span class="status-badge badge-active">${m.experience} yrs</span></div>
      <div class="mgr-grid"><div class="grid-cell"><small>Service areas</small><b>${esc(m.areas)}</b></div><div class="grid-cell"><small>Skills</small><div class="prop-tags">${tags(m.skills)}</div></div><div class="grid-cell"><small>Property types</small><div class="prop-tags">${tags(m.types)}</div></div></div>
      <div class="mgr-activity">${esc(m.bio)}</div><div class="mgr-actions"><span class="small text-muted">Listed on Makazi Care</span><button class="btn btn-sage btn-sm" data-assign="${m.id}" data-name="${esc(m.name)}">Add to my property</button></div></article>`).join("") || '<p class="text-muted">No managers have listed themselves yet.</p>';
    const strip = $$(".stats-strip .stat-item");
    strip[0].querySelector("b").textContent = data.managers.length + " Active"; strip[0].querySelector("span:last-child").textContent = "Managers on your properties";
    strip[1].querySelector("b").textContent = invs.length + " Invite" + (invs.length === 1 ? "" : "s") + " sent"; strip[1].querySelector("span:last-child").textContent = "Awaiting setup";
    strip[2].querySelector("b").textContent = data.units + " Units"; strip[2].querySelector("span:last-child").textContent = (data.units ? Math.round((100 * data.covered) / data.units) : 0) + "% portfolio covered";
    const sn = $(".security-note div");
    if (sn) sn.innerHTML = "<b>Security &amp; financial safeguards:</b> Property managers only have operational access (tenants, requests and rent follow-up). They <em>cannot</em> change your PayBill or bank details, which only you control under Payment setup.";
    const tagsP = (ps) => ps.map((p) => `<span class="prop-tag"><i class="bi bi-building"></i>${esc(p.name)} (${p.units})</span>`).join("");
    const draw = (d, iv) => {
      $$("#managerRecords article.card-manager").forEach((e) => e.remove());
      const html = d.managers.map((m) => `<article class="card-manager highlight"><div class="mgr-head"><div class="mgr-who"><span class="mgr-avatar">${initials(m.name)}</span><div class="mgr-title"><b>${esc(m.name)}</b><span>Property manager · Joined ${fmt(m.since, true)}</span></div></div><span class="status-badge badge-active">Active</span></div>
        <div class="mgr-grid"><div class="grid-cell"><small>Assigned properties</small><div class="prop-tags">${tagsP(m.properties)}</div></div><div class="grid-cell"><small>Contact details</small><b>${esc(m.phone || "—")}</b><span class="small text-muted">${esc(m.email)}</span></div></div>
        <div class="mgr-actions"><span class="small text-muted">Last active: ${m.last_login ? fmt(m.last_login, true) : "never"}</span><a class="btn btn-sage btn-sm" href="mailto:${esc(m.email)}"><i class="bi bi-envelope"></i>Email ${esc(m.name.split(" ")[0])}</a> <button class="btn btn-outline-earth btn-sm" data-t-reset="${m.id}" data-name="${esc(m.name)}">Reset password</button> <button class="btn btn-outline-earth btn-sm text-danger border-danger" data-terminate="${m.id}" data-name="${esc(m.name)}" data-props="${esc(JSON.stringify(m.properties))}">Terminate</button></div></article>`).join("") +
        iv.map((i) => `<article class="card-manager"><div class="mgr-head"><div class="mgr-who"><span class="mgr-avatar pending">${initials(i.name)}</span><div class="mgr-title"><b>${esc(i.name)}</b><span>Invited ${fmt(i.created, true)}</span></div></div><span class="status-badge badge-pending">Invite Sent</span></div>
        <div class="mgr-grid"><div class="grid-cell"><small>Assigned properties</small><div class="prop-tags">${tagsP(i.properties)}</div></div><div class="grid-cell"><small>Contact details</small><b>${esc(i.phone || "—")}</b><span class="small text-muted">${esc(i.email)}</span></div></div>
        <div class="mgr-actions"><span class="small text-muted">Waiting for their first sign-in</span><div class="d-flex gap-2"><button class="btn btn-outline-earth btn-sm" data-resend="${i.id}">Resend invite</button><button class="btn btn-outline-earth btn-sm text-danger border-danger" data-revoke="${i.id}">Revoke</button></div></div></article>`).join("");
      $("#managerRecords").insertAdjacentHTML("afterbegin", html);
    };
    draw(data, invs);
    $("#managerRecords").addEventListener("click", async (e) => {
      const r = e.target.closest("[data-resend]"), v = e.target.closest("[data-revoke]");
      if (r) { const x = await api(`/invites/${r.dataset.resend}/`, { method: "POST" }); r.textContent = x.emailed ? "Sent ✓" : "Email failed"; if (!x.emailed) { const ban = $("#manager-onboarded"); $("div", ban).innerHTML = credsHtml(x, "Login details."); show(ban); } }
      if (v) { await api(`/invites/${v.dataset.revoke}/`, { method: "DELETE" }); draw(await api("/managers/"), await api("/invites/")); }
    });
    $(".prop-select-box").innerHTML = data.properties.map((p) => `<div class="form-check"><input class="form-check-input" type="checkbox" id="ap${p.id}" name="assigned_prop" value="${p.id}" checked /><label class="form-check-label" for="ap${p.id}"><strong>${esc(p.name)}</strong> (${p.units} units)</label></div>`).join("");
    onSubmit($("#onboardModal form"), async (v, f) => {
      const res = await api("/invites/", { method: "POST", body: { role: "manager", name: v.manager_name, email: v.manager_email, phone: v.manager_phone, scope: v.permission_scope, welcome: v.welcome_message, properties: checked("assigned_prop") } });
      f.reset(); closeModal($("#onboardModal")); draw(await api("/managers/"), await api("/invites/"));
      const ban = $("#manager-onboarded"), msg = $("div", ban);
      msg.innerHTML = credsHtml(res, "Manager onboarded.");
      show(ban);
    });
  };

  H["manager-profile"] = async () => {
    const p = await api("/manager/profile/"), f = $("#managerProfileForm");
    $("#profileHeadline").value = p.headline; $("#profileBio").value = p.bio; $("#profileExperience").value = p.experienceYears; $("#profileAreas").value = p.serviceAreas; $("#profileListed").checked = p.listed;
    $$('input[name="managerSkill"]').forEach((i) => (i.checked = p.skills.includes(i.value))); $$('input[name="managerPropertyType"]').forEach((i) => (i.checked = p.propertyTypes.includes(i.value)));
    onSubmit(f, async (v) => { await api("/manager/profile/", { method: "PUT", body: { ...v, skills: checked("managerSkill"), propertyTypes: checked("managerPropertyType"), listed: $("#profileListed").checked } }); notice(f, "Listing saved.", true); });
  };

  // ================================================== requests: extensions, relocations, maintenance (staff)
  H.extensionrequests = async () => {
    const [list, tn] = await Promise.all([api("/extensions/"), api("/tenants/")]);
    const pend = list.filter((x) => x.status === "pending");
    const cells = $$(".stats-strip .stat-item");
    cells[0].querySelector("b").textContent = pend.length + " Pending"; cells[1].querySelector("b").textContent = money(pend.reduce((a, x) => a + x.rent, 0));
    cells[2].querySelector("b").textContent = (tn.tenants.length ? Math.round((100 * tn.tenants.filter((t) => t.status === "paid").length) / tn.tenants.length) : 100) + "% On-time";
    $$(".action-banner, article.card-ext, .modal").forEach((e) => e.remove());
    const counts = { fAll: list.length, fPending: pend.length, fApproved: list.filter((x) => x.status === "approved").length, fDenied: list.filter((x) => x.status === "denied").length };
    Object.entries(counts).forEach(([id, n]) => { const l = $(`label[for=${id}] .n`); if (l) l.textContent = n; });
    const badge = { pending: ["badge-pending", "Needs your decision"], approved: ["badge-approved", "Approved"], denied: ["badge-denied", "Denied"] };
    const html = list.map((x) => `<article class="card-ext ${x.status === "pending" ? "pending-highlight" : ""}" data-status="${x.status}"><div class="ext-head"><div class="ext-who"><span class="unit-badge unit-pill">${esc(x.unit)}</span>
      <div class="tenant-name"><b>${esc(x.tenant)}</b><span>${esc(x.property)} · ${x.months} month${x.months === 1 ? "" : "s"} as tenant</span></div></div><span class="status-badge ${badge[x.status][0]}">${badge[x.status][1]}</span></div>
      <div class="ext-facts"><div class="fact-cell"><small>Monthly Rent</small><b>${money(x.rent)}</b></div><div class="fact-cell"><small>Standard Due Date</small><b>${fmt(x.due, true)}</b></div>
      <div class="fact-cell"><small>Requested Date</small><b class="highlight-date">${fmt(x.new_due, true)} (+${x.extra_days} days)</b></div><div class="fact-cell"><small>Payment Plan</small><b>${x.plan === "split" ? "Split payment" : "Full on new date"}</b></div></div>
      <div class="ext-note"><i class="bi bi-chat-left-quote"></i><b>Reason:</b> ${esc(x.reason || "—")}${x.notes ? `<div class="mt-1 ps-3 text-secondary">“${esc(x.notes)}”</div>` : ""}</div>
      <div class="tenant-history"><i class="bi bi-shield-check"></i><span class="fw-semibold">Tenant history:</span><span class="tag-history">${x.overdue_count} overdue rent${x.overdue_count === 1 ? "" : "s"}</span><span class="tag-history">${x.prior} prior extension${x.prior === 1 ? "" : "s"}</span></div>
      <div class="ext-actions"><span class="small text-muted">Submitted ${fmt(x.created, true)} · Ref: ${esc(x.ref)}</span>${x.status === "pending" ? `<div class="d-flex gap-2"><button class="btn btn-outline-clay btn-sm" data-decide="denied" data-id="${x.id}"><i class="bi bi-x-circle"></i>Deny</button><button class="btn btn-sage btn-sm" data-decide="approved" data-id="${x.id}"><i class="bi bi-check-circle"></i>Approve</button></div>` : ""}</div></article>`).join("") || '<p class="text-muted mt-3">No extension requests yet.</p>';
    $(".toolbar").insertAdjacentHTML("afterend", html);
    document.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-decide]"); if (!b) return;
      b.disabled = true;
      try { const r = await api(`/extensions/${b.dataset.id}/`, { method: "PATCH", body: { status: b.dataset.decide } }); flash(esc(r.detail || "Updated.")); setTimeout(() => location.reload(), 1600); }
      catch (x) { flash(esc(x.message), false); b.disabled = false; }
    });
  };
  H.pmrequests = async () => {
    const [list, props] = await Promise.all([api("/maintenance/"), api("/properties/")]);
    const now = new Date();
    $(".date-chip").innerHTML = `<i class="bi bi-calendar3" aria-hidden="true"></i>${MONTHS[now.getMonth()]} ${now.getFullYear()}`;
    const lu = byText("span", "Last updated"); if (lu) lu.textContent = "Last updated " + fmt(now.toISOString(), true);
    const sr = $("#schedule-ready span"); if (sr) sr.innerHTML = "<b>Visit scheduled.</b> The tenant can see it on their maintenance page.";
    const state = (m) => (m.status === "in_progress" ? "scheduled" : m.status);
    const lab = { new: ["status-new", "Needs review"], scheduled: ["status-scheduled", "Scheduled"], resolved: ["status-resolved", "Resolved"] };
    const box = $(".ticket-list");
    box.innerHTML = list.map((m) => { const s = state(m); return `<details class="ticket" data-property="${m.property_id}" data-state="${s}"><summary><span class="ticket-icon"><i class="bi bi-${iconFor(m.category)}"></i></span>
      <span><span class="ticket-id">${m.code}${m.category ? " · " + esc(m.category) : ""}</span><span class="ticket-title">${esc(m.title)}</span><span class="ticket-meta">${esc(m.tenant)} · ${esc(m.unit)} · ${esc(m.property)}</span></span>
      <span class="ticket-status ${lab[s][0]}">${m.status === "in_progress" ? "In progress" : lab[s][1]}</span><span class="chevron"><i class="bi bi-chevron-down"></i></span></summary>
      <div class="ticket-body"><div class="ticket-details"><div><span class="detail-label">Reported</span><span class="detail-value">${fmt(m.created, true)}</span></div><div><span class="detail-label">Priority</span><span class="detail-value">${esc(m.urgency || "Normal")}</span></div>
      <div><span class="detail-label">Visit</span><span class="detail-value">${m.visit_date ? fmt(m.visit_date) + " · " + esc(m.visit_slot) : "Not scheduled"}</span></div></div>
      <p class="request-note"><i class="bi bi-chat-quote"></i>${esc(m.description || "No details given.")}</p>
      <div class="ticket-actions">${m.status === "new" ? `<button class="btn btn-olive btn-sm" data-schedule="${m.id}" data-bs-toggle="modal" data-bs-target="#scheduleModal"><i class="bi bi-calendar-plus"></i>Schedule a visit</button>` : ""}
      ${m.status === "scheduled" ? `<button class="btn btn-olive btn-sm" data-status="in_progress" data-id="${m.id}">Start work</button>` : ""}${m.status !== "resolved" && m.status !== "new" ? `<button class="btn btn-sage btn-sm" data-status="resolved" data-id="${m.id}">Mark resolved</button>` : ""}
      <a class="btn btn-outline-earth btn-sm" href="mailto:${esc(m.email)}?subject=Update%20on%20${m.code}"><i class="bi bi-envelope"></i>Email ${esc(m.tenant.split(" ")[0])}</a></div></div></details>`; }).join("") || '<p class="text-muted p-3">No maintenance requests.</p>';
    const apply = () => { const p = readState("property"); $$(".ticket").forEach((t) => (t.hidden = !!p && t.dataset.property !== p)); };
    propertyPills($$(".filter-group")[0], props, apply);
    box.addEventListener("click", async (e) => {
      const s = e.target.closest("[data-status]"), sc = e.target.closest("[data-schedule]");
      if (sc) $("#scheduleTicket").innerHTML = `<option value="${sc.dataset.schedule}">${esc(list.find((m) => m.id == sc.dataset.schedule).title)}</option>`;
      if (s) { await api(`/maintenance/${s.dataset.id}/`, { method: "PATCH", body: { status: s.dataset.status } }); location.reload(); }
    });
    $("#scheduleTicket").innerHTML = list.filter((m) => m.status === "new").map((m) => `<option value="${m.id}">${esc(m.code + " · " + m.title)}</option>`).join("");
    onSubmit($("#scheduleModal form"), async () => {
      await api(`/maintenance/${$("#scheduleTicket").value}/`, { method: "PATCH", body: { status: "scheduled", visit_date: $("#scheduleDate").value, visit_slot: $("#scheduleTime").selectedOptions[0].textContent, note: "Technician: " + $("#technician").selectedOptions[0].textContent } });
      closeModal($("#scheduleModal")); location.reload();
    });
  };

  // ================================================== payments: setup + reports
  // Daraja helpers on the payment-setup page: register the URLs with Safaricom, and (sandbox only) simulate a payment.
  function darajaTools(s) {
    const box = $("#callbackUrls"); if (!box || !s.confirmationUrl) return;
    const note = $$("p", box).find((p) => p.textContent.includes("Re-saving")); if (note) note.textContent = "Register these URLs once. They only change if you change your PayBill number.";
    if (!$("#regUrls")) {
      box.insertAdjacentHTML("beforeend", `<div class="mt-3"><button type="button" class="btn btn-sage" id="regUrls">Register URLs with Safaricom</button></div><p id="darajaMsg" class="small mt-2 mb-0" role="status"></p>
        <div id="simBox" class="mt-4" hidden><h3 class="h6">Sandbox test</h3><p class="small mb-2">Simulate a tenant paying your PayBill.</p><div class="d-flex flex-wrap gap-2">
        <input class="form-control" id="simRef" placeholder="Tenant account reference (e.g. MC1A2B3C)" style="max-width:17rem"><input class="form-control" id="simAmt" type="number" min="1" placeholder="Amount" style="max-width:9rem">
        <button type="button" class="btn btn-outline-earth" id="simBtn">Simulate payment</button></div></div>`);
      const say = (m, ok) => { const e = $("#darajaMsg"); e.textContent = m; e.className = "small mt-2 mb-0 " + (ok ? "text-success" : "text-danger"); };
      const run = (btn, path, body, done) => btn.addEventListener("click", async () => { btn.disabled = true; try { say((await api(path, { method: "POST", body })).detail + (done || ""), true); } catch (x) { say(x.message, false); } finally { btn.disabled = false; } });
      run($("#regUrls"), "/payment-settings/register-urls/");
      $("#simBtn").addEventListener("click", () => { const b = $("#simBtn"); b.disabled = true; api("/payment-settings/simulate/", { method: "POST", body: { ref: $("#simRef").value, amount: $("#simAmt").value } }).then((r) => say(r.detail + " Check the tenant's receipts in a few seconds.", true)).catch((x) => say(x.message, false)).finally(() => (b.disabled = false)); });
    }
    $("#simBox").hidden = s.env !== "sandbox";
    if (!s.daraja) $("#darajaMsg").textContent = "Daraja keys are not set yet (MPESA_CONSUMER_KEY / MPESA_CONSUMER_SECRET in backend/.env).";
  }

  H.collections = async () => {
    const form = $("#collectionSettingsForm"), showUrls = (r) => {
      if (!r.confirmationUrl) return;
      $("#callbackUrls").hidden = false; $("#confirmationUrl").textContent = r.confirmationUrl; $("#validationUrl").textContent = r.validationUrl;
      $("#callbackWarning").hidden = r.confirmationUrl.startsWith("https://");
    };
    const s = await api("/payment-settings/");
    form.shortCode.value = s.shortCode; form.bankName.value = s.bankName; form.bankAccountName.value = s.bankAccountName; form.bankAccountNumber.value = s.bankAccountNumber; showUrls(s); darajaTools(s);
    onSubmit(form, async (v, f) => { const r = await api("/payment-settings/", { method: "PUT", body: v }); showUrls(r); darajaTools(r); notice(f, "Payment details saved.", true); });
    const cf = $("#chargeGenerationForm"), now = new Date();
    cf.month.value = now.getMonth() + 1; cf.year.value = now.getFullYear();
    onSubmit(cf, async (v, f) => { const r = await api("/charges/generate/", { method: "POST", body: v }); notice(f, `${r.created} rent charge(s) created.`, true); });
  };

  function reportPage(cfg) {
    return async () => {
      const mSel = $("#reportMonth"), ySel = $("#reportYear"), now = new Date();
      $$('label[for="statusOverdue"]').forEach((l) => (l.textContent = "Not paid"));
      if (mSel) { const keys = $$("option", mSel); mSel.value = keys[now.getMonth()].value; }
      if (ySel && ![...ySel.options].some((o) => o.value == now.getFullYear())) ySel.add(new Option(now.getFullYear(), now.getFullYear()));
      if (ySel) ySel.value = now.getFullYear();
      const keep = sessionStorage.getItem("reportPeriod");
      if (keep) {
        sessionStorage.removeItem("reportPeriod"); const k = JSON.parse(keep);
        if (mSel) mSel.value = $$("option", mSel)[k.month - 1].value;
        if (ySel) { if (![...ySel.options].some((o) => o.value == k.year)) ySel.add(new Option(k.year, k.year)); ySel.value = k.year; }
      }
      let data, period = {};
      const render = () => {
        const p = readState("property"), rows = data.rows.filter((r) => !p || String(r.property_id) === p);
        const exp = rows.reduce((a, r) => a + r.amount, 0), col = rows.reduce((a, r) => a + r.paid, 0), over = rows.filter((r) => r.status === "overdue").length;
        cfg.draw(rows, { exp, col, over, rate: exp ? Math.round((100 * col) / exp) : 0, data, ...period });
      };
      const fetchData = async () => {
        const mi = mSel ? $$("option", mSel).findIndex((o) => o.value === mSel.value) + 1 : now.getMonth() + 1;
        period = { month: mi, year: +(ySel ? ySel.value : now.getFullYear()) };
        data = await api(`/reports/payments/?month=${mi}&year=${period.year}`);
      };
      const stamp = () => { const e = $("#liveStamp"); if (e) e.textContent = "Live: this page updates by itself when a payment comes in. Last checked " + new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" }); };
      const load = async () => { await fetchData(); propertyPills($$(".filter-group")[0], data.properties, render); render(); stamp(); };
      const refresh = async () => { if (document.hidden) return; try { await fetchData(); render(); stamp(); } catch { /* try again next time */ } };
      $("main h1")?.insertAdjacentHTML("afterend", '<p class="small text-muted mb-2" id="liveStamp"></p>');
      [mSel, ySel].forEach((e) => e && e.addEventListener("change", load));
      setInterval(refresh, 8000);
      document.addEventListener("visibilitychange", refresh);
      await load();
    };
  }
  const ST = { paid: "Paid", overdue: "Overdue", pending: "Due soon", partial: "Part paid", unbilled: "Not billed" };
  const unpaidCount = (rows) => rows.filter((r) => r.status !== "paid").length;
  H.paymentreport = reportPage({
    draw(rows, t) {
      const v = $$(".summary-item .value-all"); v[0].textContent = money(t.exp); v[1].textContent = money(t.col); v[2].textContent = money(t.exp - t.col);
      $(".note-all").textContent = `${rows.length - unpaidCount(rows)} paid · ${unpaidCount(rows)} not paid`;
      $$(".value-jc, .value-cv, .note-jc, .note-cv, .rate-jc, .rate-cv").forEach((e) => e.remove());
      $$(".rate-all").forEach((e) => (e.textContent = t.rate + "%"));
      const upto = t.data.trend.slice(0, new Date().getFullYear() === +($("#reportYear").value) ? new Date().getMonth() + 1 : 12);
      $(".chart-plot").innerHTML = upto.slice(-7).map((m) => `<div class="bar-column"><div class="bar-track"><div class="bar-fill" style="height:${m.rate}%"></div></div><span>${MONTHS[m.month - 1].slice(0, 3)}</span></div>`).join("");
      const sl = upto.slice(-7), cr = $(".chart-range");
      if (cr) cr.textContent = sl.length ? `${MONTHS[sl[0].month - 1].slice(0, 3)} – ${MONTHS[sl[sl.length - 1].month - 1].slice(0, 3)} ${$("#reportYear").value}` : "No data yet";
      $$(".transaction").forEach((e) => e.remove());
      const host = $(".ledger-list") || $("#transactions");
      host.insertAdjacentHTML("beforeend", rows.map((r) => `<article class="transaction" data-property="${r.property_id}" data-status="${r.status === "paid" ? "paid" : "overdue"}"><div class="person"><span class="person-avatar">${initials(r.tenant)}</span><span><span class="person-name">${esc(r.tenant)}</span><span class="person-unit">Unit ${esc(r.unit)}</span></span></span>
        <span class="prop-name">${esc(r.property)}</span><span class="transaction-amount">${money(r.amount)}</span><span><span class="payment-status is-${r.status === "paid" ? "paid" : "overdue"}">${ST[r.status]}</span><span class="payment-date"><small>${r.status === "paid" ? fmt(r.paid_at) : r.status === "unbilled" ? "No rent charge yet" : "Due " + fmt(r.due)}</small></span>${chargeLink(r)}</span></article>`).join("") || '<p class="p-3 text-muted">No rent charges for this period.</p>');
    },
  });
  H.pmpaymentreport = reportPage({
    draw(rows, t) {
      const mi = (t.month || new Date().getMonth() + 1) - 1, yr = t.year || new Date().getFullYear(), month = `${MONTHS[mi]} ${yr}`;
      const items = $$(".summary-item"), val = (i, v) => { const e = $(".value-all", items[i]); if (e) e.textContent = v; };
      val(0, money(t.exp)); val(1, money(t.col)); val(2, money(t.exp - t.col));
      $(".summary-note", items[0]).textContent = `${rows.length} unit${rows.length === 1 ? "" : "s"} billed`;
      $(".note-all").textContent = `${rows.length - unpaidCount(rows)} paid · ${unpaidCount(rows)} not paid`;
      $$(".value-jc, .value-cv, .note-jc, .note-cv, .rate-jc, .rate-cv").forEach((e) => e.remove());
      $(".rate-all").textContent = t.rate + "%";
      $(".progress-fill").style.width = t.rate + "%";
      $(".month-chip").innerHTML = `<i class="bi bi-calendar3" aria-hidden="true"></i>${month}`;
      $(".collection-top strong").textContent = `${MONTHS[mi]} ${yr} collection progress`;
      $(".ledger-heading p").textContent = `${MONTHS[mi]} ${yr} payments and unpaid balances by tenant.`;
      $$(".payment-row, .js-empty").forEach((e) => e.remove());
      $(".ledger").insertAdjacentHTML("beforeend", rows.map((r) => `<article class="payment-row" data-property="${r.property_id}" data-status="${r.status === "paid" ? "paid" : "overdue"}"><div class="resident"><span class="resident-avatar">${initials(r.tenant)}</span><span><span class="resident-name">${esc(r.tenant)}</span><span class="resident-unit">Unit ${esc(r.unit)}</span></span></div>
        <span class="property-name">${esc(r.property)}</span><span class="payment-amount">${money(r.amount)}</span><span class="payment-date">${r.status === "paid" ? fmt(r.paid_at) : "Not received"}<small>${r.status === "paid" ? "M-Pesa PayBill" : "Due " + fmt(r.due)}</small></span>
        <span><span class="status-chip status-${r.status === "paid" ? "paid" : "overdue"}">${ST[r.status]}</span>${r.status !== "paid" ? `<a class="action-link d-block mt-1" href="mailto:${esc(r.email)}?subject=Friendly%20rent%20reminder">Send reminder</a>` : ""}</span></article>`).join("") || '<p class="js-empty p-3 text-muted">No rent charges this month yet.</p>');
    },
  });

  // ================================================== landlord subscription
  async function subscriptionBanner() {
    try {
      const s = await api("/subscription/");
      if (!(s.status === "grace" || s.status === "expired" || s.days_left <= 5)) return;
      const msg = { trial: `Your free trial ends in ${s.days_left} day${s.days_left === 1 ? "" : "s"}.`, active: `Your subscription ends in ${s.days_left} day${s.days_left === 1 ? "" : "s"}.`,
        grace: `Your subscription has ended. You have ${s.days_left} day${s.days_left === 1 ? "" : "s"} left before adding properties and inviting people is blocked.`, expired: "Your subscription has expired. Renew to add properties, invite people and prepare rent charges." }[s.status];
      const main = $("main"); if (!main) return;
      main.insertAdjacentHTML("afterbegin", `<div class="container pt-3"><div class="alert alert-${s.status === "expired" ? "danger" : "warning"} d-flex flex-wrap justify-content-between align-items-center gap-2 mb-0" role="status"><span>${msg}</span><a class="btn btn-sm btn-sage" href="subscription.html">${s.status === "trial" ? "Subscribe" : "Renew"}</a></div></div>`);
    } catch { /* the banner is optional */ }
  }
  H.subscription = async () => {
    const LABEL = { trial: "Free trial", active: "Active", grace: "Grace period", expired: "Expired" };
    let S;
    const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;
    const draw = async () => {
      S = await api("/subscription/");
      $("#subStatus").textContent = LABEL[S.status]; $("#subStatus").dataset.state = S.status;
      $("#subLine").textContent = { trial: `Your free trial ends on ${fmt(S.until, true)} (${plural(S.days_left, "day")} left).`, active: `Active until ${fmt(S.until, true)} (${plural(S.days_left, "day")} left).`,
        grace: `Your subscription ended. You have until ${fmt(S.until, true)} to renew.`, expired: "Your subscription has expired. Renew below to continue adding properties, inviting people and preparing rent charges." }[S.status];
      $("#subUnits").textContent = `You have ${plural(S.current_units, "unit")}. ` + (S.status === "trial" ? "Units are unlimited during your trial." : `Your plan covers ${plural(S.covered_units, "unit")}.`);
      $("#subPrice").textContent = `${money(S.rate)} per unit per month (minimum ${S.min_units} units). Your price: ${S.billed_units} units × ${money(S.rate)} = ${money(S.price)} per month. Rent paid by your tenants is always recorded, even if your subscription lapses.`;
      const sel = $("#subMonths"); sel.innerHTML = ""; S.plans.forEach((p) => sel.add(new Option(`${plural(p.months, "month")} · ${money(p.amount)}`, p.months)));
      $("#topupBox").hidden = !S.can_topup;
      const chip = { paid: "status-paid", failed: "status-overdue" };
      $("#subHistory").innerHTML = S.history.map((h) => `<tr><td>${fmt(h.created, true)}</td><td>${h.kind === "topup" ? "+" + plural(h.units, "unit") : plural(h.months, "month") + " · " + plural(h.units, "unit")}</td><td>${money(h.amount)}</td><td>${esc(h.receipt || "—")}</td>
        <td><span class="status-chip ${chip[h.status] || ""}">${h.status === "failed" ? "Failed" : h.status === "paid" ? "Paid" : "Pending"}</span></td></tr>`).join("") || '<tr><td colspan="5" class="text-muted">No payments yet.</td></tr>';
    };
    await draw();
    const sayTo = (id) => (t, ok) => { const m = $(id); m.textContent = t; m.className = "mt-3 mb-0 " + (ok ? "text-success" : "text-danger"); };
    async function startPay(body, say) {
      const r = await api("/subscription/pay/", { method: "POST", body });
      say(r.detail, true);
      for (let i = 0; i < 20; i++) {
        await new Promise((ok) => setTimeout(ok, 4000));
        const p = await api(`/subscription/payments/${r.id}/`);
        if (p.status === "paid") { say("Payment received. Thank you!", true); return draw(); }
        if (p.status === "failed") { say(p.failure || "The payment was not completed.", false); return draw(); }
      }
      say("Still waiting for confirmation. It will appear in your history when Safaricom confirms it.", true);
    }
    onSubmit($("#subPayForm"), (v) => startPay({ kind: "renewal", months: v.months, phone: v.phone }, sayTo("#subMsg")));
    onSubmit($("#topupForm"), (v) => startPay({ kind: "topup", units: v.units, phone: v.phone }, sayTo("#topupMsg")));
    $("#topupUnits").addEventListener("input", (e) => {
      const n = +e.target.value;
      $("#topupHint").textContent = n > 0 ? `About ${money(Math.max(1, Math.ceil(S.rate * n * S.days_left / 30)))} for the remaining ${plural(S.days_left, "day")} of this period.` : "";
    });
  };

  // ================================================== system admin
  // Rent-due reminder for tenants (shown on every tenant page)
  function rentBanner(h) {
    if (!h.due_date || !(h.balance > 0)) return;
    const today = new Date(); today.setHours(0, 0, 0, 0);
    const days = Math.round((toDate(h.due_date) - today) / 864e5);
    if (days > (h.reminder_days ?? 3)) return;
    const msg = days < 0 ? `Your rent of ${money(h.balance)} was due on ${fmt(h.due_date, true)}. Please pay as soon as you can.`
      : days === 0 ? `Your rent of ${money(h.balance)} is due today.` : `Your rent of ${money(h.balance)} is due in ${days} day${days === 1 ? "" : "s"} (${fmt(h.due_date, true)}).`;
    const main = $("main"); if (!main) return;
    main.insertAdjacentHTML("afterbegin", `<div class="container pt-3"><div class="alert alert-${days < 0 ? "danger" : "warning"} d-flex flex-wrap justify-content-between align-items-center gap-2 mb-0" role="status"><span>${esc(msg)}</span>${page === "tenantpaypage" ? "" : '<a class="btn btn-sm btn-sage" href="tenantpaypage.html">How to pay</a>'}</div></div>`);
  }

  H.adminhomepage = async () => {
    const d = await api("/admin/overview/"), s = d.stats;
    const cells = [["people", "Landlords", s.landlords], ["buildings", "Properties", s.properties], ["door-closed", "Units", s.units], ["person-badge", "Tenants", s.tenants], ["clipboard-check", "Managers", s.managers], ["shield-lock", "Admins", s.admins],
      ["patch-check", "Subscribed", s.subscribed], ["hourglass-split", "Due in 7 days", s.expiring_soon], ["x-octagon", "Expired", s.expired], ["cash-coin", "Subscription income", money(s.revenue)]];
    const stats = $("#adminStats"); stats.setAttribute("aria-busy", "false");
    stats.innerHTML = cells.map(([i, l, n]) => `<div class="admin-stat-cell"><span class="admin-stat-icon"><i class="bi bi-${i}"></i></span><div><b>${n}</b><span>${l}</span></div></div>`).join("");
    const LABEL = { trial: "Free trial", active: "Subscribed", grace: "Grace period", expired: "Expired" }, DUE = { trial: "Trial ends", active: "Next payment due", grace: "Grace ends", expired: "Expired on" };
    const BADGE = { trial: "active", active: "active", grace: "pending", expired: "denied" };
    // search + subscription filter
    const inp = $("#landlordSearchInput"), wrap = document.createElement("div");
    wrap.className = "d-flex flex-wrap gap-2"; inp.before(wrap);
    wrap.insertAdjacentHTML("beforeend", '<select class="form-select" id="subFilter" aria-label="Filter by subscription" style="max-width:14rem"><option value="">All subscriptions</option><option value="soon">Due within 7 days</option><option value="active">Subscribed</option><option value="trial">Free trial</option><option value="grace">Grace period</option><option value="expired">Expired</option></select>');
    wrap.prepend(inp);
    const box = $("#adminLandlordRecords"), draw = () => {
      const q = inp.value.toLowerCase(), f = $("#subFilter").value;
      const rows = d.landlords.filter((l) => (l.name + l.email + l.phone + l.properties.map((p) => p.name).join(" ")).toLowerCase().includes(q)
        && (!f || (f === "soon" ? ["trial", "active", "grace"].includes(l.subscription.status) && l.subscription.days_left <= 7 : l.subscription.status === f)))
        .sort((a, b) => new Date(a.subscription.until) - new Date(b.subscription.until));
      box.setAttribute("aria-busy", "false");
      box.innerHTML = rows.map((l) => { const s = l.subscription, lp = s.last_payment; return `<article class="admin-landlord-card">
        <div class="d-flex flex-wrap justify-content-between align-items-start gap-2"><div><h3>${esc(l.name)}</h3><p class="text-muted small mb-0">${esc(l.email)}${l.phone ? " · " + esc(l.phone) : ""} · Joined ${fmt(l.joined, true)}</p></div>
        <span class="d-flex align-items-center gap-2"><span class="status-badge badge-${BADGE[s.status]}">${LABEL[s.status]}</span><button class="btn btn-outline-earth btn-sm" data-t-reset="${l.id}" data-name="${esc(l.name)}">Reset password</button></span></div>
        <dl class="row small mt-3 mb-3 gx-3 gy-1"><dt class="col-6 col-md-3">${DUE[s.status]}</dt><dd class="col-6 col-md-3">${fmt(s.until, true)}${s.status === "expired" ? "" : ` (${s.days_left} day${s.days_left === 1 ? "" : "s"})`}</dd>
        <dt class="col-6 col-md-3">Plan covers</dt><dd class="col-6 col-md-3">${s.status === "trial" ? "Unlimited (trial)" : s.covered_units + " units"}</dd>
        <dt class="col-6 col-md-3">Monthly price</dt><dd class="col-6 col-md-3">${money(s.rate)} per unit per month</dd>
        <dt class="col-6 col-md-3">Last payment</dt><dd class="col-6 col-md-3">${lp ? `${money(lp.amount)} on ${fmt(lp.date, true)}` : "None yet"}</dd>
        <dt class="col-6 col-md-3">Properties · units · tenants</dt><dd class="col-6 col-md-3">${l.properties.length} · ${l.units} · ${l.tenants}</dd></dl>
        <ul class="admin-property-list">${l.properties.map((p) => `<li><b>${esc(p.name)}</b><br><span class="small text-muted">${esc(p.location)} · ${p.occupied}/${p.units} occupied</span></li>`).join("") || '<li class="text-muted">No properties yet</li>'}</ul></article>`; }).join("") || '<p class="text-muted">No landlords match.</p>';
    };
    draw(); inp.addEventListener("input", draw); $("#subFilter").addEventListener("change", draw);
    // send the "rent due soon" emails right now
    const addBtn = $('a[href="#registerAdmin"].btn');
    if (addBtn) {
      addBtn.insertAdjacentHTML("afterend", '<button type="button" class="btn btn-outline-earth btn-sm ms-2" id="sendReminders"><i class="bi bi-bell me-1" aria-hidden="true"></i>Send rent reminders now</button>');
      $("#sendReminders").addEventListener("click", async (e) => {
        const b = e.currentTarget; b.disabled = true;
        try { const r = await api("/admin/send-reminders/", { method: "POST" }); b.textContent = `Alerts ${r.alerts} · emails ${r.sent}${r.failed ? " (failed " + r.failed + ")" : ""} · SMS ${r.sms}`; } catch (x) { b.textContent = x.message; } finally { b.disabled = false; }
      });
    }
    onSubmit($("#adminRegisterForm"), async (v, f) => { await api("/admin/admins/", { method: "POST", body: { ...v, passwordConfirm: v.password } }); f.reset(); notice(f, "Administrator created.", true); });
  };

  // ================================================== extras: messages, alerts, requests, edit/delete, payments, receipts, statement
  const wrap = (name, fn) => { const orig = H[name]; H[name] = async () => { if (orig) await orig(); await fn(); }; };
  const aptButtons = (p) => (user() && user().role === "landlord" && page === "apartments"
    ? `<div class="d-flex flex-wrap gap-2 mt-3"><button type="button" class="btn btn-outline-earth btn-sm" data-apt-edit="${p.id}"><i class="bi bi-pencil"></i> Edit</button><button type="button" class="btn btn-outline-earth btn-sm" data-apt-units="${p.id}"><i class="bi bi-door-open"></i> Units</button><button type="button" class="btn btn-outline-earth btn-sm text-danger border-danger" data-apt-del="${p.id}"><i class="bi bi-trash"></i> Delete</button></div>` : "");
  const fileToData = (f) => new Promise((ok, no) => { if (f.size > 1.5e6) return no(new Error("Photo is too large (max 1.5 MB).")); const r = new FileReader(); r.onload = () => ok(r.result); r.onerror = no; r.readAsDataURL(f); });

  // ----- reset someone's password (landlord / manager / admin) - the temporary password is shown on screen
  const resetMsg = (r) => `New temporary password for <b>${esc(r.name)}</b>: <code style="font-size:1.05rem">${esc(r.temp_password)}</code>. ${r.emailed ? "It was also emailed to them." : `The email could not be sent (${esc(r.reason)}), so please give it to them yourself.`} They must choose their own password at their next sign-in at ${esc(r.login)}.`;
  if (["tenantslist", "propertymanagerlist", "adminhomepage"].includes(page)) {
    document.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-t-reset]"); if (!b) return;
      if (!confirm(`Reset the password for ${b.dataset.name || "this person"}? Their current password will stop working.`)) return;
      b.disabled = true;
      try { flash(resetMsg(await api(`/users/${b.dataset.tReset}/reset-password/`, { method: "POST" }))); } catch (x) { flash(esc(x.message), false); } finally { b.disabled = false; }
    });
  }

  // ----- apartments: edit, manage units, delete
  if (page === "apartments") {
    document.addEventListener("click", async (e) => {
      const ed = e.target.closest("[data-apt-edit]"), un = e.target.closest("[data-apt-units]"), de = e.target.closest("[data-apt-del]");
      if (!(ed || un || de)) return;
      const id = +(ed || un || de).dataset[ed ? "aptEdit" : un ? "aptUnits" : "aptDel"];
      const p = (await api("/properties/")).find((x) => x.id === id); if (!p) return;
      if (de) {
        if (!confirm(`Delete ${p.name}? Its units are removed too. This cannot be undone.`)) return;
        try { await api(`/properties/${id}/`, { method: "DELETE" }); location.reload(); } catch (x) { flash(esc(x.message), false); }
        return;
      }
      $("#aptModal")?.remove();
      if (ed) {
        const m = modal("aptModal", "Edit apartment", `<form id="aptEditForm"><div class="mb-3"><label class="form-label">Name</label><input class="form-control" name="name" value="${esc(p.name)}" required></div>
          <div class="mb-3"><label class="form-label">Location</label><input class="form-control" name="location" value="${esc(p.location)}" required></div>
          <div class="mb-3"><label class="form-label">Category</label><select class="form-select" name="category"><option value="apartment"${p.category === "apartment" ? " selected" : ""}>Apartment building</option><option value="house"${p.category === "house" ? " selected" : ""}>Houses</option></select></div>
          <div class="mb-3"><label class="form-label">New photo <span class="text-muted">(optional)</span></label><input class="form-control" id="aptEditPhoto" type="file" accept="image/jpeg,image/png,image/webp"></div><button class="btn btn-sage w-100" type="submit">Save changes</button></form>`);
        new bootstrap.Modal(m).show();
        onSubmit($("#aptEditForm"), async (v) => {
          const f = $("#aptEditPhoto").files[0];
          await api(`/properties/${id}/`, { method: "PATCH", body: { name: v.name, location: v.location, category: v.category, photo: f ? await fileToData(f) : "" } });
          location.reload();
        });
      } else {
        const rows = p.unit_list.map((x) => `<tr><td><input class="form-control form-control-sm" value="${esc(x.name)}" data-uname="${x.id}" style="width:6.5rem"></td><td><input class="form-control form-control-sm" value="${esc(x.type)}" data-utype="${x.id}" style="width:8.5rem"></td><td><input class="form-control form-control-sm" type="number" min="0" value="${x.rent}" data-rent="${x.id}" style="width:7rem"></td><td>${x.vacant ? "Vacant" : "Occupied"}</td>
          <td class="text-nowrap"><button type="button" class="btn btn-sm btn-sage" data-u-save="${x.id}">Save</button> ${x.vacant ? `<button type="button" class="btn btn-sm btn-outline-earth text-danger" data-u-del="${x.id}">Delete</button>` : ""}</td></tr>`).join("");
        const m = modal("aptModal", `Units · ${esc(p.name)}`, `<div class="table-responsive"><table class="table table-sm align-middle"><thead><tr><th>Unit name</th><th>Type</th><th>Rent (KES)</th><th></th><th></th></tr></thead><tbody>${rows}</tbody></table></div>
          <div class="form-check mb-2"><input class="form-check-input" type="checkbox" id="applyUnpaid"><label class="form-check-label small" for="applyUnpaid">When I save a rent, also use it for that unit's unpaid rent charges</label></div><p class="small text-muted">Otherwise a new rent applies to rent charges you create from now on.</p><hr><h6>Add more units</h6>
          <form id="addUnitsForm" class="row g-2"><div class="col-5"><input class="form-control" name="type" placeholder="Type, e.g. 1 Bedroom" required></div><div class="col-3"><input class="form-control" type="number" name="count" min="1" placeholder="How many" required></div>
          <div class="col-4"><input class="form-control" type="number" name="price" min="0" placeholder="Rent" required></div><div class="col-12"><input class="form-control" name="names" placeholder="Unit names, comma separated (optional), e.g. B1, B2, B3"></div><div class="col-12"><button class="btn btn-sage w-100" type="submit">Add units</button></div></form><p id="unitsMsg" class="small mt-2 mb-0"></p>`);
        new bootstrap.Modal(m).show();
        onSubmit($("#addUnitsForm"), async (v) => { await api(`/properties/${id}/units/`, { method: "POST", body: v }); location.reload(); });
      }
    });
    document.addEventListener("click", async (e) => {
      const sv = e.target.closest("[data-u-save]"), dl = e.target.closest("[data-u-del]"); if (!(sv || dl)) return;
      try {
        if (sv) { await api(`/units/${sv.dataset.uSave}/`, { method: "PATCH", body: { rent: $(`[data-rent="${sv.dataset.uSave}"]`).value, name: $(`[data-uname="${sv.dataset.uSave}"]`).value, house_type: $(`[data-utype="${sv.dataset.uSave}"]`).value, apply_unpaid: !!$("#applyUnpaid")?.checked } }); sv.textContent = "Saved ✓"; }
        else if (confirm("Delete this unit?")) { await api(`/units/${dl.dataset.uDel}/`, { method: "DELETE" }); location.reload(); }
      } catch (x) { const m = $("#unitsMsg"); m.textContent = x.message; m.className = "small mt-2 mb-0 text-danger"; }
    });
  }

  // ----- tenants: edit details / change unit, move out
  if (page === "tenantslist") {
    document.addEventListener("click", async (e) => {
      const ed = e.target.closest("[data-t-edit]"), out = e.target.closest("[data-t-out]"); if (!(ed || out)) return;
      const id = +(ed || out).dataset[ed ? "tEdit" : "tOut"];
      if (out) {
        if (!confirm("Move this tenant out? Their account is switched off and the unit becomes vacant. Their payment history is kept.")) return;
        try { const r = await api(`/tenants/${id}/move-out/`, { method: "POST" }); flash(esc(r.detail)); setTimeout(() => location.reload(), 1500); } catch (x) { flash(esc(x.message), false); }
        return;
      }
      const [td, props] = await Promise.all([api("/tenants/"), api("/properties/")]);
      const t = td.tenants.find((x) => x.id === id); if (!t) return;
      const units = props.flatMap((q) => q.unit_list.filter((u) => u.vacant).map((u) => ({ ...u, prop: q.name })));
      $("#tenantEditModal")?.remove();
      const m = modal("tenantEditModal", "Edit tenant", `<form id="tenantEditForm"><div class="mb-3"><label class="form-label">Full name</label><input class="form-control" name="name" value="${esc(t.name)}" required></div>
        <div class="mb-3"><label class="form-label">Mobile</label><input class="form-control" name="phone" value="${esc(t.phone)}"></div>
        <div class="mb-3"><label class="form-label">Unit</label><select class="form-select" name="unit"><option value="">Keep ${esc(t.unit || "current unit")} (${esc(t.property)})</option>${units.map((u) => `<option value="${u.id}">${esc(u.prop)} · ${esc(u.name)} (${esc(u.type)}) · ${money(u.rent)}</option>`).join("")}</select></div>
        <button class="btn btn-sage w-100" type="submit">Save changes</button></form>`);
      new bootstrap.Modal(m).show();
      onSubmit($("#tenantEditForm"), async (v) => { await api(`/tenants/${id}/`, { method: "PATCH", body: v }); location.reload(); });
    });
  }

  // ----- requests: extension + relocation cards for landlords and managers (approve / deny)
  const REQ_BADGE = { pending: ["badge-pending", "Needs your decision"], approved: ["badge-approved", "Approved"], denied: ["badge-denied", "Denied"] };
  const MOVE = { "another-unit": "Another unit here", "another-property": "Another property", "moving-out": "Moving out" };
  const decideBtns = (kind, x) => (x.status === "pending" ? `<div class="d-flex gap-2"><button class="btn btn-outline-clay btn-sm" data-kind="${kind}" data-decide="denied" data-id="${x.id}">Deny</button><button class="btn btn-sage btn-sm" data-kind="${kind}" data-decide="approved" data-id="${x.id}">Approve</button></div>` : "");
  const reqHead = (x, sub) => `<div class="ext-head"><div class="ext-who"><span class="unit-badge unit-pill">${esc(x.unit)}</span><div class="tenant-name"><b>${esc(x.tenant)}</b><span>${esc(x.property)} · ${sub}</span></div></div><span class="status-badge ${REQ_BADGE[x.status][0]}">${REQ_BADGE[x.status][1]}</span></div>`;
  const extCard = (x) => `<article class="card-ext ${x.status === "pending" ? "pending-highlight" : ""}" data-status="${x.status}">${reqHead(x, "Rent extension")}
    <div class="ext-facts"><div class="fact-cell"><small>Monthly Rent</small><b>${money(x.rent)}</b></div><div class="fact-cell"><small>Standard Due Date</small><b>${fmt(x.due, true)}</b></div>
    <div class="fact-cell"><small>Requested Date</small><b class="highlight-date">${fmt(x.new_due, true)} (+${x.extra_days} days)</b></div><div class="fact-cell"><small>Payment Plan</small><b>${x.plan === "split" ? "Split payment" : "Full on new date"}</b></div></div>
    <div class="ext-note"><i class="bi bi-chat-left-quote"></i><b>Reason:</b> ${esc(x.reason || "—")}${x.notes ? `<div class="mt-1 ps-3 text-secondary">“${esc(x.notes)}”</div>` : ""}</div>
    <div class="tenant-history"><i class="bi bi-shield-check"></i><span class="fw-semibold">Tenant history:</span><span class="tag-history">${x.overdue_count} overdue rent${x.overdue_count === 1 ? "" : "s"}</span><span class="tag-history">${x.prior} prior extension${x.prior === 1 ? "" : "s"}</span></div>
    <div class="ext-actions"><span class="small text-muted">Submitted ${fmt(x.created, true)} · Ref: ${esc(x.ref)}</span>${decideBtns("extensions", x)}</div></article>`;
  const relCard = (x) => `<article class="card-ext ${x.status === "pending" ? "pending-highlight" : ""}" data-status="${x.status}">${reqHead(x, "Relocation request")}
    <div class="ext-facts"><div class="fact-cell"><small>Type of move</small><b>${esc(MOVE[x.move_type] || x.move_type)}</b></div><div class="fact-cell"><small>Wants to move on</small><b class="highlight-date">${fmt(x.move_date, true)}</b></div>
    <div class="fact-cell"><small>Preferred unit</small><b>${esc(x.new_unit || "No preference")}</b></div></div>
    <div class="ext-note"><i class="bi bi-chat-left-quote"></i><b>Notes:</b> ${esc(x.notes || "—")}</div>
    <div class="ext-actions"><span class="small text-muted">Submitted ${fmt(x.created, true)} · Ref: ${esc(x.ref)}</span>${decideBtns("relocations", x)}</div></article>`;
  document.addEventListener("click", async (e) => {
    const b = e.target.closest("[data-kind][data-decide]"); if (!b) return;
    b.disabled = true;
    try { const r = await api(`/${b.dataset.kind}/${b.dataset.id}/`, { method: "PATCH", body: { status: b.dataset.decide } }); flash(esc(r.detail || "Updated.")); setTimeout(() => location.reload(), 1600); }
    catch (x) { flash(esc(x.message), false); b.disabled = false; }
  });
  wrap("extensionrequests", async () => {
    const list = await api("/relocations/"), anchor = $$("article.card-ext").pop() || $(".toolbar");
    anchor.insertAdjacentHTML("afterend", `<h2 class="section-heading mt-5 mb-3">Relocation requests</h2>${list.map(relCard).join("") || '<p class="text-muted">No relocation requests.</p>'}`);
  });
  wrap("pmrequests", async () => {
    const [ext, rel] = await Promise.all([api("/extensions/"), api("/relocations/")]);
    $(".ticket-list").insertAdjacentHTML("afterend", `<h2 class="section-heading mt-5 mb-3">Extension requests</h2>${ext.map(extCard).join("") || '<p class="text-muted">No extension requests.</p>'}
      <h2 class="section-heading mt-5 mb-3">Relocation requests</h2>${rel.map(relCard).join("") || '<p class="text-muted">No relocation requests.</p>'}`);
  });

  // ----- relocation (tenant): pick the vacant unit they would like
  wrap("relocation", async () => {
    const props = await api("/properties/"), vac = props.flatMap((q) => q.unit_list.filter((u) => u.vacant).map((u) => ({ ...u, prop: q.name })));
    const form = $(".form-panel form"), first = $("fieldset.step", form); if (!first) return;
    first.insertAdjacentHTML("afterend", `<div class="step" id="unitPick"><label class="step-label" for="newUnit">Which vacant unit would you like? <span class="opt">Optional</span></label>
      <select class="form-select" id="newUnit" name="new_unit"><option value="">No preference</option>${vac.map((u) => `<option value="${u.id}">${esc(u.name)} (${esc(u.type)}) · ${money(u.rent)}</option>`).join("")}</select></div>`);
    const toggle = () => { $("#unitPick").hidden = ($('input[name="move_type"]:checked') || {}).value !== "another-unit"; };
    $$('input[name="move_type"]', form).forEach((r) => r.addEventListener("change", toggle)); toggle();
  });

  // ----- record a cash / bank payment (manager page has the form already; landlords get a button)
  async function wireRecord(modalEl) {
    const form = $("form", modalEl); if (!form) return;
    const ts = (await api("/tenants/")).tenants;
    const sel = $("#tenantSelect", form); sel.name = "tenant";
    sel.innerHTML = '<option value="" selected disabled>Select a tenant</option>' + ts.map((t) => `<option value="${t.id}">${esc(t.name)} · ${esc(t.unit)} · ${esc(t.property)}</option>`).join("");
    $("#amount", form).name = "amount"; $("#method", form).name = "method";
    const d = $("#receivedDate", form); d.name = "date"; d.value = new Date().toISOString().slice(0, 10);
    onSubmit(form, async (v, f) => { await api("/payments/record/", { method: "POST", body: v }); closeModal(modalEl); flash("Payment recorded. The tenant's balance and receipts are updated."); setTimeout(() => location.reload(), 1500); });
  }
  wrap("pmpaymentreport", async () => { await wireRecord($("#recordModal")); });
  wrap("paymentreport", async () => {
    const m = modal("recordModal", "Record a payment", `<form><div class="mb-3"><label class="form-label">Tenant</label><select class="form-select" id="tenantSelect" required></select></div>
      <div class="row g-2 mb-3"><div class="col-6"><label class="form-label">Amount (KES)</label><input class="form-control" id="amount" type="number" min="1" required></div>
      <div class="col-6"><label class="form-label">Method</label><select class="form-select" id="method"><option>Cash</option><option>Bank transfer</option><option>M-pesa</option><option>Card</option></select></div></div>
      <div class="mb-3"><label class="form-label">Date received</label><input class="form-control" id="receivedDate" type="date" required></div><button class="btn btn-sage w-100" type="submit">Save payment</button></form>`);
    $("main .container").insertAdjacentHTML("afterbegin", '<div class="d-flex justify-content-end mb-3"><button class="btn btn-sage" id="openRecord" type="button"><i class="bi bi-plus-lg"></i> Record payment</button></div>');
    $("#openRecord").addEventListener("click", () => new bootstrap.Modal(m).show());
    await wireRecord(m);
  });

  // ----- receipts as PDF, statement
  document.addEventListener("click", (e) => { const b = e.target.closest("[data-receipt]"); if (b) printReceipt(b.dataset.receipt); });
  wrap("tenantreceipts", async () => {
    RC = await api("/tenant/receipts/");
    $$("details.receipt").forEach((d, i) => { const p = RC.payments[i]; if (p) $(".r-actions", d)?.insertAdjacentHTML("beforeend", `<button type="button" class="btn btn-outline-earth btn-sm ms-2" data-receipt="${p.id}"><i class="bi bi-file-earmark-pdf"></i> Download PDF</button>`); });
  });
  H.tenantstatement = async () => {
    const s = await api("/tenant/statement/");
    $("#stmtWho").textContent = `${s.tenant} · ${s.unit ? "Unit " + s.unit + ", " + s.property : "no unit assigned"} · Account ${s.ref}`;
    $("#stmtRows").innerHTML = s.entries.map((x) => `<tr><td>${fmt(x.date, true)}</td><td>${esc(x.desc)}</td><td class="text-end">${x.debit ? money(x.debit) : ""}</td><td class="text-end">${x.credit ? money(x.credit) : ""}</td><td class="text-end fw-semibold">${money(x.balance)}</td></tr>`).join("") || '<tr><td colspan="5" class="text-muted">No activity yet.</td></tr>';
    $("#stmtBalance").textContent = s.balance > 0 ? `Balance due: ${money(s.balance)}` : s.balance < 0 ? `Credit: ${money(-s.balance)}` : "Fully paid";
    $("#stmtPrint").addEventListener("click", () => window.print());
  };

  // ----- messages and alerts
  H.messages = async () => {
    const list = $("#contactList"); let cur = null;
    const draw = async () => {
      const cs = await api("/messages/");
      list.innerHTML = cs.map((c) => `<button type="button" class="inbox-contact${cur === c.id ? " active" : ""}" data-c="${c.id}"><span class="avatar-sm">${initials(c.name)}</span><span class="grow"><b>${esc(c.name)}</b><small>${esc(c.role)}${c.last ? " · " + esc(c.last) : ""}</small></span>${c.unread ? `<span class="badge bg-danger rounded-pill">${c.unread}</span>` : ""}</button>`).join("")
        || '<p class="text-muted p-3">There is no one to message yet. People appear here once they are connected to your properties.</p>';
      return cs;
    };
    const open = async (id, name) => {
      cur = id; $("#threadTitle").textContent = name; $("#msgForm").hidden = false;
      const ms = await api(`/messages/?with=${id}`), box = $("#thread");
      box.innerHTML = ms.map((m) => `<div class="bubble ${m.mine ? "mine" : "theirs"}">${esc(m.body)}<small>${fmt(m.created, true)} ${new Date(m.created).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</small></div>`).join("") || '<p class="text-muted">No messages yet. Say hello!</p>';
      box.scrollTop = box.scrollHeight; draw(); refreshBadges();
    };
    list.addEventListener("click", (e) => { const b = e.target.closest("[data-c]"); if (b) open(+b.dataset.c, $("b", b).textContent); });
    onSubmit($("#msgForm"), async (v, f) => { await api("/messages/", { method: "POST", body: { to: cur, body: v.body } }); f.reset(); await open(cur, $("#threadTitle").textContent); });
    const cs = await draw(), want = new URLSearchParams(location.search).get("to"), c = want && cs.find((x) => x.id == want);
    if (c) open(c.id, c.name);
  };
  H.notifications = async () => {
    const d = await api("/notifications/");
    $("#notifList").innerHTML = d.items.map((n) => `<a class="notif${n.read ? "" : " unread"}" href="${esc(n.link || "#")}" data-n="${n.id}"><b>${esc(n.title)}</b>${n.body ? `<span>${esc(n.body)}</span>` : ""}<small>${fmt(n.created, true)} ${new Date(n.created).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</small></a>`).join("") || '<p class="text-muted p-3">Nothing yet. You will see updates about requests, payments and messages here.</p>';
    $("#markAll").addEventListener("click", async () => { await api("/notifications/read/", { method: "POST", body: {} }); location.reload(); });
    $("#notifList").addEventListener("click", (e) => { const a = e.target.closest("[data-n]"); if (a) api("/notifications/read/", { method: "POST", body: { id: a.dataset.n } }); });
  };

  // ----- admin: email status + test button
  wrap("adminhomepage", async () => {
    const e = await api("/admin/email/");
    $("#landlordsSection").insertAdjacentHTML("beforebegin", `<section class="my-5" id="emailPanel"><p class="form-kicker mb-1">System</p><h2 class="form-title">Email sending</h2>
      <p class="mb-2" id="emailState"></p><button class="btn btn-sage btn-sm" id="emailTest" type="button"><i class="bi bi-envelope-check me-1"></i>Send me a test email</button><p class="small mt-3 mb-0" id="emailResult" role="status"></p></section>`);
    const show = (d) => {
      $("#emailState").innerHTML = d.configured ? `<span class="status-badge badge-active">Set up</span> Sending from <b>${esc(d.user)}</b> through ${esc(d.host)}:${esc(d.port)}. Links in emails open <b>${esc(d.frontend_url)}</b>.`
        : '<span class="status-badge badge-pending">Not set up</span> Emails are not being sent. Add <code>EMAIL_HOST_USER</code> and <code>EMAIL_HOST_PASSWORD</code> to <code>backend/.env</code> and restart the server. Until then, login details are shown on screen.';
    };
    show(e);
    $("#emailTest").addEventListener("click", async (ev) => {
      const b = ev.currentTarget, out = $("#emailResult"); b.disabled = true; out.className = "small mt-3 mb-0"; out.textContent = "Sending…";
      try { const d = await api("/admin/email/", { method: "POST" }); show(d); out.className = "small mt-3 mb-0 " + (d.ok ? "text-success" : "text-danger"); out.textContent = d.ok ? `Test email sent to ${d.sent_to}. Check the inbox and spam folder.` : `Not sent: ${d.reason}`; }
      catch (x) { out.className = "small mt-3 mb-0 text-danger"; out.textContent = x.message; } finally { b.disabled = false; }
    });
  });

  // ----- admin: audit log
  wrap("adminhomepage", async () => {
    const log = await api("/admin/audit/");
    $("#landlordsSection").insertAdjacentHTML("afterend", `<section class="my-5"><p class="form-kicker mb-1">Activity</p><h2 class="form-title">Audit log</h2><div class="table-responsive"><table class="table"><thead><tr><th>When</th><th>Who</th><th>Action</th><th>Details</th></tr></thead><tbody>
      ${log.map((a) => `<tr><td>${fmt(a.when, true)} ${new Date(a.when).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</td><td>${esc(a.who)}</td><td>${esc(a.action)}</td><td>${esc(a.target)}</td></tr>`).join("") || '<tr><td colspan="4" class="text-muted">Nothing recorded yet.</td></tr>'}</tbody></table></div></section>`);
  });

  // ================================================== Pay rent (tenant), Till setup, charges, manager requests and termination
  const prewrap = (name, fn) => { const orig = H[name]; H[name] = async () => { fn(); if (orig) await orig(); }; };
  const chargeLink = (r) => (user() && user().role === "landlord" && page === "paymentreport"
    ? `<a href="#" class="small d-block mt-1" data-charge-edit="${r.charge_id || ""}" data-tenant="${r.tenant_id}" data-amount="${r.amount}" data-due="${esc(r.due)}" data-name="${esc(r.tenant)} (${esc(r.unit)})">${r.charge_id ? "Edit rent" : "Create charge"}</a>` : "");
  const reqControl = (p) => (p.status !== "open" ? "" : p.my_request === "pending" ? ' <span class="small text-muted ms-2">Request sent, waiting for the landlord.</span>'
    : p.my_request === "declined" ? ' <span class="small text-muted ms-2">Your last request was declined.</span>'
    : ` <button type="button" class="btn btn-sage btn-sm ms-2" data-req-prop="${p.id}">Request to manage</button>`);

  // ----- tenant: enter your phone number, get a prompt, approve it with your PIN
  function openPayRent(t) {
    $("#payRentModal")?.remove();
    const m = modal("payRentModal", "Pay rent with M-Pesa", `<div id="payStep1"><p class="small text-muted">Enter the M-Pesa number that should get the payment prompt, then approve it on that phone with your PIN.${t.pay_mode === "test" ? " <b>Test mode: no real money is charged.</b>" : ""}</p>
      <form id="payRentForm"><div class="mb-3"><label class="form-label" for="payPhone">Your M-Pesa phone number</label><input class="form-control form-control-lg" id="payPhone" name="phone" inputmode="tel" placeholder="07XX XXX XXX" autocomplete="off" required></div>
      <div class="mb-3"><label class="form-label" for="payAmount">Amount (KES)</label><input class="form-control" id="payAmount" name="amount" type="number" min="1" max="150000" value="${Math.round(t.owed) || ""}" required>
      <div class="form-text">${t.owed > 0 ? "Total rent due: " + money(t.owed) : "No rent is due right now. You can still pay in advance."}</div></div>
      <button class="btn btn-sage w-100" type="submit">Send prompt to my phone</button></form></div><div id="payStep2" hidden></div>`);
    new bootstrap.Modal(m).show();
    onSubmit($("#payRentForm"), async (v) => {
      const r = await api("/rent/pay/", { method: "POST", body: { phone: v.phone, amount: v.amount } });
      $("#payStep1").hidden = true; const s2 = $("#payStep2"); s2.hidden = false;
      const done = (html, ok) => { s2.innerHTML = `<div class="text-center py-3"><div style="font-size:2.4rem">${ok ? "✅" : "⚠️"}</div><p class="mb-3">${html}</p><button type="button" class="btn btn-sage" onclick="location.reload()">Close</button></div>`; };
      if (r.mode === "test") {
        s2.innerHTML = `<div class="text-center"><div style="font-size:2.4rem">📱</div><p class="mb-1"><b>Prompt sent to ${esc(r.phone)}</b></p><p class="small text-muted">Test mode: this box stands in for the prompt on your phone.</p>
          <div class="border rounded-3 p-3 mb-2 text-start" style="background:#f6f4ee"><p class="mb-2">Pay <b>${money(r.amount)}</b> to <b>${esc(r.payee)}</b>?</p>
          <input id="payPin" type="password" inputmode="numeric" maxlength="4" class="form-control text-center mb-2" placeholder="Enter any 4-digit PIN">
          <div class="d-flex gap-2"><button type="button" class="btn btn-sage flex-grow-1" id="payOk">Send</button><button type="button" class="btn btn-outline-earth" id="payNo">Cancel</button></div></div><p id="payMsg" class="small text-danger mb-0"></p></div>`;
        $("#payOk").addEventListener("click", async () => {
          if (!/^\d{4}$/.test($("#payPin").value)) { $("#payMsg").textContent = "Enter a 4-digit PIN."; return; }
          const c = await api(`/rent/pay/${r.id}/confirm/`, { method: "POST", body: { approve: true } });
          done(`Payment received. M-Pesa receipt <b>${esc(c.receipt)}</b>.`, true);
        });
        $("#payNo").addEventListener("click", async () => { await api(`/rent/pay/${r.id}/confirm/`, { method: "POST", body: { approve: false } }); done("You cancelled the payment. Nothing was charged.", false); });
        return;
      }
      s2.innerHTML = `<div class="text-center py-3"><div style="font-size:2.4rem">📱</div><p><b>Check your phone</b></p><p class="small text-muted">An M-Pesa prompt for ${money(r.amount)} was sent to the phone ${esc(r.phone)}. It appears on that phone, not on this screen. Enter your M-Pesa PIN there to approve it.</p>${r.sandbox ? '<p class="small text-danger">Safaricom\'s sandbox does not send prompts to real phones. Switch to production to receive one.</p>' : ""}<p class="small mb-0">Waiting for confirmation…</p></div>`;
      for (let i = 0; i < 30; i++) {
        await new Promise((ok) => setTimeout(ok, 4000));
        const q = await api(`/rent/pay/${r.id}/`);
        if (q.status === "paid") return done(`Payment received. M-Pesa receipt <b>${esc(q.receipt)}</b>.`, true);
        if (q.status === "failed") return done(esc(q.failure || "The payment was not completed."), false);
      }
      done("Still waiting for confirmation. Your payment will appear in your receipts once Safaricom confirms it.", true);
    });
  }
  wrap("tenantpaypage", async () => {
    const h = await api("/tenant/home/");
    const lab = $("#payPaybill")?.previousElementSibling; if (lab) lab.textContent = "M-Pesa Till number";
    const ref = $("#payRef")?.closest("div"); if (ref) ref.hidden = true;
    $(".latest").insertAdjacentHTML("afterend", '<div class="my-3 d-grid"><button type="button" class="btn btn-sage btn-lg" id="payRentBtn"><i class="bi bi-phone"></i> Pay rent with M-Pesa</button></div>');
    $("#payRentBtn").addEventListener("click", () => openPayRent(h));
  });

  // ----- landlord: Till number setup (replaces the PayBill wording)
  wrap("collections", async () => {
    const form = $("#collectionSettingsForm"); if (!form) return;
    const s = await api("/payment-settings/");
    const lab = $("label[for=shortCode]"); if (lab) lab.textContent = "Your Till number (Buy Goods and Services)";
    form.shortCode.pattern = "[0-9]{5,7}"; form.shortCode.placeholder = "e.g. 5123456";
    const head = $(".collection-panel-head h2"); if (head) head.textContent = "M-Pesa Till";
    const sub = $(".page-sub"); if (sub) sub.textContent = "Set the Till number tenants pay rent to, and the bank details they should use. Tenants can also press Pay rent to get a prompt on their phone.";
    form.insertAdjacentHTML("beforebegin", `<div class="alert ${s.payMode === "test" ? "alert-warning" : "alert-success"} py-2 small">${s.payMode === "test" ? "<b>Test mode is on.</b> Pay rent shows a simulated prompt and no real money moves. Switch to live mode (RENT_PAY_MODE=live) when you are ready." : "<b>Live mode.</b> Pay rent sends a real M-Pesa prompt to the tenant's phone."}</div>`);
    form.insertAdjacentHTML("beforebegin", `<div class="mb-3 small"><b>To send real prompts to tenants' phones:</b><ul class="list-unstyled mb-0 mt-1">${(s.liveChecks || []).map((c) => `<li>${c.ok ? "✅" : "⬜"} ${esc(c.text)}</li>`).join("")}</ul></div>`);
    form.shortCode.insertAdjacentHTML("afterend", `<details class="mt-3"><summary class="small fw-semibold">Phone prompts for tenants (optional): your Daraja keys</summary>
      <p class="small text-muted mt-2">Needed only for real prompts. Get them from your Daraja app after Safaricom approves you to go live. Leave blank to keep what is saved.</p>
      <input class="form-control mb-2" name="storeNumber" value="${esc(s.storeNumber || "")}" placeholder="Store / Head Office number (if your Till has one)" inputmode="numeric"><input class="form-control mb-2" name="consumerKey" placeholder="Consumer Key" autocomplete="off"><input class="form-control mb-2" name="consumerSecret" type="password" placeholder="Consumer Secret" autocomplete="new-password">
      <input class="form-control mb-1" name="passkey" type="password" placeholder="Passkey" autocomplete="new-password"><p class="small mb-0 ${s.hasKeys ? "text-success" : "text-muted"}">${s.hasKeys ? "Keys saved." : "No keys saved yet."}</p></details>`);
  });

  // ----- both report pages: manager gets a month and year picker too
  prewrap("pmpaymentreport", () => {
    const chip = $(".month-chip"); if (!chip || $("#reportMonth")) return;
    const now = new Date(), y = now.getFullYear();
    chip.insertAdjacentHTML("afterend", `<span class="d-inline-flex gap-2"><select class="form-select form-select-sm" id="reportMonth" aria-label="Month">${MONTHS.map((m, i) => `<option value="${i + 1}"${i === now.getMonth() ? " selected" : ""}>${m}</option>`).join("")}</select>
      <select class="form-select form-select-sm" id="reportYear" aria-label="Year">${[y - 3, y - 2, y - 1, y, y + 1].map((v) => `<option${v === y ? " selected" : ""}>${v}</option>`).join("")}</select></span>`);
    chip.style.display = "none";
  });

  // ----- landlord: edit a rent charge, or create one for a tenant who has none this month
  if (page === "paymentreport") {
    document.addEventListener("click", (e) => {
      const b = e.target.closest("[data-charge-edit]"); if (!b) return; e.preventDefault();
      const cid = b.dataset.chargeEdit, creating = !cid, mSel = $("#reportMonth"), ySel = $("#reportYear");
      const month = $$("option", mSel).findIndex((o) => o.value === mSel.value) + 1, year = +ySel.value;
      const back = () => { sessionStorage.setItem("reportPeriod", JSON.stringify({ month, year })); location.reload(); };
      $("#chargeModal")?.remove();
      const m = modal("chargeModal", `${creating ? "Create rent charge" : "Edit rent charge"}: ${esc(b.dataset.name)}`, `<form id="chargeForm"><p class="small text-muted">${MONTHS[month - 1]} ${year}. The tenant is told about the change.</p>
        <div class="mb-3"><label class="form-label">Rent amount (KES)</label><input class="form-control" type="number" name="amount" min="0" value="${esc(b.dataset.amount)}" required></div>
        <div class="mb-3"><label class="form-label">Due date</label><input class="form-control" type="date" name="due_date" value="${esc(b.dataset.due || `${year}-${String(month).padStart(2, "0")}-05`)}" required></div>
        <button class="btn btn-sage w-100" type="submit">Save</button>${creating ? "" : '<button type="button" class="btn btn-outline-earth w-100 mt-2 text-danger" id="chargeDelete">Delete this charge</button>'}</form>`);
      new bootstrap.Modal(m).show();
      onSubmit($("#chargeForm"), async (v) => {
        if (creating) await api("/charges/create/", { method: "POST", body: { tenant: b.dataset.tenant, month, year, amount: v.amount, due_date: v.due_date } });
        else await api(`/charges/${cid}/`, { method: "PATCH", body: { amount: v.amount, due_date: v.due_date } });
        back();
      });
      $("#chargeDelete")?.addEventListener("click", async () => { if (!confirm("Delete this rent charge?")) return; try { await api(`/charges/${cid}/`, { method: "DELETE" }); back(); } catch (x) { notice($("#chargeForm"), x.message, false); } });
    });
  }

  // ----- landlord: manager requests, add a listed manager, terminate a manager
  const requestCard = (r) => `<article class="card-manager highlight"><div class="mgr-head"><div class="mgr-who"><span class="mgr-avatar">${initials(r.manager)}</span><div class="mgr-title"><b>${esc(r.manager)}</b><span>${esc(r.headline || "Property manager")} · ${r.experience} yrs</span></div></div><span class="status-badge badge-pending">Wants to manage ${esc(r.property)}</span></div>
    <div class="mgr-grid"><div class="grid-cell"><small>Contact</small><b>${esc(r.phone || "—")}</b><span class="small text-muted">${esc(r.email)}</span></div><div class="grid-cell"><small>Service areas</small><b>${esc(r.areas || "—")}</b></div>
    <div class="grid-cell"><small>Skills</small><div class="prop-tags">${(r.skills || []).map((x) => `<span class="prop-tag">${esc(x)}</span>`).join("")}</div></div></div>
    ${r.message ? `<div class="mgr-activity"><i class="bi bi-chat-quote"></i> ${esc(r.message)}</div>` : ""}
    <div class="mgr-actions"><span class="small text-muted">Asked ${fmt(r.created, true)}</span><div class="d-flex gap-2"><button class="btn btn-outline-earth btn-sm" data-mreq="${r.id}" data-act="declined">Decline</button><button class="btn btn-sage btn-sm" data-mreq="${r.id}" data-act="approved">Approve</button></div></div></article>`;
  wrap("propertymanagerlist", async () => {
    const list = await api("/manager-requests/"), sec = $("#managerDirectory")?.closest("section"); if (!sec) return;
    sec.insertAdjacentHTML("beforebegin", `<section class="mt-5"><h2 class="section-heading mb-1">Managers asking to manage your apartments</h2><p class="page-sub">These managers saw an apartment of yours with no manager and asked to take it on.</p><div class="manager-list">${list.map(requestCard).join("") || '<p class="text-muted">No requests right now.</p>'}</div></section>`);
  });
  if (page === "propertymanagerlist") {
    document.addEventListener("click", async (e) => {
      const tm = e.target.closest("[data-terminate]"), as = e.target.closest("[data-assign]"), rq = e.target.closest("[data-mreq]");
      if (rq) {
        rq.disabled = true;
        try { const r = await api(`/manager-requests/${rq.dataset.mreq}/`, { method: "PATCH", body: { status: rq.dataset.act } }); flash(esc(r.detail)); setTimeout(() => location.reload(), 1500); } catch (x) { flash(esc(x.message), false); rq.disabled = false; }
      }
      if (tm) {
        const props = JSON.parse(tm.dataset.props || "[]"); $("#termModal")?.remove();
        const m = modal("termModal", `Terminate ${esc(tm.dataset.name)}`, `<form id="termForm"><p class="small text-muted">They lose access to the properties you choose, and are told straight away.</p>
          ${props.map((p) => `<div class="form-check"><input class="form-check-input" type="checkbox" value="${p.id}" id="tp${p.id}" checked><label class="form-check-label" for="tp${p.id}">${esc(p.name)}</label></div>`).join("")}
          <div class="my-3"><label class="form-label">Reason <span class="text-muted">(optional, they will see it)</span></label><textarea class="form-control" name="reason" rows="2" maxlength="300"></textarea></div>
          <button class="btn btn-sage w-100" type="submit" style="background:#8f3b2e;border-color:#8f3b2e">Terminate management</button></form>`);
        new bootstrap.Modal(m).show();
        onSubmit($("#termForm"), async (v) => {
          const ids = $$('#termForm input[type=checkbox]:checked').map((i) => +i.value);
          const r = await api(`/managers/${tm.dataset.terminate}/terminate/`, { method: "POST", body: { properties: ids, reason: v.reason } });
          closeModal(m); flash(esc(r.detail)); setTimeout(() => location.reload(), 1500);
        });
      }
      if (as) {
        const props = await api("/properties/"); $("#assignModal")?.remove();
        const m = modal("assignModal", `Add ${esc(as.dataset.name)} to a property`, `<form id="assignForm"><div class="mb-3"><label class="form-label">Property</label><select class="form-select" name="property" required><option value="">Choose a property…</option>${props.map((p) => `<option value="${p.id}">${esc(p.name)}</option>`).join("")}</select></div><p class="small text-muted">They are told straight away and can start managing it.</p><button class="btn btn-sage w-100" type="submit">Add manager</button></form>`);
        new bootstrap.Modal(m).show();
        onSubmit($("#assignForm"), async (v) => { const r = await api("/managers/assign/", { method: "POST", body: { manager: as.dataset.assign, property: v.property } }); closeModal(m); flash(esc(r.detail)); setTimeout(() => location.reload(), 1500); });
      }
    });
  }

  // ----- manager: ask to manage an apartment that has no manager
  if (page === "findapartments") {
    document.addEventListener("click", async (e) => {
      const b = e.target.closest("[data-req-prop]"); if (!b) return;
      const msg = prompt("Add a short message for the landlord (optional):", ""); if (msg === null) return;
      b.disabled = true;
      try { await api("/manager-requests/", { method: "POST", body: { property: b.dataset.reqProp, message: msg } }); flash("Request sent. The landlord has been told and will review your profile."); setTimeout(() => location.reload(), 1500); }
      catch (x) { flash(esc(x.message), false); b.disabled = false; }
    });
  }

  ["landlordhomepage", "propertymanager"].forEach((name) => {            // dashboards pick up new payments by themselves
    const base = H[name];
    H[name] = async () => { await base(); setInterval(() => { if (!document.hidden) base().catch(() => {}); }, 15000); };
  });

  // ================================================== boot
  document.addEventListener("DOMContentLoaded", async () => {
    const roles = ACCESS[page], u = user();
    if (roles) {
      if (!localStorage.getItem("token") || !u) { location.href = "authpage.html"; return; }
      if (u.must_change_password) { location.href = "change-password.html"; return; }
      if (!roles.includes(u.role)) { location.href = HOME[u.role]; return; }
    }
    chrome();
    if (roles && u.role === "landlord" && page !== "subscription") subscriptionBanner();
    if (roles && u.role === "tenant") { try { const h = await api("/tenant/home/"); personalise(h, u); rentBanner(h); } catch (e) { console.error(e); } }
    try { if (H[page]) await H[page](); }
    catch (e) { console.error(e); const m = $("main") || document.body; const n = document.createElement("div"); n.className = "alert alert-danger container mt-3"; n.textContent = e.message; m.prepend(n); } finally { const m = $("main"); if (m && m.hidden) m.hidden = false; }
  });
})();