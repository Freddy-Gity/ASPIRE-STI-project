// Parcours de bout en bout + captures d'écran.
// Usage : node tests/shots.js http://127.0.0.1:8000 captures
// (lancer le serveur sur une base neuve : py aspire.py --reset --no-browser)
const { chromium } = require(process.env.PLAYWRIGHT || "/opt/node-tools/node_modules/playwright");
const base = process.argv[2], out = process.argv[3];
(async () => {
  const b = await chromium.launch({ executablePath: process.env.CHROME || "/usr/bin/google-chrome", args: ["--no-sandbox"] });
  const errors = [];
  const ctx = await b.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 2 });
  const pg = await ctx.newPage();
  pg.on("pageerror", e => errors.push(e.message));
  pg.on("console", m => m.type() === "error" && errors.push(m.text()));
  const shot = async (name, full) => { await pg.evaluate(() => document.querySelector("#toast")?.classList.add("hidden")); if (full) await pg.evaluate(() => window.scrollTo(0, 0)); await pg.waitForTimeout(300); await pg.screenshot({ path: `${out}/${name}.png`, fullPage: !!full }); console.log("  ✓", name); };
  const fill = async (c) => { for (const k of ["select", "from", "where", "group", "having", "order"]) await pg.fill("#in-" + k, c[k] || ""); };
  const submit = async (sel) => { await pg.click("#btn-submit"); await pg.waitForSelector(sel || ".feedback"); };
  const login = async (u, p) => { await pg.waitForSelector("#lg-user"); await pg.fill("#lg-user", u); await pg.fill("#lg-pass", p); await pg.click("#lg-go"); };
  const pick = async id => { await pg.click(`#plist li[data-id='${id}']`); };

  // ---------- étudiant ----------
  await pg.goto(base); await shot("01-connexion");
  await login("etudiant", "etudiant123");
  await pg.waitForSelector("#plist li");
  await pick(4);
  await fill({ select: "nom", from: "adherent", where: "ville = Douala", order: "nom" });
  await pg.selectOption("#fb-level", "4"); await submit();
  await shot("02-indice-detaille-et-erreur-sqlite");
  await fill({ select: "nom", from: "adherent", where: "ville = 'Douala'", order: "nom" });
  await pg.selectOption("#fb-level", "auto"); await submit(".feedback.ok");
  await shot("03-correct-resultat-execute", true);
  await pick(2);
  await fill({ select: "titre, prix", from: "livre", where: "prix >= 10000" });
  await pg.selectOption("#fb-level", "5"); await submit(".feedback.bad");
  await shot("04-meme-resultat-mais-faux", true);
  // GROUP BY / HAVING
  await pick(21);
  await fill({ select: "a.nom, COUNT(*)", from: "auteur a JOIN livre l ON a.id_auteur = l.id_auteur", group: "a.nom" });
  await pg.selectOption("#fb-level", "3"); await submit(".feedback.bad");
  await shot("05-groupby-having-manquant", true);
  // sous-requête, en requête complète
  await pick(23);
  await pg.click("#mode button[data-m='libre']");
  await pg.fill("#in-sql", "SELECT titre, prix\nFROM livre\nWHERE prix > (SELECT AVG(prix) FROM livre WHERE annee < 1980)");
  await pg.selectOption("#fb-level", "5"); await submit();
  await shot("06-sous-requete-requete-complete", true);
  await pg.click("#mode button[data-m='clauses']");
  await pg.click("#btn-choice"); await pg.waitForTimeout(300);
  await pg.click("#db summary"); await pg.waitForSelector(".db-tables");
  await shot("07-choix-du-tuteur-et-modele");
  await pg.click("#logout");

  // ---------- étudiante avec historique ----------
  await login("amina", "amina123"); await pg.waitForSelector("#plist li");
  await pg.click("#btn-choice"); await pg.waitForTimeout(300);
  await shot("08-amina-modele-bayesien");
  await pg.click("#logout");

  // ---------- enseignante ----------
  await login("prof", "prof123");
  await pg.waitForSelector(".kpis"); await shot("09-enseignant-classe", true);
  await pg.click("tr.click >> nth=0"); await pg.waitForSelector("svg"); await shot("10-enseignant-eleve", true);
  const csv = await pg.evaluate(async () => (await fetch("/api/teacher/export.csv")).text());
  if (!csv.includes(";") && !csv.includes(",")) errors.push("export CSV inattendu");
  await pg.goto(base + "/#/domaine/apercu"); await pg.waitForSelector(".tabs");
  await pg.click("#logout");

  // ---------- auteur ----------
  await login("auteur", "auteur123");
  await pg.waitForSelector(".tabs"); await shot("11-auteur-vue-ensemble", true);
  await pg.click(".tabs a[href='#/domaine/ontologie']"); await pg.waitForSelector("#onto-preview");
  await pg.click("#onto-preview"); await pg.waitForSelector("#onto-out *");
  await shot("12-auteur-ontologie", true);
  await pg.click(".tabs a[href='#/domaine/problemes']"); await pg.waitForSelector("#p-new");
  await pg.click("#p-new"); await pg.waitForSelector("#pe-titre");
  await pg.fill("#pe-titre", "Livres de Mongo Beti");
  await pg.fill("#pe-texte", "Donnez le titre des livres écrits par Mongo Beti.");
  await pg.fill("[data-sol='0'][data-k='select']", "l.titre");
  await pg.fill("[data-sol='0'][data-k='from']", "livre l JOIN auteur a ON l.id_auteur = a.id_auteur");
  await pg.fill("[data-sol='0'][data-k='where']", "a.nom = 'Mongo Beti'");
  await pg.click("#pe-check"); await pg.waitForSelector("#pe-check-0 .feedback");
  await shot("13-auteur-nouveau-probleme", true);
  await pg.click("#pe-save"); await pg.waitForSelector("#p-new");
  await pg.click(".tabs a[href='#/domaine/contraintes']"); await pg.waitForSelector("#semset");
  await shot("14-auteur-contraintes", true);
  await pg.click(".tabs a[href='#/domaine/apprentissage']"); await pg.waitForSelector(".trace");
  await pg.waitForFunction(() => !document.querySelector("#cmp").textContent.includes("Calcul"));
  await shot("15-auteur-apprentissage", true);
  await pg.click(".tabs a[href='#/domaine/donnees']"); await pg.waitForSelector("#data-sql");
  await shot("16-auteur-donnees");
  await b.close();
  console.log(errors.length ? "ERREURS :\n" + errors.join("\n") : "Aucune erreur dans la console.");
  process.exit(errors.length ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
