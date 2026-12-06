"use strict";
/* FoundrFlow frontend: vanilla JS, hash routing, no build step. All dynamic text is escaped via esc(). */
const $ = (s, el = document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const I = {
  home: '<path d="M3 11l9-8 9 8M5 10v10h5v-6h4v6h5V10"/>',
  user: '<circle cx="12" cy="8" r="4"/><path d="M4 21c1-4 4-6 8-6s7 2 8 6"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/>',
  mail: '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M4 7l8 6 8-6"/>',
  board: '<rect x="3" y="4" width="5" height="16" rx="1.5"/><rect x="10" y="4" width="5" height="10" rx="1.5"/><rect x="17" y="4" width="4" height="13" rx="1.5"/>',
  info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
  check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>', x: '<path d="M6 6l12 12M18 6L6 18"/>',
  up: '<path d="M12 16V4M7 9l5-5 5 5M5 20h14"/>', copy: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 00-2-2H6a2 2 0 00-2 2v8a2 2 0 002 2h2"/>',
  alert: '<circle cx="12" cy="12" r="9"/><path d="M12 7v6M12 16.5v.5"/>', dl: '<path d="M12 4v12M7 11l5 5 5-5M5 20h14"/>', send: '<path d="M4 12l16-8-6 16-3-7z"/>', trash: '<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>',
};
const icon = n => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[n]}</svg>`;
const VIEWS = [["overview", "Home", "home"], ["profile", "My background", "user"], ["discover", "Find people", "search"], ["studio", "Write email", "mail"], ["tracker", "Tracker", "board"]];
const TAB = { overview: "Home", profile: "Profile", discover: "Find", studio: "Email", tracker: "Tracker" };
const STATUS_LABEL = { draft: "Draft", sent: "Sent", replied: "Replied", meeting: "Meeting booked", no_reply: "No reply", archived: "Archived" };
const state = { profile: null, config: {}, people: null, facets: null, outreach: [], stats: null, studio: null, filters: { q: "", sector: "", city: "", min: 0 }, dirty: false };

async function api(url, opts = {}) {
  const o = { ...opts, headers: { ...(opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(opts.headers || {}) } };
  if (o.body && !(o.body instanceof FormData) && typeof o.body !== "string") o.body = JSON.stringify(o.body);
  let r;
  try { r = await fetch(url, o); } catch { throw new Error("Cannot reach the server. Check your connection and try again."); }
  let d = {};
  try { d = await r.json(); } catch { /* non-JSON */ }
  if (!r.ok) throw new Error(d.error || `Request failed (${r.status}).`);
  return d;
}
function toast(msg, kind = "") {
  const life = kind === "err" ? 6000 : 3200;
  const t = document.createElement("div");
  t.className = "toast " + kind; t.setAttribute("role", kind === "err" ? "alert" : "status"); t.style.setProperty("--life", life + "ms");
  t.innerHTML = `${icon(kind === "err" ? "alert" : "check")}<span></span><button type="button" aria-label="Dismiss">${icon("x")}</button>`;
  t.querySelector("span").textContent = msg;
  const close = () => { t.classList.add("out"); setTimeout(() => t.remove(), 220); };
  t.querySelector("button").onclick = close;
  $("#toasts").append(t);
  while ($("#toasts").children.length > 3) $("#toasts").firstElementChild.remove();
  setTimeout(close, life);
}
async function busy(btn, fn) {
  if (!btn) return fn();
  btn.classList.add("loading"); btn.disabled = true;
  try { return await fn(); } finally { btn.classList.remove("loading"); btn.disabled = false; }
}
const fail = e => toast(e.message || String(e), "err");
const avClass = n => "a" + (1 + [...n].reduce((s, c) => s + c.charCodeAt(0), 0) % 4);
const initials = n => n.split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase();
const fmtDate = s => new Date(s).toLocaleString(undefined, { day: "numeric", month: "short", hour: "numeric", minute: "2-digit" });
const ring = (score, cls = "") => {
  const r = 22, c = 2 * Math.PI * r, v = (c * score / 100).toFixed(1);
  return `<div class="ring ${score >= 60 ? "hot" : ""} ${cls}" role="img" aria-label="Match score ${score} out of 100"><svg viewBox="0 0 54 54"><circle class="track" cx="27" cy="27" r="${r}"/><circle class="arc" cx="27" cy="27" r="${r}" stroke-dasharray="${v} ${c.toFixed(1)}"/></svg><b>${score}</b></div>`;
};
const confChip = c => c === "source-checked" ? '<span class="chip teal"><i class="dot"></i>Source-checked</span>' : '<span class="chip gold"><i class="dot"></i>Needs checking</span>';

/* ---------- shell ---------- */
function renderNav(cur) {
  const nav = VIEWS.map(([id, label, ic]) => {
    const extra = id === "tracker" && state.stats?.total ? `<span class="count">${state.stats.total}</span>` : "";
    return `<a href="#/${id}" ${cur === id ? 'aria-current="page"' : ""}>${icon(ic)}<span>${label}</span>${extra}</a>`;
  }).join("") + `<a href="#/about" ${cur === "about" ? 'aria-current="page"' : ""}>${icon("info")}<span>How it works</span></a>`;
  $("#nav").innerHTML = nav;
  $("#tabbar").innerHTML = VIEWS.map(([id, label, ic]) => `<a href="#/${id}" ${cur === id ? 'aria-current="page"' : ""}>${icon(ic)}<span>${TAB[id]}</span></a>`).join("");
}
function renderMeter() {
  const p = state.profile?.completeness ?? 0;
  $("#meterPct").textContent = p + "%"; $("#meterFill").style.setProperty("width", p + "%");
  $("#meter").setAttribute("aria-valuenow", p);
  $("#meterHint").textContent = p >= 100 ? "Profile complete" : p >= 40 ? "Add more to sharpen matches" : "Add your background";
}
async function refreshCore() {
  const [profile, stats] = await Promise.all([api("/api/profile"), api("/api/stats")]);
  state.profile = profile; state.stats = stats; renderMeter();
}
function parseHash() { const [, v = "overview", arg = ""] = location.hash.split("/"); return [v, arg]; }
function skeleton(view) {
  const rows = n => Array.from({ length: n }, () => '<div class="skel row-s"></div>').join("");
  if (view === "overview") return `<div class="skel-grid" aria-busy="true"><div class="skel hero-s"></div><div class="skel-grid four">${'<div class="skel stat-s"></div>'.repeat(4)}</div></div>`;
  if (view === "tracker") return `<div class="skel-grid" aria-busy="true"><div class="skel h1"></div><div class="skel-grid four">${'<div class="skel hero-s"></div>'.repeat(4)}</div></div>`;
  return `<div class="skel-grid" aria-busy="true"><div class="skel h1"></div><div class="skel line"></div>${rows(view === "profile" || view === "studio" ? 3 : 5)}</div>`;
}
async function route() {
  closeDrawer(); closeModal();
  const [v, arg] = parseHash();
  const view = VIEWS.some(x => x[0] === v) || v === "about" ? v : "overview";
  renderNav(view);
  const main = $("#main");
  main.innerHTML = skeleton(view);
  try {
    await refreshCore();
    renderNav(view);
    await ({ overview: viewOverview, profile: viewProfile, discover: viewDiscover, studio: viewStudio, tracker: viewTracker, about: viewAbout }[view])(main, arg);
    main.firstElementChild?.classList.add("view-enter");
  } catch (e) { main.innerHTML = `<div class="empty"><h3>Something went wrong</h3><p>${esc(e.message)}</p><button class="btn primary" id="retry">Try again</button></div>`; $("#retry").onclick = route; }
  document.title = (view === "overview" ? "" : (VIEWS.find(x => x[0] === view)?.[1] || "How it works") + " – ") + "FoundrFlow";
  if (!state.keepScroll) window.scrollTo(0, 0);
  state.keepScroll = false;
}
window.addEventListener("hashchange", route);

/* ---------- overview ---------- */
async function viewOverview(main) {
  const ready = state.profile.completeness >= 40;
  const data = await api("/api/people");
  const top = data.people.slice(0, 3);
  const s = state.stats;
  const steps = [
    ["profile", "Add your background", "Upload a CV or fill in a few details", state.profile.completeness >= 40],
    ["discover", "Review your matches", "See who you have something in common with", s.total > 0],
    ["studio", "Write and save a first email", "Every sentence is traced to a fact", s.total > 0],
  ];
  const right = ready
    ? `<div class="preview on-deep" aria-label="Your top matches">${top.map(p => `<a class="pv" href="#/discover/${esc(p.id)}">${ring(p.score)}<div class="t"><b>${esc(p.name)}</b><span>${esc(p.role)}, ${esc(p.startup.name)}</span><span>${esc(p.reasons[0].text)}</span></div></a>`).join("")}</div>`
    : `<div class="checklist">${steps.map(([h, t, d, done]) => `<a href="#/${h}" class="${done ? "done" : ""}"><span class="tick">${done ? icon("check") : ""}</span><span><b>${t}</b><small>${d}</small></span></a>`).join("")}</div>`;
  main.innerHTML = `
  <section class="hero">
    <div><h1>Write to founders you actually have something in common with.</h1>
      <p class="lead">FoundrFlow ranks ${data.facets.people} founders across ${data.facets.startups} Indian startups against your background, then drafts a short email that only says things that are true.</p>
      <div class="row"><a class="btn gold" href="#/${ready ? "discover" : "profile"}">${ready ? "See all matches" : "Add your background"}</a><a class="btn ghost" href="#/about">How matching works</a></div></div>
    ${right}
  </section>
  <section class="stats" aria-label="Outreach summary">
    <div class="stat"><b>${s.by_status.draft}</b><span>Drafts waiting</span></div>
    <div class="stat"><b>${s.contacted}</b><span>Emails sent</span></div>
    <div class="stat"><b>${s.replied}</b><span>Replies</span></div>
    <div class="stat"><b>${s.reply_rate === null ? "–" : s.reply_rate + "%"}</b><span>Reply rate</span></div>
  </section>
  <section class="panel"><h2>Honest data, by design</h2><p class="hint">The startup list is a hand-built starting sample. Each record shows whether its facts have been checked against a source, and the app never sends to a real founder.</p>
    <div class="row"><a class="btn" href="/api/export/people.csv">${icon("dl")}Download ranked list (CSV)</a><a class="btn" href="#/about">Read the method</a></div></section>`;
}

/* ---------- profile ---------- */
const PF = [["name", "Full name"], ["email", "Your email", "Test sends go only to this address"], ["location", "City"], ["role", "Role you want", "e.g. Full-stack developer intern"]];
function chipsOf(v) { return (v || "").split(/[,\n;]+/).map(x => x.trim()).filter(Boolean).slice(0, 14).map(x => `<span class="chip indigo">${esc(x)}</span>`).join(""); }
async function viewProfile(main) {
  const p = state.profile; state.dirty = false;
  main.innerHTML = `
  <div class="page-head"><div><h1>Your background</h1><p>Matching and emails use only what you enter here. Upload a CV to fill it in, then check each field.</p></div>
    <button class="btn primary" id="saveProfile" form="pform">Save profile</button></div>
  <div class="grid2">
    <form class="panel stack" id="pform" novalidate>
      <div class="fields">
        ${PF.map(([k, l, h]) => `<label>${l}${h ? `<small>${h}</small>` : ""}<input name="${k}" value="${esc(p[k])}" autocomplete="off"></label>`).join("")}
        <label class="full">Education<small>One per line, e.g. IIT Delhi, B.Tech Computer Science</small><textarea name="education" rows="3">${esc(p.education)}</textarea></label>
        <label class="full">Past companies and internships<small>One per line</small><textarea name="companies" rows="3">${esc(p.companies)}</textarea></label>
        <label class="full">Skills<small>Comma separated</small><input name="skills" value="${esc(p.skills)}"><div class="chips" id="skillChips">${chipsOf(p.skills)}</div></label>
        <label class="full">Interests<small>Comma separated: sectors, problems, topics</small><input name="interests" value="${esc(p.interests)}"><div class="chips" id="intChips">${chipsOf(p.interests)}</div></label>
        <label class="full">Anything else worth knowing<small>Optional</small><textarea name="summary" rows="3">${esc(p.summary)}</textarea></label>
      </div>
      <input type="hidden" name="cv_text" value="${esc(p.cv_text)}">
    </form>
    <div class="stack">
      <div class="panel"><h2>Import from a CV</h2><p class="hint">PDF or TXT, up to 5 MB. Parsed on the server, never sent to a third party.</p>
        <label class="check"><input type="checkbox" id="keepCv" checked><span>Keep a copy of my CV so I can attach it to emails<small>Stored privately in your workspace. Remove it any time.</small></span></label>
        <div id="cvStored" class="mt-s"></div>
        <div class="dropzone mt-s" id="drop"><div>${icon("up")}</div><p>Drop your CV here</p><label class="btn" style="display:inline-flex;cursor:pointer">Choose file<input id="cvfile" type="file" accept=".pdf,.txt,application/pdf,text/plain" hidden></label></div>
        <div id="cvResult" aria-live="polite"></div></div>
      <div class="panel"><h2>Where this data goes</h2><p class="hint">Your profile is saved in this browser's workspace on the server. Nothing is sent to anyone.</p>
        <a class="btn" href="/api/export.json">${icon("dl")}Export my workspace (JSON)</a></div>
    </div>
  </div>`;
  const form = $("#pform");
  const markDirty = () => { state.dirty = true; $("#skillChips").innerHTML = chipsOf(form.skills.value); $("#intChips").innerHTML = chipsOf(form.interests.value); };
  form.addEventListener("input", markDirty);
  form.onsubmit = async e => {
    e.preventDefault();
    const d = Object.fromEntries(new FormData(form));
    try { await busy($("#saveProfile"), async () => { state.profile = await api("/api/profile", { method: "PUT", body: d }); state.dirty = false; renderMeter(); toast("Profile saved"); }); }
    catch (err) { fail(err); }
  };
  const upload = async file => {
    if (!file) return;
    const out = $("#cvResult"); out.innerHTML = '<div class="skel row-s"></div>';
    const fd = new FormData(); fd.append("file", file); fd.append("keep", $("#keepCv").checked ? "1" : "0");
    try {
      const r = await api("/api/cv", { method: "POST", body: fd }), x = r.extracted;
      const set = (k, v) => { if (v && form[k]) form[k].value = v; };
      set("name", x.name); set("email", x.email); set("location", x.location);
      set("education", x.education.join("\n")); set("companies", x.companies.join("\n"));
      set("skills", x.skills.join(", ")); set("interests", x.interests.join(", ")); form.cv_text.value = r.text;
      markDirty();
      if (r.kept) { state.profile = { ...state.profile, has_cv: true, cv_name: file.name }; paintStored(); renderMeter(); }
      const found = [["education", x.education.length], ["companies", x.companies.length], ["skills", x.skills.length], ["interests", x.interests.length]];
      out.innerHTML = `<div class="note ok" style="margin-top:14px">${icon("check")}<div><b>Read ${esc(r.filename)}.</b> Found ${found.map(([k, n]) => `${n} ${k}`).join(", ")}. Check the form, fix anything wrong, then save.</div></div>`;
    } catch (err) { out.innerHTML = `<div class="note err" style="margin-top:14px">${esc(err.message)}</div>`; }
  };
  function paintStored() {
    const p2 = state.profile, box = $("#cvStored");
    box.innerHTML = p2.has_cv ? `<div class="note ok">${icon("check")}<div style="flex:1"><b>${esc(p2.cv_name)}</b> is stored for attachments.</div><a class="tiny-link" href="/api/cv/file">Download</a><button type="button" class="btn ghost small" id="rmCv">Remove</button></div>` : "";
    const rm = $("#rmCv");
    if (rm) rm.onclick = async () => { try { await api("/api/cv", { method: "DELETE" }); state.profile = { ...state.profile, has_cv: false, cv_name: "" }; paintStored(); toast("Stored CV removed"); } catch (e) { fail(e); } };
  }
  paintStored();
  $("#cvfile").onchange = e => upload(e.target.files[0]);
  const drop = $("#drop");
  ["dragenter", "dragover"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.add("over"); }));
  ["dragleave", "drop"].forEach(ev => drop.addEventListener(ev, e => { e.preventDefault(); drop.classList.remove("over"); }));
  drop.addEventListener("drop", e => upload(e.dataTransfer.files[0]));
}

/* ---------- discover ---------- */
function personRow(p, i = 99) {
  return `<button class="person ${i < 8 && !state.seenList ? "stagger" : ""}" style="--i:${i}" data-id="${esc(p.id)}"><div class="avatar ${avClass(p.name)}" aria-hidden="true">${esc(initials(p.name))}</div>
    <div class="who"><b>${esc(p.name)}</b><span>${esc(p.role)}, ${esc(p.startup.name)} · ${esc(p.startup.hq)}</span>
      <div class="chips why">${p.reasons.slice(0, 2).map(r => `<span class="chip ${r.kind === "adjacent" ? "" : "indigo"}">${esc(r.text)}</span>`).join("")}</div></div>
    ${ring(p.score)}<span class="btn small go">View profile</span></button>`;
}
async function viewDiscover(main, arg) {
  const f = state.filters;
  const qs = () => new URLSearchParams({ q: f.q, sector: f.sector, city: f.city, min_score: f.min }).toString();
  const first = await api("/api/people?" + qs());
  state.facets = first.facets;
  main.innerHTML = `
  <div class="page-head"><div><h1>Find people</h1><p>${first.facets.people} founders at ${first.facets.startups} Indian startups, ranked by what you have in common.</p></div>
    <a class="btn" href="/api/export/people.csv">${icon("dl")}Export CSV</a></div>
  ${first.profile_ready ? "" : `<div class="note info" style="margin-bottom:16px">${icon("info")}<div>Matches are generic until you add your background. <a href="#/profile">Add it now</a>.</div></div>`}
  <div class="filters">
    <input class="search" id="fq" type="search" placeholder="Search name, company, skill or sector" value="${esc(f.q)}" aria-label="Search">
    <select id="fs" aria-label="Sector"><option value="">All sectors</option>${first.facets.sectors.map(s => `<option ${s.toLowerCase() === f.sector.toLowerCase() ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>
    <select id="fc" aria-label="City"><option value="">All cities</option>${first.facets.cities.map(s => `<option ${s.toLowerCase() === f.city.toLowerCase() ? "selected" : ""}>${esc(s)}</option>`).join("")}</select>
    <select id="fm" aria-label="Minimum score">${[[0, "Any score"], [20, "Score 20+"], [40, "Score 40+"], [60, "Score 60+"]].map(([v, l]) => `<option value="${v}" ${+f.min === v ? "selected" : ""}>${l}</option>`).join("")}</select>
  </div>
  <div class="people" id="plist" aria-live="polite"></div>`;
  const list = $("#plist");
  const paint = d => {
    state.people = d.people;
    list.innerHTML = d.people.length ? d.people.map((p, i) => personRow(p, i)).join("") : `<div class="empty"><h3>No one matches these filters</h3><p>Try a broader search or lower the minimum score.</p><button class="btn" id="clearF">Clear filters</button></div>`;
    list.querySelectorAll(".person").forEach(b => b.onclick = () => openPerson(b.dataset.id));
    $("#clearF") && ($("#clearF").onclick = () => { Object.assign(f, { q: "", sector: "", city: "", min: 0 }); state.keepScroll = true; route(); });
  };
  paint(first); state.seenList = true;
  let t;
  const refetch = () => { clearTimeout(t); t = setTimeout(async () => { try { paint(await api("/api/people?" + qs())); } catch (e) { fail(e); } }, 180); };
  $("#fq").oninput = e => { f.q = e.target.value; refetch(); };
  $("#fs").onchange = e => { f.sector = e.target.value; refetch(); };
  $("#fc").onchange = e => { f.city = e.target.value; refetch(); };
  $("#fm").onchange = e => { f.min = +e.target.value; refetch(); };
  if (arg) openPerson(arg);
}
let lastFocus = null;
function closeDrawer() { const was = !$("#drawer").hidden; $("#drawer").hidden = true; $("#drawerBack").hidden = true; document.body.style.removeProperty("overflow"); if (was && lastFocus?.isConnected) lastFocus.focus(); }
function trap(el, e) {
  if (e.key !== "Tab") return;
  const f = [...el.querySelectorAll('a[href],button:not([disabled]),input,select,textarea,[tabindex]:not([tabindex="-1"])')].filter(x => x.offsetParent !== null);
  if (!f.length) return;
  const first = f[0], last = f[f.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}
$("#drawerBack").onclick = closeDrawer;
document.addEventListener("keydown", e => {
  if (e.key === "Escape") { closeDrawer(); closeModal(); }
  if (!$("#drawer").hidden) trap($("#drawer"), e); else if (!$("#modalBack").hidden) trap($("#modal"), e);
  const tag = (document.activeElement?.tagName || "").toLowerCase();
  if (e.key === "/" && !["input", "textarea", "select"].includes(tag) && $("#fq")) { e.preventDefault(); $("#fq").focus(); }
});
async function openPerson(id) {
  lastFocus = document.activeElement; const dr = $("#drawer"); dr.hidden = false; $("#drawerBack").hidden = false; document.body.style.overflow = "hidden";
  dr.innerHTML = '<div class="drawer-body"><div class="skel h1"></div><div class="skel row-s"></div><div class="skel row-s"></div><div class="skel row-s"></div></div>';
  let p;
  try { p = await api("/api/people/" + encodeURIComponent(id)); } catch (e) { closeDrawer(); return fail(e); }
  const s = p.startup;
  dr.innerHTML = `
  <div class="drawer-head"><div class="row" style="flex-wrap:nowrap"><div class="avatar ${avClass(p.name)}">${esc(initials(p.name))}</div><div><h2 id="drawerTitle" style="font-size:21px">${esc(p.name)}</h2><span style="color:var(--ink2)">${esc(p.role)}, ${esc(s.name)}</span></div></div>
    <button class="btn ghost small" id="dClose" aria-label="Close">${icon("x")}</button></div>
  <div class="drawer-body">
    <div class="row" style="justify-content:space-between;flex-wrap:nowrap">${ring(p.score, "lg")}<button class="btn primary" id="dDraft">${icon("mail")}Write an email</button></div>
    <section><h3>Why this match</h3><ul class="reasons">${p.reasons.map(r => `<li>${r.points ? `<span class="pts">+${r.points}</span>` : ""}<span>${esc(r.text)}</span></li>`).join("")}</ul></section>
    <section><h3>Background</h3><p>${esc(p.background)}</p>
      <dl class="kv" style="margin-top:12px">
        <dt>Education</dt><dd>${esc(p.education) || '<span style="color:var(--ink3)">Not recorded</span>'}</dd>
        <dt>Previously</dt><dd>${esc(p.previous) || '<span style="color:var(--ink3)">Not recorded</span>'}</dd>
        <dt>Expertise</dt><dd><div class="chips">${chipsOf(p.expertise)}</div></dd>
        <dt>Interests</dt><dd><div class="chips">${chipsOf(p.interests)}</div></dd>
        ${p.colleagues.length ? `<dt>Co-founders</dt><dd>${esc(p.colleagues.join(", "))}</dd>` : ""}</dl>
      <div class="row" style="margin-top:12px">${confChip(p.confidence)}<a class="tiny-link" href="${esc(p.source_url)}" target="_blank" rel="noopener noreferrer">Source${p.source_checked_at ? " (checked " + esc(p.source_checked_at) + ")" : ""}</a></div></section>
    <section><h3>${esc(s.name)}</h3><p>${esc(s.description)}</p>
      <dl class="kv" style="margin-top:12px"><dt>Sector</dt><dd>${esc(s.sector)}</dd><dt>Based in</dt><dd>${esc(s.hq)}</dd><dt>Stage</dt><dd>${esc(s.stage)}</dd>
      <dt>Website</dt><dd><a href="${esc(s.website)}" target="_blank" rel="noopener noreferrer">${esc(s.website.replace(/^https?:\/\//, ""))}</a></dd></dl>
      <div class="row" style="margin-top:12px">${confChip(s.confidence)}</div></section>
    <section id="contactBox"><h3>Contact</h3></section>
  </div>`;
  $("#dClose").onclick = closeDrawer; $("#dClose").focus();
  $("#dDraft").onclick = () => { location.hash = "#/studio/" + p.id; };
  renderContact(p);
}
function renderContact(p) {
  const box = $("#contactBox"), c = p.contact;
  const label = { not_found: ["No email on file", ""], guessed: ["Unverified guess", "gold"], verified_by_me: ["Verified by you", "teal"] }[c.status];
  box.innerHTML = `<h3>Contact</h3>
    <div class="row"><span class="chip ${label[1]}">${label[0]}</span>${c.email ? `<code>${esc(c.email)}</code>` : ""}</div>
    <p style="color:var(--ink2);font-size:14px;margin:10px 0">This app never invents or stores an address as verified. Generate pattern guesses, confirm one with a verifier, then record it.</p>
    <div class="row"><button class="btn small" id="findEmail">Generate address guesses</button></div><div id="candBox" aria-live="polite" style="margin-top:10px"></div>
    <form id="cform" class="row" style="margin-top:12px;flex-wrap:nowrap"><input name="email" type="email" placeholder="An address you verified" value="${c.status === "verified_by_me" ? esc(c.email) : ""}" aria-label="Verified email"><button class="btn small">Save as verified</button></form>`;
  const save = async (email, status, source) => { try { await api(`/api/people/${p.id}/contact`, { method: "PUT", body: { email, status, source } }); p.contact = { email, status, source }; toast("Contact saved"); renderContact(p); } catch (e) { fail(e); } };
  $("#cform").onsubmit = e => { e.preventDefault(); const v = e.target.email.value.trim(); if (!v) return toast("Enter an address first", "err"); save(v, "verified_by_me", "Entered by user"); };
  $("#findEmail").onclick = async () => {
    const cb = $("#candBox"); cb.innerHTML = '<div class="skel row-s"></div>';
    try {
      const r = await api(`/api/people/${p.id}/email-candidates`);
      const mx = { mx_found: ["Domain accepts mail", "teal"], a_record_only: ["Domain resolves (no MX record)", "gold"], no_mx: ["Domain cannot receive mail", "rose"], no_domain: ["Domain not found", "rose"], unchecked: ["Domain not checked", ""], lookup_failed: ["Domain lookup failed", "rose"] }[r.mx.status] || ["Unknown", ""];
      cb.innerHTML = `<div class="row" style="margin-bottom:6px"><span class="chip">${esc(r.domain)}</span><span class="chip ${mx[1]}">${mx[0]}</span></div>${r.mx.detail ? `<p style="font-size:13px;color:var(--ink3)">${esc(r.mx.detail)}</p>` : ""}
        ${r.candidates.map(x => `<div class="cand"><span><code>${esc(x.email)}</code> <small style="color:var(--ink3)">${esc(x.pattern)}</small></span><button class="btn small" data-e="${esc(x.email)}">Use as recipient</button></div>`).join("")}
        <div class="note" style="margin-top:10px">${esc(r.notice)}</div>`;
      cb.querySelectorAll("[data-e]").forEach(b => b.onclick = () => save(b.dataset.e, "guessed", "Pattern guess, unverified"));
    } catch (e) { cb.innerHTML = ""; fail(e); }
  };
}

/* ---------- studio ---------- */
function closeModal() { const was = !$("#modalBack").hidden; $("#modalBack").hidden = true; if (was && lastFocus?.isConnected) lastFocus.focus(); }
$("#modalBack").addEventListener("click", e => { if (e.target.id === "modalBack") closeModal(); });
async function viewStudio(main, arg) {
  const all = (await api("/api/people")).people;
  if (arg === "new") { state.studio = null; arg = ""; }
  const st = state.studio;
  let studio = st && (!arg || st.founder_id === arg) ? st : null;
  const pick = arg || studio?.founder_id || all[0]?.id;
  main.innerHTML = `
  <div class="page-head"><div><h1>Write an email</h1><p>Drafts are built only from your profile and the founder record. Edit freely, then save it to your tracker.</p></div></div>
  <div class="grid2">
    <div class="panel editor" id="edPanel">
      <div class="fields"><label>Who is this for<select id="who">${all.map(p => `<option value="${esc(p.id)}" ${p.id === pick ? "selected" : ""}>${esc(p.startup.name)}: ${esc(p.name)} (${p.score})</option>`).join("")}</select></label>
      <label>What you are asking for<div><div class="seg" role="group" aria-label="Intent">${[["internship", "Opportunity"], ["advice", "Advice"], ["networking", "Intro chat"]].map(([v, l]) => `<button type="button" data-intent="${v}" aria-pressed="false">${l}</button>`).join("")}</div></div></label></div>
      <label>To<small>Leave blank until you have a verified address. Nothing is sent from this app to founders.</small><input id="to" type="email" placeholder="name@company.com"></label>
      <label>Subject<input id="subj" maxlength="240"></label>
      <label>Message<textarea id="bodyTxt" class="body" aria-describedby="wc"></textarea></label>
      <div class="meta-row"><span id="wc"></span><span id="engine"></span></div>
      <div id="warns" class="stack" style="gap:8px"></div>
      <label class="check"><input type="checkbox" id="attach" ${state.profile.has_cv ? "" : "disabled"}><span>${state.profile.has_cv ? `Attach my CV (${esc(state.profile.cv_name)}) to the .eml and test send` : "No CV stored. Upload one on My background with &quot;keep a copy&quot; ticked to attach it."}<small>Gmail and Outlook links cannot carry attachments. Use Download .eml, or download your CV and attach it yourself.</small></span></label>
      <div class="actions"><button class="btn primary" id="save">Save draft</button><button class="btn" id="copy">${icon("copy")}Copy</button><button class="btn" id="mailto">${icon("mail")}Open in mail app</button><button class="btn" id="eml">${icon("dl")}Download .eml</button></div>
      <div class="actions"><button class="btn" id="test">${icon("send")}Send test to myself</button><button class="btn" id="markSent">${icon("check")}I sent it</button><button class="btn ghost" id="regen">Rewrite from facts</button></div>
    </div>
    <div class="stack">
      <div class="panel"><h2>Where each claim comes from</h2><p class="hint">If a line is wrong or you cannot back it up, delete it before sending.</p><ul class="facts" id="facts"></ul></div>
      <div class="panel"><h2>Why this person</h2><ul class="reasons" id="whyList"></ul></div>
    </div>
  </div>`;
  let cur = studio || { founder_id: pick, intent: "internship", outreach_id: null };
  const $$ = id => $("#" + id);
  const paintMeta = () => {
    const n = ($$("bodyTxt").value.match(/\S+/g) || []).length; $$("wc").textContent = n + " words" + (n > 150 ? " (aim for under 120)" : "");
    $$("engine").textContent = cur.engine === "template" ? "Built from facts, no AI" : cur.engine ? "Polished with " + cur.engine : "";
    document.querySelectorAll("[data-intent]").forEach(b => b.setAttribute("aria-pressed", b.dataset.intent === cur.intent));
    $$("warns").innerHTML = (cur.warnings || []).map(w => `<div class="note">${icon("info")}<div>${esc(w)}</div></div>`).join("");
    $$("facts").innerHTML = (cur.facts_used || []).map(f => `<li class="${f.needs_check ? "check" : ""}"><span>${esc(f.claim)}</span><small>${esc(f.source)}${f.needs_check ? ": verify before sending" : ""}</small></li>`).join("") || '<li><small>Facts appear once a draft is generated.</small></li>';
    $$("whyList").innerHTML = (cur.reasons || []).map(r => `<li>${r.points ? `<span class="pts">+${r.points}</span>` : ""}<span>${esc(r.text)}</span></li>`).join("");
  };
  const sync = () => { Object.assign(cur, { subject: $$("subj").value, body: $$("bodyTxt").value, recipient_email: $$("to").value.trim(), attach_cv: $$("attach").checked, dirty: true }); state.studio = cur; paintMeta(); };
  const fill = () => { $$("attach").checked = !!cur.attach_cv && !!state.profile.has_cv; $$("subj").value = cur.subject || ""; $$("bodyTxt").value = cur.body || ""; $$("to").value = cur.recipient_email || ""; paintMeta(); state.studio = cur; };
  const generate = async () => {
    try {
      const d = await api("/api/draft", { method: "POST", body: { founder_id: cur.founder_id, intent: cur.intent, polish: state.config.ollama } });
      cur = { ...d, outreach_id: null, dirty: false }; fill();
    } catch (e) { fail(e); }
  };
  const guardDirty = () => !cur.dirty || confirm("Replace your edits with a fresh draft?");
  $$("who").onchange = e => { if (!guardDirty()) { e.target.value = cur.founder_id; return; } cur.founder_id = e.target.value; cur.outreach_id = null; generate(); };
  document.querySelectorAll("[data-intent]").forEach(b => b.onclick = () => { if (!guardDirty()) return; cur.intent = b.dataset.intent; generate(); });
  $$("regen").onclick = () => { if (guardDirty()) generate(); };
  ["subj", "bodyTxt", "to"].forEach(i => $$(i).addEventListener("input", sync));
  $$("attach").addEventListener("change", sync);
  const persist = async () => {
    if (!$$("subj").value.trim() || !$$("bodyTxt").value.trim()) throw new Error("Write a subject and message first.");
    const payload = { subject: $$("subj").value, body: $$("bodyTxt").value, recipient_email: $$("to").value.trim(), attach_cv: $$("attach").checked };
    if (cur.outreach_id) await api("/api/outreach/" + cur.outreach_id, { method: "PATCH", body: payload });
    else cur.outreach_id = (await api("/api/outreach", { method: "POST", body: { ...payload, founder_id: cur.founder_id } })).id;
    cur.dirty = false; state.studio = cur;
  };
  $$("save").onclick = async () => { try { await busy($$("save"), async () => { await persist(); toast("Draft saved to your tracker"); refreshCore(); }); } catch (e) { fail(e); } };
  $$("copy").onclick = async () => { try { await navigator.clipboard.writeText("Subject: " + $$("subj").value + "\n\n" + $$("bodyTxt").value); toast("Copied to clipboard"); } catch { toast("Copy was blocked. Select the text and copy it manually.", "err"); } };
  $$("mailto").onclick = () => { if (state.profile.has_cv) toast("Mail links can't carry attachments. Download your CV from My background and attach it yourself."); location.href = `mailto:${encodeURIComponent($$("to").value.trim())}?subject=${encodeURIComponent($$("subj").value)}&body=${encodeURIComponent($$("bodyTxt").value)}`; };
  $$("eml").onclick = async () => { try { await persist(); location.href = `/api/outreach/${cur.outreach_id}/eml`; } catch (e) { fail(e); } };
  $$("markSent").onclick = async () => {
    try { await persist(); await api("/api/outreach/" + cur.outreach_id, { method: "PATCH", body: { status: "sent" } }); toast("Marked as sent. Track replies in the tracker."); refreshCore(); } catch (e) { fail(e); }
  };
  $$("test").onclick = async () => {
    if (!state.config.smtp_enabled) return toast("Test send isn't set up on this server. Use Download .eml or Open in mail app instead.", "err");
    try {
      await persist();
      const headers = state.config.token_required ? { "X-Action-Token": prompt("Enter the action token") || "" } : {};
      const r = await api(`/api/outreach/${cur.outreach_id}/test-send`, { method: "POST", headers, body: {} });
      toast("Test email sent to " + r.to);
    } catch (e) { fail(e); }
  };
  if (studio && studio.subject) fill(); else await generate();
}

/* ---------- tracker ---------- */
async function viewTracker(main) {
  state.outreach = await api("/api/outreach");
  const cols = ["draft", "sent", "replied", "meeting", "no_reply"];
  const items = state.outreach, s = state.stats;
  const card = o => `<button class="card s-${o.status}" style="--c:var(--st-${o.status})" data-id="${esc(o.id)}"><b>${esc(o.company)}</b><span>${esc(o.founder_name)}</span><span>${esc(o.subject)}</span><span class="when">Updated ${esc(fmtDate(o.updated_at))}</span></button>`;
  main.innerHTML = `
  <div class="page-head"><div><h1>Outreach tracker</h1><p>Move each email along as things happen. Statuses are updated by you; this app can't see replies.</p></div>
    <div class="row"><a class="btn" href="/api/export/outreach.csv">${icon("dl")}Export CSV</a><a class="btn primary" href="#/studio/new">New email</a></div></div>
  ${items.length ? `<div class="board">${cols.map(c => `<section class="col s-${c}" aria-label="${STATUS_LABEL[c]}"><h3><i class="dot"></i><span>${STATUS_LABEL[c]}</span><span class="n">${items.filter(o => o.status === c).length}</span></h3>${items.filter(o => o.status === c).map(card).join("") || '<div class="none">Nothing here yet</div>'}</section>`).join("")}</div>
  ${items.some(o => o.status === "archived") ? `<h2 style="font-size:17px;margin:26px 0 10px">Archived</h2><div class="people">${items.filter(o => o.status === "archived").map(card).join("")}</div>` : ""}`
    : `<div class="empty"><h3>Nothing tracked yet</h3><p>Save a draft from the email studio and it will show up here.</p><a class="btn primary" href="#/discover">Find someone to write to</a></div>`}`;
  main.querySelectorAll(".card").forEach(c => c.onclick = () => openOutreach(c.dataset.id));
}
function openOutreach(id) {
  const o = state.outreach.find(x => x.id === id); if (!o) return;
  const m = $("#modal"); lastFocus = document.activeElement; $("#modalBack").hidden = false;
  m.innerHTML = `<div class="row" style="justify-content:space-between;flex-wrap:nowrap;align-items:flex-start"><div><h2 id="modalTitle">${esc(o.company)}</h2><span style="color:var(--ink2)">${esc(o.founder_name)}, ${esc(o.founder_role)}</span></div><button class="btn ghost small" id="mClose" aria-label="Close">${icon("x")}</button></div>
    <div class="stack" style="margin-top:16px">
      <label>Status<select id="mStatus">${Object.entries(STATUS_LABEL).map(([k, v]) => `<option value="${k}" ${k === o.status ? "selected" : ""}>${v}</option>`).join("")}</select></label>
      <div><b>${esc(o.subject)}</b><p style="white-space:pre-wrap;color:var(--ink2);margin-top:6px;max-height:180px;overflow:auto">${esc(o.body)}</p></div>
      <div><h3 style="font-size:15px;margin-bottom:10px">What happened</h3><ul class="timeline">${o.events.map(e => `<li><b>${esc(STATUS_LABEL[e.kind] || { created: "Draft saved", edited: "Edited", note: "Note", test_sent: "Test sent to you" }[e.kind] || e.kind)}</b>${e.note && e.kind !== "created" ? " – " + esc(e.note) : ""}<small>${esc(fmtDate(e.at))}</small></li>`).join("")}</ul></div>
      <form id="noteForm" class="row" style="flex-wrap:nowrap"><input name="note" placeholder="Add a note, e.g. followed up on LinkedIn" maxlength="500" aria-label="Note"><button class="btn small">Add note</button></form>
      <div class="row" style="justify-content:space-between"><button class="btn danger small" id="mDel">${icon("trash")}Delete</button><button class="btn small" id="mEdit">Edit in studio</button></div>
    </div>`;
  $("#mClose").onclick = closeModal; $("#mClose").focus();
  const reload = async () => { closeModal(); state.keepScroll = true; await route(); };
  $("#mStatus").onchange = async e => { try { await api("/api/outreach/" + id, { method: "PATCH", body: { status: e.target.value } }); toast("Status updated"); await reload(); } catch (err) { fail(err); } };
  $("#noteForm").onsubmit = async e => { e.preventDefault(); const n = e.target.note.value.trim(); if (!n) return; try { await api(`/api/outreach/${id}/events`, { method: "POST", body: { note: n } }); toast("Note added"); await reload(); } catch (err) { fail(err); } };
  $("#mDel").onclick = async () => { if (!confirm("Delete this outreach item?")) return; try { await api("/api/outreach/" + id, { method: "DELETE" }); toast("Deleted"); await reload(); } catch (err) { fail(err); } };
  $("#mEdit").onclick = async () => {
    state.studio = { founder_id: o.founder_id, intent: "internship", outreach_id: o.id, subject: o.subject, body: o.body, recipient_email: o.recipient_email, attach_cv: !!o.attach_cv, facts_used: [], warnings: [], reasons: [], engine: "", dirty: false };
    location.hash = "#/studio/" + o.founder_id;
  };
}

/* ---------- about ---------- */
async function viewAbout(main) {
  const W = [["Skills fit", 40], ["Shared interests", 20], ["Same college", 15], ["Target role", 10], ["Shared past company", 8], ["Same city", 7]];
  main.innerHTML = `
  <div class="page-head"><div><h1>How it works</h1><p>FoundrFlow is built to be explainable. Every score and every sentence can be traced back to a fact.</p></div></div>
  <div class="about-grid">
    <div class="panel"><h2>Matching</h2><p class="hint">Points are added only when your profile and the founder record both contain the fact. Scores are capped at 98 and are a heuristic, not a prediction.</p>
      <ul class="weights">${W.map(([l, n]) => `<li><span>${l}</span><div class="bar"><i style="width:${n * 2.5}%"></i></div><b>${n}</b></li>`).join("")}</ul></div>
    <div class="panel"><h2>Emails</h2><p class="hint">Drafts are templates filled with matched facts. They never claim a referral, a past conversation or an achievement you didn't enter. An optional local model can tighten the wording; it is off by default.</p>
      <div class="chips"><span class="chip indigo">No API keys</span><span class="chip indigo">Runs locally</span><span class="chip indigo">Edit before use</span></div></div>
    <div class="panel"><h2>Data</h2><p class="hint">24 startups and 32 founders were compiled by hand as a starting sample. Records marked "Needs checking" have not been confirmed against a source. The first record set checked against published sources is Meesho.</p>
      <a class="btn" href="/methodology" target="_blank" rel="noopener">Read the full methodology</a></div>
    <div class="panel"><h2>Appearance</h2><p class="hint">Follows your device by default. Your choice is remembered on this browser.</p>
      <div class="seg" role="group" aria-label="Theme" id="themeSeg">${[["light", "Light"], ["dark", "Dark"], ["system", "System"]].map(([v, l]) => `<button type="button" data-theme-pick="${v}" aria-pressed="false">${l}</button>`).join("")}</div></div>
    <div class="panel"><h2>Safety</h2><p class="hint">No bulk sending, no scraping, no auto follow-ups. Test sends go only to your own address. Real emails leave from your own mail app after you review them.</p>
      <div class="chips"><span class="chip teal">Single-recipient</span><span class="chip teal">Self-only test send</span></div></div>
  </div>`;
  syncTheme();
}

/* ---------- theme ---------- */
function syncTheme() {
  const dark = window.FFTheme.get() === "dark", b = $("#themeBtn");
  b.setAttribute("aria-checked", String(dark)); b.title = dark ? "Switch to light mode" : "Switch to dark mode";
  const mode = window.FFTheme.isExplicit() ? window.FFTheme.get() : "system";
  document.querySelectorAll("[data-theme-pick]").forEach(x => x.setAttribute("aria-pressed", String(x.dataset.themePick === mode)));
}
$("#themeBtn").onclick = () => { window.FFTheme.toggle(); };
document.addEventListener("themechange", syncTheme);
document.addEventListener("click", e => {
  const b = e.target.closest("[data-theme-pick]"); if (!b) return;
  b.dataset.themePick === "system" ? window.FFTheme.useSystem() : window.FFTheme.set(b.dataset.themePick); syncTheme();
});
syncTheme();

/* ---------- boot ---------- */
(async function boot() {
  try { state.config = await api("/api/config"); } catch { /* non-fatal */ }
  if (!location.hash) location.hash = "#/overview"; else route();
})();
window.addEventListener("beforeunload", e => { if (state.dirty) { e.preventDefault(); e.returnValue = ""; } });
