/* ASPIRE-Pro — interface web (sans framework). Toute l'intelligence est côté serveur :
   l'interface envoie la réponse de l'élève et affiche le diagnostic, le feedback, le résultat
   de l'exécution et le modèle de l'étudiant ; elle sert aussi d'éditeur à l'auteur et de
   tableau de bord à l'enseignant. */
"use strict";

const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = t => String(t ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const ROLE_LABEL = { etudiant: "Étudiant", enseignant: "Enseignant", auteur: "Auteur" };
const NOTIONS = ["SELECT", "FROM", "WHERE", "Jointure", "ORDER BY", "Agrégats", "GROUP BY", "Sous-requêtes"];
const LEVELS = ["Vérification rapide", "Signal d'erreur", "Indice", "Indice détaillé", "Toutes les erreurs", "Solution complète"];
const CLAUSES = [["select", "SELECT", "ex. titre, prix   ou   pays, COUNT(*)"], ["from", "FROM", "ex. livre   ou   livre JOIN auteur ON livre.id_auteur = auteur.id_auteur"],
  ["where", "WHERE", "facultatif, ex. prix > 10000 AND annee >= 2000"], ["group", "GROUP BY", "facultatif, ex. pays"],
  ["having", "HAVING", "facultatif, ex. COUNT(*) >= 3"], ["order", "ORDER BY", "facultatif, ex. annee DESC   (LIMIT possible : prix DESC LIMIT 3)"]];
const CLAUSE_OF_LABEL = { "SELECT": "select", "FROM": "from", "WHERE": "where", "GROUP BY": "group", "HAVING": "having", "ORDER BY": "order" };

const state = { user: null, problems: [], current: null, mode: "clauses", author: null, authorTab: "apercu", editing: null, onto: null };

async function api(path, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  const r = await fetch(path, { credentials: "same-origin", ...opt });
  let data = {};
  try { data = await r.json(); } catch (e) { /* vide */ }
  if (!r.ok) { const err = new Error(data.error || ("Erreur " + r.status)); err.status = r.status; err.details = data.details || []; throw err; }
  return data;
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.remove("hidden"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.add("hidden"), 2800); }
const pct = v => v === null || v === undefined ? "—" : Math.round(v * 100) + " %";
const barClass = v => v === null || v === undefined ? "" : v < 0.5 ? "low" : v < 0.85 ? "mid" : "high";
const heat = v => v === null || v === undefined ? "#eef1f5" : v < 0.5 ? "#f6c9cd" : v < 0.85 ? "#fbe3a6" : "#bfe5cf";
const fmtDate = s => s ? new Date(s).toLocaleString("fr-FR", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" }) : "—";
const errBox = e => `<div class="feedback bad"><b>${esc(e.message)}</b>${(e.details || []).length ? `<ul>${e.details.map(d => `<li>${esc(d)}</li>`).join("")}</ul>` : ""}</div>`;

function table(columns, rows, opts = {}) {
  if (!columns || !columns.length) return `<div class="muted small">Aucune colonne.</div>`;
  const body = rows.length ? rows.map(r => `<tr>${r.map(v => `<td>${v === null ? '<span class="muted">NULL</span>' : opts.raw ? v : esc(v)}</td>`).join("")}</tr>`).join("")
    : `<tr><td colspan="${columns.length}" class="muted">Aucune ligne.</td></tr>`;
  return `<div class="tbl-wrap" style="${opts.max ? "max-height:" + opts.max + "px" : opts.nomax ? "max-height:none" : ""}"><table><thead><tr>${columns.map(c => `<th>${esc(c)}</th>`).join("")}</tr></thead><tbody>${body}</tbody></table></div>`;
}
function bars(m) {
  return NOTIONS.map(n => { const v = m.maitrise[n];
    return `<div class="bar-row"><span class="mono">${n}</span><div class="bar ${barClass(v)}"><span style="width:${v == null ? 0 : Math.round(v * 100)}%"></span></div><span class="small">${pct(v)}</span></div>`; }).join("");
}

// ---------------------------------------------------------------------------
//  Navigation
// ---------------------------------------------------------------------------
const TABS = {
  etudiant: [["tuteur", "Exercices"]],
  enseignant: [["classe", "Tableau de bord"], ["domaine", "Domaine et contraintes"], ["tuteur", "Essayer le tuteur"]],
  auteur: [["domaine", "Atelier auteur"], ["tuteur", "Essayer le tuteur"]],
};
const defaultTab = () => TABS[state.user.role][0][0];

async function boot() {
  try { state.user = (await api("/api/me")).user; } catch (e) { state.user = null; }
  window.addEventListener("hashchange", render);
  $("#logout").onclick = async () => { await api("/api/logout", {}); state.user = null; state.author = null; location.hash = ""; render(); };
  render();
}

function render() {
  const app = $("#app");
  if (!state.user) { $("#top").classList.add("hidden"); return renderLogin(app); }
  $("#top").classList.remove("hidden");
  $("#who-name").textContent = state.user.display_name;
  $("#who-role").textContent = ROLE_LABEL[state.user.role];
  const tabs = TABS[state.user.role];
  let [tab, arg] = location.hash.replace(/^#\/?/, "").split("/");
  if (!tabs.some(t => t[0] === tab)) tab = defaultTab();
  $("#nav").innerHTML = tabs.map(([k, l]) => `<a href="#/${k}" class="${k === tab ? "active" : ""}">${l}</a>`).join("");
  ({ tuteur: renderTutor, classe: renderClass, domaine: renderAuthor })[tab](app, arg).catch(e => { app.innerHTML = errBox(e); });
}

// ---------------------------------------------------------------------------
//  Connexion
// ---------------------------------------------------------------------------
async function renderLogin(app) {
  app.innerHTML = `
  <div class="login-wrap">
    <div class="login-hero">
      <h1>ASPIRE-Pro</h1>
      <p>Un tuteur intelligent à contraintes pour apprendre à écrire des requêtes SQL, construit sur l'architecture d'ASPIRE (Mitrovic et al., 2009).</p>
      <ul>
        <li>Diagnostic par contraintes : le tuteur dit <b>quelle règle</b> est violée, pas seulement « faux ».</li>
        <li>SELECT, jointures, GROUP BY, HAVING, agrégats, sous-requêtes, exécutés sur <b>une vraie base</b>.</li>
        <li>Contraintes de syntaxe <b>générées</b> depuis l'ontologie, contraintes de sens <b>apprises</b> à partir des solutions.</li>
        <li>Modèle de l'étudiant probabiliste, aide sur 6 niveaux, choix du problème adapté.</li>
      </ul>
    </div>
    <div class="card">
      <h2 id="lg-title">Connexion</h2>
      <form class="form" id="lg-form">
        <div><label for="lg-user">Identifiant</label><input id="lg-user" autocomplete="username" required></div>
        <div id="lg-name-row" class="hidden"><label for="lg-name">Nom affiché</label><input id="lg-name" autocomplete="name"></div>
        <div><label for="lg-pass">Mot de passe</label><input id="lg-pass" type="password" autocomplete="current-password" required></div>
        <div class="error" id="lg-err"></div>
        <button class="btn primary" id="lg-go">Se connecter</button>
        <button type="button" class="btn ghost" id="lg-toggle">Nouvel étudiant ? Créer un compte</button>
      </form>
      <div class="demo-accounts small">
        <div class="muted">Comptes de démonstration :</div>
        <button class="btn sm" data-u="etudiant" data-p="etudiant123">Étudiant</button>
        <button class="btn sm" data-u="amina" data-p="amina123">Amina (avec historique)</button>
        <button class="btn sm" data-u="prof" data-p="prof123">Enseignante</button>
        <button class="btn sm" data-u="auteur" data-p="auteur123">Auteur</button>
      </div>
    </div>
  </div>`;
  let mode = "login";
  $("#lg-toggle").onclick = () => {
    mode = mode === "login" ? "register" : "login";
    $("#lg-title").textContent = mode === "login" ? "Connexion" : "Créer un compte étudiant";
    $("#lg-go").textContent = mode === "login" ? "Se connecter" : "Créer le compte";
    $("#lg-toggle").textContent = mode === "login" ? "Nouvel étudiant ? Créer un compte" : "J'ai déjà un compte";
    $("#lg-name-row").classList.toggle("hidden", mode === "login");
  };
  $$(".demo-accounts button", app).forEach(b => b.onclick = () => { $("#lg-user").value = b.dataset.u; $("#lg-pass").value = b.dataset.p; if (mode !== "login") $("#lg-toggle").click(); $("#lg-form").requestSubmit(); });
  $("#lg-form").onsubmit = async ev => {
    ev.preventDefault();
    $("#lg-err").textContent = "";
    try {
      const body = { username: $("#lg-user").value, password: $("#lg-pass").value };
      if (mode === "register") body.display_name = $("#lg-name").value || body.username;
      state.user = (await api(mode === "login" ? "/api/login" : "/api/register", body)).user;
      state.current = null;
      location.hash = "#/" + defaultTab();
      render();
    } catch (e) { $("#lg-err").textContent = e.message; }
  };
}

// ---------------------------------------------------------------------------
//  Espace étudiant (≈ ASPIRE-Tutor)
// ---------------------------------------------------------------------------
async function renderTutor(app) {
  app.innerHTML = `
  <div class="grid">
    <div>
      <div class="card">
        <div class="problem-head"><h2 id="p-title">Chargement…</h2><span class="badge" id="p-level"></span></div>
        <div class="statement" id="p-text"></div>
        <div id="p-notions"></div>
      </div>
      <div class="card">
        <div class="spread"><h2 style="margin:0">Votre requête</h2>
          <div class="seg" id="mode"><button data-m="clauses" class="on">Par clauses</button><button data-m="libre">Requête complète</button></div></div>
        <div id="in-clauses" style="margin-top:12px">${CLAUSES.map(([k, l, ph]) => `<div class="clause"><label for="in-${k}">${l}</label><input id="in-${k}" autocomplete="off" spellcheck="false" placeholder="${esc(ph)}"></div>`).join("")}</div>
        <div id="in-libre" class="hidden" style="margin-top:12px"><textarea id="in-sql" rows="6" spellcheck="false" class="mono" style="width:100%" placeholder="SELECT titre, prix&#10;FROM livre&#10;WHERE prix > 10000"></textarea>
          <div class="small muted">Le tuteur découpe votre requête en clauses avant de l'analyser.</div></div>
        <div class="actions">
          <label for="fb-level">Aide :</label>
          <select id="fb-level"><option value="auto">Automatique (augmente à chaque essai)</option>${LEVELS.map((l, i) => `<option value="${i + 1}">${i + 1}. ${l}</option>`).join("")}</select>
          <span class="grow"></span>
          <button class="btn ghost" id="btn-clear">Effacer</button>
          <button class="btn" id="btn-run" title="Exécuter sur la base sans être évalué (Ctrl+Entrée)">Exécuter</button>
          <button class="btn primary" id="btn-submit">Soumettre au tuteur</button>
        </div>
        <div id="feedback"></div>
      </div>
      <div class="card hidden" id="results-card"><h2>Résultat sur la base</h2><div id="results"></div></div>
      <div class="card"><details class="db" id="db"><summary>Voir la base de données (tables, colonnes, exemples de lignes)</summary><div id="db-body" class="muted small">Chargement…</div></details></div>
    </div>
    <aside>
      <div class="card">
        <div class="spread"><h2 style="margin:0">Problèmes</h2><button class="btn sm primary" id="btn-choice">Choix du tuteur</button></div>
        <div class="why" id="choice-why"></div>
        <div id="plist" style="margin-top:8px"></div>
      </div>
      <div class="card">
        <h2 style="margin-bottom:4px">Ce que le tuteur sait de vous</h2>
        <div class="small muted" style="margin-bottom:6px">Probabilité estimée de maîtrise, par notion (modèle bayésien sur chaque contrainte).</div>
        <div id="model"></div>
        <div class="actions"><button class="btn ghost sm" id="btn-reset">Remettre mon modèle à zéro</button></div>
      </div>
    </aside>
  </div>`;
  const keys = e => { if (e.key === "Enter" && (e.target.tagName !== "TEXTAREA" || e.ctrlKey)) { e.preventDefault(); e.ctrlKey && e.target.tagName !== "TEXTAREA" ? run() : (e.ctrlKey ? run() : submit()); } };
  CLAUSES.forEach(([k]) => $("#in-" + k).addEventListener("keydown", keys));
  $("#in-sql").addEventListener("keydown", keys);
  $$("#mode button").forEach(b => b.onclick = () => setMode(b.dataset.m));
  setMode(state.mode);
  $("#btn-submit").onclick = submit;
  $("#btn-run").onclick = run;
  $("#btn-clear").onclick = clearInputs;
  $("#btn-choice").onclick = systemChoice;
  $("#btn-reset").onclick = async () => { await api("/api/model/reset", {}); toast("Modèle remis à zéro."); await loadProblems(); renderModel(await api("/api/model")); };
  $("#db").addEventListener("toggle", loadDb, { once: true });
  await loadProblems();
  if (!state.current || !state.problems.some(p => p.id === state.current)) state.current = (state.problems.find(p => !p.resolu) || state.problems[0]).id;
  showProblem(state.current);
  renderModel(await api("/api/model"));
}
function setMode(m) {
  state.mode = m;
  $$("#mode button").forEach(b => b.classList.toggle("on", b.dataset.m === m));
  $("#in-clauses").classList.toggle("hidden", m !== "clauses");
  $("#in-libre").classList.toggle("hidden", m !== "libre");
}
function clearInputs() {
  CLAUSES.forEach(([k]) => { const el = $("#in-" + k); el.value = ""; el.classList.remove("err"); });
  $("#in-sql").value = ""; $("#feedback").innerHTML = ""; $("#results-card").classList.add("hidden");
}
async function loadProblems() { state.problems = (await api("/api/problems")).problems; renderPlist(); }
function renderPlist() {
  const el = $("#plist"); if (!el) return;
  const byLevel = {};
  state.problems.forEach(p => (byLevel[p.niveau] = byLevel[p.niveau] || []).push(p));
  const solved = state.problems.filter(p => p.resolu).length;
  el.innerHTML = `<div class="small muted">${solved} / ${state.problems.length} résolus</div>` + Object.keys(byLevel).sort().map(n => `<div class="lvl-title">Niveau ${n}</div><ul class="plist">${byLevel[n].map(p => `<li data-id="${p.id}" class="${p.id === state.current ? "current" : ""}">
      <span><span class="n">${p.id}.</span>${esc(p.titre)}</span>
      ${p.resolu ? `<span class="badge ok">résolu</span>` : p.essais ? `<span class="badge info">${p.essais} essai${p.essais > 1 ? "s" : ""}</span>` : ""}</li>`).join("")}</ul>`).join("");
  $$("li", el).forEach(li => li.onclick = () => { $("#choice-why").innerHTML = ""; showProblem(+li.dataset.id); clearInputs(); });
}
function showProblem(id) {
  const p = state.problems.find(x => x.id === id); if (!p) return;
  state.current = id;
  $("#toast").classList.add("hidden");
  $("#p-title").textContent = `Problème ${p.id} · ${p.titre}`;
  $("#p-level").textContent = "Niveau " + p.niveau;
  $("#p-text").textContent = p.texte;
  $("#p-notions").innerHTML = `<span class="small muted">Notions : </span>` + p.notions.map(n => `<span class="chip">${esc(n)}</span>`).join("");
  renderPlist();
}
const answer = () => state.mode === "libre" ? { sql: $("#in-sql").value } : Object.fromEntries(CLAUSES.map(([k]) => [k, $("#in-" + k).value]));

async function run() {
  try { const r = await api("/api/run", { answer: answer() }); showResults(r, null, null); }
  catch (e) { toast(e.message); }
}
async function submit() {
  const btn = $("#btn-submit"); btn.disabled = true;
  try {
    const r = await api("/api/submit", { problem_id: state.current, answer: answer(), level: $("#fb-level").value });
    CLAUSES.forEach(([k]) => $("#in-" + k).classList.remove("err"));
    let split = "";
    if (state.mode === "libre") split = `<div class="note">Découpage : ${CLAUSES.filter(([k]) => r.clauses[k]).map(([k, l]) => `<b>${l}</b> <code>${esc(r.clauses[k])}</code>`).join(" · ")}</div>`;
    if (!r.supported) {
      $("#feedback").innerHTML = `<div class="feedback info"><div class="lvl">Hors du périmètre du tuteur · essai non compté</div>${r.messages.map(esc).join("<br>")}
        ${r.execution.ok ? `<div class="note">Votre requête a quand même été exécutée : ${esc(r.comparison.reason)}</div>` : ""}${split}</div>`;
    } else {
      const fb = r.feedback;
      (fb.clauses || []).forEach(c => CLAUSE_OF_LABEL[c] && r.level >= 2 && $("#in-" + CLAUSE_OF_LABEL[c]).classList.add("err"));
      let body = `<div class="lvl">Niveau d'aide ${r.level} · ${esc(r.level_name)}</div><b>${esc(fb.title)}</b>`;
      if (r.level === 5) body += `<ul>${r.violated.map(v => v.erreurs.map(e => `<li>${esc(e)} <span class="cid" title="${esc(v.description)}">${v.id}</span></li>`).join("")).join("")}</ul>`;
      else if (fb.lines.length === 1) body += ` ${esc(fb.lines[0])}`;
      else if (fb.lines.length) body += `<ul>${fb.lines.map(l => `<li>${esc(l)}</li>`).join("")}</ul>`;
      if (fb.solution) body += `<pre>${esc(fb.solution.join("\n"))}</pre>`;
      if (r.disagreement && r.correct) body += `<div class="note">Remarque : les contraintes sont respectées mais le résultat diffère de la solution attendue (${esc(r.comparison.reason)}).</div>`;
      if (r.disagreement && !r.correct) body += `<div class="note">Votre requête donne par hasard le même résultat sur cette base, mais elle ne répond pas exactement à l'énoncé : sur d'autres données, elle se tromperait.</div>`;
      $("#feedback").innerHTML = `<div class="feedback ${fb.kind}">${body}${split}</div>`;
      if (r.correct) toast("Problème résolu !");
    }
    showResults(r.execution, r.expected, r.comparison);
    renderModel(r.model);
    await loadProblems();
  } catch (e) { toast(e.message); }
  finally { btn.disabled = false; }
}
function showResults(ex, expected, cmp) {
  $("#results-card").classList.remove("hidden");
  const mine = `<div><h3>Votre requête ${cmp ? (cmp.same ? '<span class="badge ok">même résultat</span>' : '<span class="badge bad">résultat différent</span>') : ""}</h3>
    <div class="sqlbox">${esc(ex.sql)}</div>
    ${ex.ok ? table(ex.columns, ex.rows) + `<div class="small muted" style="margin-top:4px">${ex.rows.length}${ex.truncated ? "+" : ""} ligne(s) · ${ex.ms} ms</div>` : `<div class="feedback bad" style="margin-top:0">${esc(ex.error)}</div>`}</div>`;
  let exp = "";
  if (expected) {
    exp = expected.hidden
      ? `<div><h3>Résultat attendu</h3><div class="muted small">${expected.count} ligne(s), ${(expected.columns || []).length} colonne(s).<br>Le détail s'affiche quand votre requête est correcte ou au niveau d'aide 5.</div>${cmp && !cmp.same ? `<div class="note">${esc(cmp.reason)}</div>` : ""}</div>`
      : `<div><h3>Résultat attendu</h3><div class="sqlbox muted">solution de référence</div>${expected.ok ? table(expected.columns, expected.rows) : ""}${cmp && !cmp.same ? `<div class="note">${esc(cmp.reason)}</div>` : ""}</div>`;
  }
  $("#results").innerHTML = `<div class="results ${expected ? "" : "single"}">${mine}${exp}</div>`;
}
function renderModel(m) {
  const el = $("#model"); if (!el) return;
  el.innerHTML = bars(m) + `<div class="small muted" style="margin-top:8px">${m.tentatives} tentative(s) analysée(s) · ${m.resolus} problème(s) résolu(s) · ${m.maitrisees} contrainte(s) maîtrisée(s)</div>`;
}
async function systemChoice() {
  const r = await api("/api/next" + (state.current ? "?current=" + state.current : ""));
  $("#choice-why").innerHTML = esc(r.why) + (r.classement && r.classement.length > 1 ? `<details class="small" style="margin-top:4px"><summary>Classement des candidats</summary>${r.classement.map(c => `${c.id}. ${esc(c.titre)} — score ${c.score}`).join("<br>")}</details>` : "");
  if (r.problem) { showProblem(r.problem.id); clearInputs(); }
}
async function loadDb() {
  const d = await api("/api/domain");
  $("#db-body").className = "";
  $("#db-body").innerHTML = `<div class="db-tables">${d.tables.map(t => `<div><h3>${esc(t.table)} <span class="muted small">(${t.count} lignes)</span></h3>${table(t.columns, t.rows, { max: 210 })}</div>`).join("")}</div>`;
}

// ---------------------------------------------------------------------------
//  Tableau de bord enseignant
// ---------------------------------------------------------------------------
function activityChart(act) {
  const W = 560, H = 150, pad = 26, n = act.length, max = Math.max(1, ...act.map(a => a.tentatives));
  const bw = (W - pad * 2) / n;
  const bars = act.map((a, i) => {
    const h1 = (a.tentatives / max) * (H - 40), h2 = (a.correctes / max) * (H - 40), x = pad + i * bw + 3;
    return `<rect x="${x}" y="${H - 20 - h1}" width="${bw - 6}" height="${h1}" fill="#c9d9ea" rx="2"><title>${a.date} : ${a.tentatives} tentatives</title></rect>
      <rect x="${x}" y="${H - 20 - h2}" width="${bw - 6}" height="${h2}" fill="#2f6ea5" rx="2"><title>${a.date} : ${a.correctes} correctes</title></rect>
      ${i % 2 === 0 ? `<text x="${x + (bw - 6) / 2}" y="${H - 6}" font-size="10" text-anchor="middle" fill="#5d6b7c">${a.date.slice(8, 10)}/${a.date.slice(5, 7)}</text>` : ""}`;
  }).join("");
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Activité des 14 derniers jours">${bars}<line x1="${pad}" x2="${W - pad}" y1="${H - 20}" y2="${H - 20}" stroke="#dfe4ea"/></svg>
    <div class="small muted"><span class="dot" style="background:#c9d9ea"></span> tentatives <span class="dot" style="background:#2f6ea5;margin-left:10px"></span> correctes</div>`;
}
function lineChart(hist) {
  const pts = hist.filter(h => h.moyenne != null);
  if (pts.length < 2) return `<div class="muted small">Pas encore assez d'essais pour tracer une courbe.</div>`;
  const W = 520, H = 160, pad = 30;
  const x = i => pad + i * (W - 2 * pad) / (pts.length - 1), y = v => H - 22 - v * (H - 40);
  const path = pts.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.moyenne).toFixed(1)}`).join(" ");
  const dots = pts.map((p, i) => `<circle cx="${x(i)}" cy="${y(p.moyenne)}" r="4" fill="${p.correct ? "#2e9d62" : "#d1495b"}"><title>Essai ${i + 1} (P${p.problem_id}, ${p.correct ? "correct" : "erreur"}) : ${pct(p.moyenne)}</title></circle>`).join("");
  return `<svg viewBox="0 0 ${W} ${H}" width="100%" role="img" aria-label="Évolution de la maîtrise">
    ${[0, 0.5, 1].map(v => `<line x1="${pad}" x2="${W - pad}" y1="${y(v)}" y2="${y(v)}" stroke="#eef1f5"/><text x="4" y="${y(v) + 4}" font-size="10" fill="#5d6b7c">${v * 100}%</text>`).join("")}
    <path d="${path}" fill="none" stroke="#2f6ea5" stroke-width="2"/>${dots}</svg>
    <div class="small muted">Maîtrise moyenne des contraintes rencontrées, après chaque essai (vert : correct, rouge : erreur).</div>`;
}

async function renderClass(app, arg) {
  if (arg) return renderStudent(app, +arg);
  const o = await api("/api/teacher/overview");
  const active = o.students.filter(s => s.tentatives > 0);
  const avgSolved = active.length ? active.reduce((a, s) => a + s.resolus, 0) / active.length : 0;
  const rate = o.total_attempts ? o.correct_attempts / o.total_attempts : null;
  app.innerHTML = `
    <div class="spread" style="margin-bottom:14px"><h1 style="margin:0;font-size:22px">Tableau de bord de la classe</h1><a class="btn" href="/api/teacher/export.csv">Exporter en CSV (Excel)</a></div>
    <div class="kpis">
      <div class="kpi"><div class="v">${active.length} / ${o.students.length}</div><div class="l">élèves actifs / inscrits</div></div>
      <div class="kpi"><div class="v">${o.total_attempts}</div><div class="l">tentatives analysées</div></div>
      <div class="kpi"><div class="v">${pct(rate)}</div><div class="l">tentatives correctes</div></div>
      <div class="kpi"><div class="v">${avgSolved.toFixed(1)} / ${o.n_problems}</div><div class="l">problèmes résolus en moyenne</div></div>
    </div>
    <div class="grid2">
      <div class="card"><h2>Alertes</h2>${o.alerts.length ? `<ul class="alerts">${o.alerts.map(a => `<li class="${a.kind === "bloqué" ? "a-red" : "a-amber"}"><a href="#/classe/${a.id}"><b>${esc(a.student)}</b></a> : ${esc(a.text)}</li>`).join("")}</ul>` : `<div class="muted">Aucune alerte : personne n'est bloqué.</div>`}</div>
      <div class="card"><h2>Activité des 14 derniers jours</h2>${activityChart(o.activity)}</div>
    </div>
    <div class="card"><h2>Élèves</h2><div class="small muted" style="margin-bottom:8px">Maîtrise estimée par notion (modèle bayésien). Rouge : sous 50 %, orange : en cours, vert : maîtrisé. Cliquez sur un élève pour le détail.</div>
      <div class="tbl-wrap" style="max-height:none"><table class="heat"><thead><tr><th>Élève</th><th>Essais</th><th>Résolus</th>${o.notions.map(n => `<th>${n}</th>`).join("")}<th>Dernière activité</th></tr></thead>
      <tbody>${o.students.map(s => `<tr class="click" data-id="${s.id}"><td><b>${esc(s.display_name)}</b> <span class="muted small">${esc(s.username)}</span></td><td>${s.tentatives}</td><td>${s.resolus}</td>${o.notions.map(n => `<td style="background:${heat(s.maitrise[n])}">${pct(s.maitrise[n])}</td>`).join("")}<td class="small">${fmtDate(s.derniere_activite)}</td></tr>`).join("")}
      <tr class="avg"><td><b>Moyenne de la classe</b></td><td></td><td></td>${o.notions.map(n => `<td style="background:${heat(o.notion_avg[n])}">${pct(o.notion_avg[n])}</td>`).join("")}<td></td></tr></tbody></table></div></div>
    <div class="grid2">
      <div class="card"><h2>Problèmes</h2>${table(["N°", "Problème", "Niv.", "Élèves", "Résolu par", "Taux de réussite"], o.problems.map(p => [p.id, esc(p.titre), p.niveau, p.eleves, p.resolus, p.taux == null ? "—" : `<span class="mini"><span style="width:${Math.round(p.taux * 100)}%;background:${p.taux < .3 ? "#d1495b" : p.taux < .6 ? "#e3a008" : "#2e9d62"}"></span></span> ${pct(p.taux)}`]), { raw: true, max: 420 })}</div>
      <div class="card"><h2>Erreurs les plus fréquentes</h2>${o.top_violations.length ? table(["Contrainte", "Notion", "Violations", "Règle"], o.top_violations.map(v => [v.id, v.notion, v.count, v.description]), { max: 420 }) : `<div class="muted">Aucune tentative pour l'instant.</div>`}
        <div class="note">Une contrainte souvent violée montre une notion à reprendre en classe.</div></div>
    </div>`;
  $$("tr.click", app).forEach(tr => tr.onclick = () => location.hash = "#/classe/" + tr.dataset.id);
}

async function renderStudent(app, id) {
  const d = await api("/api/teacher/students/" + id);
  app.innerHTML = `<div class="row" style="margin-bottom:12px"><a class="btn sm" href="#/classe">← Retour à la classe</a><h1 style="margin:0 0 0 8px;font-size:22px">${esc(d.user.display_name)}</h1></div>
    <div class="grid">
      <div>
        <div class="card"><h2>Évolution</h2>${lineChart(d.model.historique)}</div>
        <div class="card"><h2>Historique des essais</h2>
        ${d.attempts.length ? `<div class="tbl-wrap" style="max-height:520px"><table><thead><tr><th>Date</th><th>Problème</th><th>Requête</th><th>Verdict</th><th>Contraintes violées</th></tr></thead><tbody>
        ${d.attempts.map(a => `<tr><td class="small">${fmtDate(a.created_at)}</td><td>${a.problem_id}. ${esc(a.titre)}</td><td><code>${esc(a.sql).replace(/\n/g, "<br>")}</code></td>
          <td>${!a.supported ? '<span class="badge info">hors périmètre</span>' : a.correct ? '<span class="badge ok">correct</span>' : '<span class="badge bad">erreur</span>'}</td><td class="mono small">${a.violated.join(", ")}</td></tr>`).join("")}</tbody></table></div>` : `<div class="muted">Pas encore d'essai.</div>`}</div>
      </div>
      <aside>
        <div class="card"><h2>Modèle de l'étudiant</h2>${bars(d.model)}<div class="small muted" style="margin-top:6px">${d.model.tentatives} essais · ${d.model.resolus} résolus · ${d.model.maitrisees} contraintes maîtrisées</div></div>
        <div class="card"><h2>Points faibles</h2>${d.faibles.length ? d.faibles.map(f => `<div class="weak"><span class="cid">${f.id}</span> ${esc(f.description)} <b>${pct(f.p)}</b></div>`).join("") : `<div class="muted">—</div>`}</div>
        <div class="card"><h2>Prochain problème conseillé</h2>${d.next.problem ? `<b>${d.next.problem.id}. ${esc(d.next.problem.titre)}</b><div class="why">${esc(d.next.why)}</div>` : esc(d.next.why)}</div>
      </aside>
    </div>`;
}

// ---------------------------------------------------------------------------
//  Atelier auteur (≈ ASPIRE-Author)
// ---------------------------------------------------------------------------
const AUTHOR_TABS = [["apercu", "Vue d'ensemble"], ["ontologie", "1. Ontologie"], ["donnees", "2. Données"], ["problemes", "3. Problèmes"],
  ["contraintes", "4. Contraintes"], ["apprentissage", "5. Apprentissage"]];
const canEdit = () => state.user.role === "auteur";

async function loadAuthor() { state.author = await api("/api/author/domain"); state.onto = JSON.parse(JSON.stringify(state.author.ontology)); }

async function renderAuthor(app, arg) {
  if (arg && AUTHOR_TABS.some(t => t[0] === arg)) state.authorTab = arg;
  if (!state.author) await loadAuthor();
  const a = state.author;
  app.innerHTML = `
    <div class="spread" style="margin-bottom:10px"><h1 style="margin:0;font-size:22px">${canEdit() ? "Atelier auteur" : "Domaine et contraintes"} · <span class="muted" style="font-weight:500">${esc(a.name)}</span></h1>
      <span class="small muted">version ${a.version}${canEdit() ? "" : " · lecture seule"}</span></div>
    <div class="tabs">${AUTHOR_TABS.map(([k, l]) => `<a href="#/domaine/${k}" class="${k === state.authorTab ? "on" : ""}">${l}</a>`).join("")}</div>
    <div id="atab"></div>`;
  const el = $("#atab");
  ({ apercu: aOverview, ontologie: aOntology, donnees: aData, problemes: aProblems, contraintes: aConstraints, apprentissage: aLearning })[state.authorTab](el);
}

function aOverview(el) {
  const a = state.author, L = a.learning || {}, st = L.stats || {};
  const steps = [
    ["Construire l'ontologie du domaine", `${Object.keys(a.ontology.concepts).length} concepts`, "ontologie", "auteur"],
    ["Définir la structure d'une solution", `${a.ontology.structure.length} composants`, "ontologie", "auteur"],
    ["Préparer la base d'exercice", `${Object.keys(a.schema).length} tables`, "donnees", "auteur"],
    ["Générer les contraintes syntaxiques", `${a.counts.syntaxiques} contraintes générées`, "contraintes", "auto"],
    ["Saisir les problèmes et leurs solutions", `${a.counts.problemes} problèmes`, "problemes", "auteur"],
    ["Apprendre les contraintes sémantiques", `${a.counts.apprises} contraintes apprises`, "apprentissage", "auto"],
    ["Vérifier les contraintes", st.ecrites_total ? `${st.ecrites_retrouvees}/${st.ecrites_total} contraintes expertes retrouvées` : "—", "apprentissage", "auto"],
    ["Mettre le tuteur à disposition", "espace étudiant en ligne", null, "auto"]];
  el.innerHTML = `
    <div class="kpis">
      <div class="kpi"><div class="v">${a.counts.problemes}</div><div class="l">problèmes</div></div>
      <div class="kpi"><div class="v">${a.counts.syntaxiques}</div><div class="l">contraintes syntaxiques générées</div></div>
      <div class="kpi"><div class="v">${a.counts.apprises}</div><div class="l">contraintes sémantiques apprises</div></div>
      <div class="kpi"><div class="v">${st.ecrites_retrouvees ?? "—"} / ${st.ecrites_total ?? "—"}</div><div class="l">contraintes expertes retrouvées</div></div>
    </div>
    <div class="card"><h2>La démarche d'ASPIRE dans cet outil</h2><div class="small muted" style="margin-bottom:10px">En bleu : travail de l'auteur. En vert : travail automatique du système.</div>
      <ol class="steps">${steps.map(([t, d, tab, who]) => `<li class="${who}"><b>${t}</b> <span class="muted">· ${esc(d)}</span>${tab ? ` <a href="#/domaine/${tab}" class="small">ouvrir</a>` : ""}</li>`).join("")}</ol></div>
    ${canEdit() ? `<div class="card"><h2>Remettre le domaine d'origine</h2><div class="small muted">Rétablit l'ontologie, les données et les 25 problèmes de départ (utile avant une démonstration). Les comptes et les essais des élèves sont conservés.</div>
      <div class="actions"><button class="btn" id="reset-domain">Restaurer le domaine d'origine</button></div></div>` : ""}`;
  const r = $("#reset-domain");
  if (r) r.onclick = async () => { r.disabled = true; await api("/api/author/reset", {}); await loadAuthor(); toast("Domaine d'origine restauré."); render(); };
}

// ----- ontologie -----
function aOntology(el) {
  const o = state.onto, a = state.author, ro = !canEdit();
  const genreOpts = g => a.genres.map(x => `<option ${x === g ? "selected" : ""}>${x}</option>`).join("");
  const conceptNames = Object.keys(o.concepts);
  el.innerHTML = `
    <div class="section-note">L'ontologie décrit les notions du domaine et leurs propriétés. Chaque propriété a un <b>genre</b> (référence, relation, énumération…) : c'est lui qui dit au générateur quelle contrainte syntaxique produire. Modifiez, puis prévisualisez : vous voyez tout de suite les contraintes ajoutées ou retirées.</div>
    <div class="card"><div class="spread"><h2 style="margin:0">Concepts</h2>${ro ? "" : `<div class="row"><input id="new-concept" placeholder="Nouveau concept" style="width:180px"><select id="new-parent"><option value="">(racine)</option>${conceptNames.map(n => `<option>${esc(n)}</option>`).join("")}</select><button class="btn sm" id="add-concept">Ajouter</button></div>`}</div>
      <div class="concepts" style="margin-top:12px">${conceptNames.map(n => { const c = o.concepts[n]; return `<div class="concept">
        <div class="spread"><div class="t">${esc(n)}${c.abstrait ? ' <span class="muted small">(abstrait)</span>' : ""}</div>${ro ? "" : `<button class="x" data-del-concept="${esc(n)}" title="Supprimer le concept">×</button>`}</div>
        <div class="small muted">${c.parent ? "hérite de " + esc(c.parent) : "racine"}</div>
        ${Object.entries(c.proprietes || {}).map(([pn, p]) => `<div class="prop">
          <span class="mono">${esc(pn)}</span>
          ${ro ? `<span class="muted mono small">→ ${esc(p.genre)}${p.valeurs ? " : " + esc(p.valeurs.join(" ")) : ""}</span>` : `<select data-c="${esc(n)}" data-p="${esc(pn)}" data-f="genre">${genreOpts(p.genre)}</select>
          ${p.genre === "enumeration" ? `<input data-c="${esc(n)}" data-p="${esc(pn)}" data-f="valeurs" value="${esc((p.valeurs || []).join(" "))}" title="valeurs séparées par des espaces">` : ""}
          ${p.genre === "reference" || p.genre === "relation" ? `<select data-c="${esc(n)}" data-p="${esc(pn)}" data-f="vers">${["schema.tables", "schema.attributs", "FROM"].map(v => `<option ${v === p.vers ? "selected" : ""}>${v}</option>`).join("")}</select>` : ""}
          <button class="x" data-del-prop="${esc(n)}|${esc(pn)}" title="Supprimer">×</button>`}
        </div>`).join("")}
        ${ro ? "" : `<div class="prop add"><input placeholder="propriété" data-newprop="${esc(n)}"><select data-newgenre="${esc(n)}">${genreOpts("reference")}</select><button class="btn sm" data-addprop="${esc(n)}">+</button></div>`}
      </div>`; }).join("")}</div></div>
    <div class="card"><h2>Structure d'une solution</h2><div class="small muted" style="margin-bottom:8px">Chaque composant de la requête contient des éléments d'un concept. « min ≥ 1 » rend le composant obligatoire (une contrainte de cardinalité est générée).</div>
      <table><thead><tr><th>Composant</th><th>Concept</th><th>Min</th><th>Max</th>${ro ? "" : "<th></th>"}</tr></thead><tbody>
      ${o.structure.map((s, i) => `<tr><td class="mono">${esc(s.composant)}</td><td>${ro ? esc(s.concept) : `<select data-st="${i}" data-sf="concept">${conceptNames.map(n => `<option ${n === s.concept ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`}</td>
        <td>${ro ? s.min : `<input type="number" min="0" max="1" data-st="${i}" data-sf="min" value="${s.min}" style="width:64px">`}</td><td>${esc(s.max)}</td>${ro ? "" : `<td><button class="x" data-del-st="${i}">×</button></td>`}</tr>`).join("")}
      </tbody></table>
      ${ro ? "" : `<div class="row" style="margin-top:10px"><select id="st-comp">${["SELECT", "FROM", "WHERE", "GROUP BY", "HAVING", "ORDER BY"].map(c => `<option>${c}</option>`).join("")}</select><select id="st-concept">${conceptNames.map(n => `<option>${esc(n)}</option>`).join("")}</select><button class="btn sm" id="st-add">Ajouter un composant</button></div>`}
    </div>
    ${ro ? "" : `<div class="card sticky-actions"><div class="actions" style="margin-top:0"><button class="btn" id="onto-preview">Prévisualiser les contraintes</button><button class="btn primary" id="onto-save">Enregistrer et régénérer les contraintes</button><button class="btn ghost" id="onto-cancel">Annuler les modifications</button></div><div id="onto-out"></div></div>`}`;
  if (ro) return;
  const rerender = () => aOntology(el);
  $$("[data-f]", el).forEach(inp => inp.onchange = () => {
    const p = o.concepts[inp.dataset.c].proprietes[inp.dataset.p];
    if (inp.dataset.f === "valeurs") p.valeurs = inp.value.split(/\s+/).filter(Boolean);
    else { p[inp.dataset.f] = inp.value; if (inp.dataset.f === "genre") { if (inp.value === "enumeration" && !p.valeurs) p.valeurs = ["A", "B"]; if ((inp.value === "reference" || inp.value === "relation") && !p.vers) p.vers = inp.value === "relation" ? "FROM" : "schema.attributs"; rerender(); } }
  });
  $$("[data-del-prop]", el).forEach(b => b.onclick = () => { const [c, p] = b.dataset.delProp.split("|"); delete o.concepts[c].proprietes[p]; rerender(); });
  $$("[data-del-concept]", el).forEach(b => b.onclick = () => { const n = b.dataset.delConcept; delete o.concepts[n]; o.structure = o.structure.filter(s => s.concept !== n); rerender(); });
  $$("[data-addprop]", el).forEach(b => b.onclick = () => {
    const c = b.dataset.addprop, name = $(`[data-newprop="${CSS.escape(c)}"]`, el).value.trim(), genre = $(`[data-newgenre="${CSS.escape(c)}"]`, el).value;
    if (!name) return toast("Donnez un nom à la propriété.");
    o.concepts[c].proprietes = o.concepts[c].proprietes || {};
    o.concepts[c].proprietes[name] = { genre, ...(genre === "enumeration" ? { valeurs: ["A", "B"] } : {}), ...(genre === "reference" ? { vers: "schema.attributs" } : genre === "relation" ? { vers: "FROM" } : {}) };
    rerender();
  });
  $("#add-concept").onclick = () => { const n = $("#new-concept").value.trim(); if (!n) return; if (o.concepts[n]) return toast("Ce concept existe déjà."); o.concepts[n] = { parent: $("#new-parent").value || null, proprietes: {} }; rerender(); };
  $$("[data-sf]", el).forEach(inp => inp.onchange = () => { const s = o.structure[+inp.dataset.st]; s[inp.dataset.sf] = inp.dataset.sf === "min" ? parseInt(inp.value || "0", 10) : inp.value; });
  $$("[data-del-st]", el).forEach(b => b.onclick = () => { o.structure.splice(+b.dataset.delSt, 1); rerender(); });
  $("#st-add").onclick = () => { o.structure.push({ composant: $("#st-comp").value, concept: $("#st-concept").value, min: 0, max: "n" }); rerender(); };
  $("#onto-cancel").onclick = () => { state.onto = JSON.parse(JSON.stringify(state.author.ontology)); aOntology(el); };
  const show = (r, saved) => {
    $("#onto-out").innerHTML = `<div class="feedback ${saved ? "ok" : "info"}"><b>${saved ? "Ontologie enregistrée." : "Aperçu."} ${r.count} contraintes syntaxiques.</b>
      ${r.diff.ajoutees.length || r.diff.retirees.length ? `<ul>${r.diff.ajoutees.map(c => `<li>+ <b>${c.id}</b> ${esc(c.description)}</li>`).join("")}${r.diff.retirees.map(c => `<li>− <b>${c.id}</b> <s>${esc(c.description)}</s></li>`).join("")}</ul>` : "<div>Aucun changement dans les contraintes.</div>"}
      ${r.skipped.length ? `<div class="note">Propriétés sans modèle de contrainte (ignorées) : ${r.skipped.map(s => esc(s.concept + "." + s.propriete + " (" + s.genre + ")")).join(", ")}</div>` : ""}
      ${r.broken.length ? `<div class="note"><b>Attention, des solutions idéales deviendraient incorrectes :</b><ul>${r.broken.slice(0, 8).map(b => `<li>${esc(b)}</li>`).join("")}</ul></div>` : ""}</div>`;
  };
  $("#onto-preview").onclick = async () => { try { show(await api("/api/author/ontology/preview", { ontology: o }), false); } catch (e) { $("#onto-out").innerHTML = errBox(e); } };
  $("#onto-save").onclick = async () => { try { const r = await api("/api/author/ontology", { ontology: o }); await loadAuthor(); show(r, true); toast("Ontologie enregistrée, contraintes régénérées."); } catch (e) { $("#onto-out").innerHTML = errBox(e); } };
}

// ----- données -----
function aData(el) {
  const a = state.author, ro = !canEdit();
  el.innerHTML = `
    <div class="section-note">La base d'exercice est créée à partir de ce script SQL. Le schéma (tables, colonnes, types nombre / texte) en est <b>déduit automatiquement</b>, et toutes les solutions idéales sont réexécutées pour vérifier qu'elles fonctionnent encore.</div>
    <div class="grid"><div class="card"><h2>Script de la base d'exercice</h2>
      <textarea id="data-sql" rows="26" class="mono" style="width:100%" spellcheck="false" ${ro ? "readonly" : ""}>${esc(a.practice_sql)}</textarea>
      ${ro ? "" : `<div class="actions"><button class="btn primary" id="data-save">Enregistrer et reconstruire la base</button></div>`}<div id="data-out"></div></div>
      <aside><div class="card"><h2>Schéma déduit</h2>${Object.entries(a.schema).map(([t, c]) => `<div class="concept" style="margin-bottom:8px"><div class="t mono">${esc(t)}</div>${Object.entries(c).map(([n, ty]) => `<div class="p">${esc(n)} <span class="muted">: ${esc(ty)}</span></div>`).join("")}</div>`).join("")}</div></aside></div>`;
  if (ro) return;
  $("#data-save").onclick = async () => {
    try { await api("/api/author/data", { sql: $("#data-sql").value }); await loadAuthor(); toast("Base reconstruite."); aData(el); $("#data-out").innerHTML = `<div class="feedback ok">Base reconstruite, toutes les solutions idéales s'exécutent.</div>`; }
    catch (e) { $("#data-out").innerHTML = errBox(e); }
  };
}

// ----- problèmes -----
function aProblems(el) {
  const a = state.author, ro = !canEdit();
  if (state.editing) return aProblemEditor(el);
  el.innerHTML = `
    <div class="section-note">Chaque problème a un énoncé et <b>une ou plusieurs solutions idéales</b>. Donner plusieurs solutions correctes (ex. « annee > 1999 » et « annee >= 2000 ») permet au système d'<b>apprendre</b> quelles variantes sont équivalentes.</div>
    <div class="card"><div class="spread"><h2 style="margin:0">${a.problems.length} problèmes</h2>${ro ? "" : `<button class="btn primary" id="p-new">Nouveau problème</button>`}</div>
    <div class="tbl-wrap" style="max-height:none;margin-top:10px"><table><thead><tr><th>N°</th><th>Niv.</th><th>Titre et énoncé</th><th>Solution(s) idéale(s)</th>${ro ? "" : "<th></th>"}</tr></thead><tbody>
    ${a.problems.map(p => `<tr><td>${p.id}</td><td>${p.niveau}</td><td><b>${esc(p.titre)}</b><div class="small muted">${esc(p.texte)}</div></td>
      <td>${p.solutions.map((s, i) => `<div class="mono small sol">${p.solutions.length > 1 ? `<span class="badge">${i + 1}</span> ` : ""}${esc(sqlOf(s))}</div>`).join("")}</td>
      ${ro ? "" : `<td class="nowrap"><button class="btn sm" data-edit="${p.id}">Modifier</button> <button class="btn sm ghost" data-del="${p.id}">Supprimer</button></td>`}</tr>`).join("")}</tbody></table></div></div>`;
  if (ro) return;
  $("#p-new").onclick = () => { state.editing = { id: null, niveau: 1, titre: "", texte: "", solutions: [{ select: "", from: "", where: "", group: "", having: "", order: "" }] }; aProblems(el); };
  $$("[data-edit]", el).forEach(b => b.onclick = () => { state.editing = JSON.parse(JSON.stringify(a.problems.find(p => p.id === +b.dataset.edit))); aProblems(el); });
  $$("[data-del]", el).forEach(b => b.onclick = async () => {
    if (b.dataset.confirm !== "1") { b.dataset.confirm = "1"; b.textContent = "Confirmer ?"; b.classList.add("danger"); return; }
    await api("/api/author/problem/delete", { id: +b.dataset.del }); await loadAuthor(); toast("Problème supprimé, contraintes réapprises."); aProblems(el);
  });
}
const sqlOf = s => ["SELECT " + s.select, s.from ? "FROM " + s.from : "", s.where ? "WHERE " + s.where : "", s.group ? "GROUP BY " + s.group : "", s.having ? "HAVING " + s.having : "", s.order ? "ORDER BY " + s.order : ""].filter(Boolean).join(" ");

function aProblemEditor(el) {
  const p = state.editing;
  el.innerHTML = `<div class="card"><h2>${p.id ? "Modifier le problème " + p.id : "Nouveau problème"}</h2>
    <div class="form2"><label>Titre<input id="pe-titre" value="${esc(p.titre)}"></label><label>Niveau<select id="pe-niveau">${[1, 2, 3, 4, 5].map(n => `<option ${n === p.niveau ? "selected" : ""}>${n}</option>`).join("")}</select></label></div>
    <label>Énoncé<textarea id="pe-texte" rows="2" style="width:100%">${esc(p.texte)}</textarea></label>
    <div id="pe-sols">${p.solutions.map((s, i) => `<div class="solbox"><div class="spread"><b>Solution idéale ${i + 1}</b>${p.solutions.length > 1 ? `<button class="x" data-rm="${i}">×</button>` : ""}</div>
      ${CLAUSES.map(([k, l]) => `<div class="clause"><label>${l}</label><input data-sol="${i}" data-k="${k}" value="${esc(s[k] || "")}" spellcheck="false"></div>`).join("")}<div id="pe-check-${i}"></div></div>`).join("")}</div>
    <div class="actions"><button class="btn" id="pe-add">Ajouter une autre solution correcte</button><span class="grow"></span>
      <button class="btn ghost" id="pe-cancel">Annuler</button><button class="btn" id="pe-check">Vérifier les solutions</button><button class="btn primary" id="pe-save">Enregistrer</button></div>
    <div id="pe-out"></div></div>`;
  const sync = () => { p.titre = $("#pe-titre").value; p.niveau = +$("#pe-niveau").value; p.texte = $("#pe-texte").value; $$("[data-sol]", el).forEach(i => { p.solutions[+i.dataset.sol][i.dataset.k] = i.value; }); };
  $("#pe-add").onclick = () => { sync(); p.solutions.push({ select: "", from: "", where: "", group: "", having: "", order: "" }); aProblemEditor(el); };
  $$("[data-rm]", el).forEach(b => b.onclick = () => { sync(); p.solutions.splice(+b.dataset.rm, 1); aProblemEditor(el); });
  $("#pe-cancel").onclick = () => { state.editing = null; aProblems(el); };
  $("#pe-check").onclick = async () => {
    sync();
    const r = await api("/api/author/problem/check", { solutions: p.solutions });
    r.solutions.forEach((s, i) => {
      const ex = s.execution;
      $("#pe-check-" + i).innerHTML = (s.erreurs.length ? `<div class="feedback ${s.erreurs.every(e => e.startsWith("Attention")) ? "info" : "bad"}"><ul>${s.erreurs.map(e => `<li>${esc(e)}</li>`).join("")}</ul></div>` : `<div class="feedback ok">Solution valide.</div>`)
        + (ex && ex.ok ? `<div style="margin-top:6px">${table(ex.columns, ex.rows, { max: 160 })}<div class="small muted">${ex.rows.length} ligne(s)</div></div>` : "");
    });
  };
  $("#pe-save").onclick = async () => {
    sync();
    try { const r = await api("/api/author/problem", p); state.editing = null; await loadAuthor(); toast(`Problème ${r.id} enregistré · ${r.learning.contraintes} contraintes réapprises.`); aProblems(el); }
    catch (e) { $("#pe-out").innerHTML = errBox(e); }
  };
}

// ----- contraintes -----
function aConstraints(el) {
  const a = state.author, ro = !canEdit();
  const src = c => c.source ? (c.source.propriete ? `${esc(c.source.concept)}.${esc(c.source.propriete)} <span class="muted">(${esc(c.source.genre)})</span>` : c.source.regle === "cardinalité minimale" ? `${esc(c.source.composant)} : min ${c.source.min}` : esc(c.source.regle || "")) : "";
  const parts = c => (c.parts || []).map(p => `${p[0]} · ${p[1] === "detail" ? p[2] : p[1]}`).join(" + ");
  const found = Object.fromEntries(((a.learning || {}).retrouvees || []).map(r => [r.id, r.retrouvee]));
  el.innerHTML = `
    <div class="card"><h2>Contraintes syntaxiques (${a.syntactic.length}), générées à partir de l'ontologie</h2>
      ${table(["Id", "Clause", "Règle", "Générée à partir de"], a.syntactic.map(c => [`<b class="mono">${c.id}</b>`, `<span class="mono small">${esc(c.clause === "*" ? "toutes" : c.clause)}</span>`, esc(c.description), src(c)]), { raw: true, nomax: true })}</div>
    <div class="card"><div class="spread"><h2 style="margin:0">Contraintes sémantiques</h2>
      <div class="seg" id="semset"><button data-s="apprises" class="${a.semantic_set === "apprises" ? "on" : ""}" ${ro ? "disabled" : ""}>Apprises (${a.counts.apprises})</button><button data-s="écrites" class="${a.semantic_set === "écrites" ? "on" : ""}" ${ro ? "disabled" : ""}>Écrites à la main (${a.counts.ecrites})</button></div></div>
      <div class="small muted" style="margin:6px 0 10px">Le jeu sélectionné est celui qu'utilise le tuteur. Les contraintes écrites à la main sont celles d'ASPIRE-Lite (M01–M11) ; les contraintes apprises (A01…) sont produites par l'apprentissage à partir des solutions.</div>
      <h3>Apprises</h3>${table(["Id", "Règle", "Brique (concept · sorte)", "Vue dans", "Généralisée par"], a.learned.map(c => [`<b class="mono">${c.id}</b>`, esc(c.description), `<span class="small mono">${esc(parts(c))}</span>`, `<span class="small">${esc(((c.source || {}).vue_dans || []).join(", "))}</span>`, `<span class="small">${esc(((c.source || {}).generalisee_par || []).join(", "))}</span>`]), { raw: true, nomax: true })}
      <h3 style="margin-top:14px">Écrites à la main</h3>${table(["Id", "Règle", "Brique", "Retrouvée par l'apprentissage"], a.handwritten.map(c => [`<b class="mono">${c.id}</b>`, esc(c.description), `<span class="small mono">${esc(parts(c))}</span>`, found[c.id] ? '<span class="badge ok">oui</span>' : '<span class="badge bad">non</span>']), { raw: true, nomax: true })}
    </div>`;
  if (ro) return;
  $$("#semset button", el).forEach(b => b.onclick = async () => { await api("/api/author/semantic-set", { set: b.dataset.s }); await loadAuthor(); toast("Le tuteur utilise maintenant les contraintes " + b.dataset.s + "."); aConstraints(el); });
}

// ----- apprentissage -----
async function aLearning(el) {
  const a = state.author, L = a.learning || {}, st = L.stats || {};
  const icon = { "hypothèses": "◇", "paire": "✓", "généralisation": "★", "stratégie": "⇄", "vérification": "✔", "analyse": "!" };
  el.innerHTML = `
    <div class="section-note">ASPIRE apprend les contraintes « de sens » en comparant les solutions correctes des problèmes : il propose des contraintes très précises, les confronte à chaque paire de solutions, et les <b>généralise</b> quand elles refusent à tort une solution correcte.</div>
    <div class="kpis">
      <div class="kpi"><div class="v">${st.solutions ?? "—"}</div><div class="l">solutions analysées (${st.problemes ?? "—"} problèmes)</div></div>
      <div class="kpi"><div class="v">${st.paires ?? "—"}</div><div class="l">paires de solutions comparées</div></div>
      <div class="kpi"><div class="v">${st.contraintes ?? "—"}</div><div class="l">contraintes apprises (${st.concepts ?? "—"} concepts)</div></div>
      <div class="kpi"><div class="v">${st.ecrites_retrouvees ?? "—"} / ${st.ecrites_total ?? "—"}</div><div class="l">contraintes écrites à la main retrouvées</div></div>
    </div>
    <div class="grid2">
      <div class="card"><h2>Généralisations apprises</h2>${(L.generalisations_detail || []).length ? L.generalisations_detail.map(g => `<div class="gen"><b>${esc(g.titre)}</b><div class="small">${esc(g.texte)}</div></div>`).join("") : `<div class="muted">Aucune.</div>`}
        ${(st.strategies_distinctes || []).length ? `<div class="note">Problèmes à stratégies multiples (solutions gardées séparément) : ${st.strategies_distinctes.map(p => "P" + p).join(", ")}.</div>` : ""}
        ${canEdit() ? `<div class="actions"><button class="btn primary" id="relearn">Relancer l'apprentissage</button></div>` : ""}</div>
      <div class="card"><h2>Apprises ou écrites : verdicts sur les essais réels</h2><div id="cmp" class="muted small">Calcul…</div></div>
    </div>
    <div class="card"><h2>Journal de l'apprentissage</h2><div class="small muted" style="margin-bottom:8px">Dernier apprentissage : ${L.date ? fmtDate(L.date) : "—"}</div>
      <ul class="trace">${(L.trace || []).map(t => `<li class="t-${esc(t.etape).normalize("NFD").replace(/[̀-ͯ]/g, "")}"><span class="ic">${icon[t.etape] || "·"}</span><span class="et">${esc(t.etape)}</span> ${esc(t.texte)}</li>`).join("")}</ul></div>`;
  const rl = $("#relearn");
  if (rl) rl.onclick = async () => { rl.disabled = true; await api("/api/author/learn", {}); await loadAuthor(); toast("Apprentissage relancé."); aLearning(el); };
  const c = await api("/api/author/compare");
  $("#cmp").className = "";
  $("#cmp").innerHTML = c.n ? `<div class="big">${pct(c.accord / c.n)}</div><div>d'accord sur ${c.n} essais d'élèves (${c.desaccord} désaccord${c.desaccord > 1 ? "s" : ""}).</div>
    ${c.exemples.length ? `<div class="note">Désaccords :</div>${c.exemples.map(x => `<div class="sqlbox small">${esc(x.sql)}</div><div class="small">« ${esc(x.probleme)} » · apprises : <b>${x.apprises ? "correct" : "faux"}</b>, écrites : <b>${x.ecrites ? "correct" : "faux"}</b>${x.detail.length ? " — " + esc(x.detail[0]) : ""}</div>`).join("")}` : ""}<div class="note">Les contraintes écrites à la main viennent d'ASPIRE-Lite : elles ne couvrent ni DISTINCT ni GROUP BY/HAVING. Les contraintes apprises, elles, couvrent toutes les notions vues dans les solutions.</div>` : `<div class="muted">Pas encore d'essais.</div>`;
}

boot();
